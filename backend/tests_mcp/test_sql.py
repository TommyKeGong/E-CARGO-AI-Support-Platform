"""Optional SQL integration: actual disposable SQLite, PostgreSQL SQL compilation only."""

import asyncio
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

import uvicorn
from mcp import Client
from sqlalchemy import Column, Integer, MetaData, String, Table, Text, create_engine, insert, update
from sqlalchemy.dialects import postgresql

from app.evidence.mcp_adapter import make_server
from app.evidence.service import Evidence, EvidenceService
from app.evidence.sql_repository import (
    SQLRepository,
    dense_statement,
    exports,
    grants,
    manifest_metadata,
    permitted_select,
)


class SQLTests(unittest.TestCase):
    def setUp(self):
        # Only those columns used from the existing corpus schema are simulated.
        # No developer database, developer DSN or running container is consulted.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = create_engine("sqlite:///" + (Path(tmp.name) / "fixtures.db").as_posix())
        self.addCleanup(self.engine.dispose)
        meta = MetaData()
        self.docs = Table(
            "papers",
            meta,
            Column("document_id", String, primary_key=True),
            Column("content_hash", String, nullable=False),
        )
        self.chunks = Table(
            "paper_chunks",
            meta,
            Column("chunk_id", String, primary_key=True),
            Column("document_id", String, nullable=False),
            Column("chunk_text", Text, nullable=False),
            Column("pdf_page_number", Integer, nullable=False),
        )
        meta.create_all(self.engine)
        manifest_metadata.create_all(self.engine)
        self.rows = {}
        for index, (word, reader, clear) in enumerate(
            (("amber", "one", True), ("emerald", "two", True), ("indigo", "one", False))
        ):
            item = Evidence(
                word,
                "synthetic-1",
                "p1-a",
                "Fixture " + word,
                f"{word} passage",
                f"https://example.invalid/{word}",
                1,
                f"10.5555/{word}",
                None,
                "Synthetic contract fixture, not a published work",
                "https://example.invalid/synthetic-fixture-terms",
            )
            doc_id, chunk_id, version = f"doc{index}", f"c{index}", str(index) * 64
            self.rows[word] = item
            prefix = "Left margin. "
            with self.engine.begin() as conn:
                conn.execute(insert(self.docs), dict(document_id=doc_id, content_hash=version))
                conn.execute(
                    insert(self.chunks),
                    dict(
                        chunk_id=chunk_id,
                        document_id=doc_id,
                        chunk_text=prefix + item.text + ". Non-exportable appendix.",
                        pdf_page_number=1,
                    ),
                )
                conn.execute(
                    insert(exports),
                    dict(
                        item_id=item.id,
                        document_id=doc_id,
                        document_hash=version,
                        chunk_id=chunk_id,
                        start_char=len(prefix),
                        char_count=len(item.text),
                        source_key=item.source,
                        edition=item.edition,
                        locator=item.locator,
                        title=item.title,
                        canonical_url=item.url,
                        doi=item.doi,
                        isbn=None,
                        attribution=item.attribution,
                        license_url=item.license_url,
                        external_transfer=clear,
                    ),
                )
                conn.execute(insert(grants), dict(principal=reader, item_id=item.id))
        self.repo = SQLRepository(self.engine)
        self.service = EvidenceService(self.repo)

    def test_two_readers_and_withheld_direct_ids(self):
        self.assertEqual({i.source for i in self.repo.visible("one")}, {"amber"})
        self.assertEqual({i.source for i in self.repo.visible("two")}, {"emerald"})
        self.assertFalse(self.repo.visible(None))
        for word in ("emerald", "indigo"):
            self.assertEqual(self.service.search("one", self.rows[word].doi), {"results": []})
            with self.assertRaisesRegex(LookupError, "^Evidence unavailable$"):
                self.service.fetch("one", self.rows[word].id)
        doc = self.service.fetch("one", self.rows["amber"].id)
        self.assertEqual(doc["text"], "amber passage")
        self.assertIn("attribution", doc["metadata"])
        for query in ("margin", "appendix"):
            self.assertFalse(self.service.search("one", query)["results"])

    def test_revocation_and_drift_fail_closed(self):
        item = self.rows["amber"]

        def mutate(table, selector, **values):
            with self.engine.begin() as conn:
                conn.execute(update(table).where(selector).values(**values))

        for table, selector, change, undo in (
            (
                exports,
                exports.c.item_id == item.id,
                {"external_transfer": False},
                {"external_transfer": True},
            ),
            (
                self.docs,
                self.docs.c.document_id == "doc0",
                {"content_hash": "f" * 64},
                {"content_hash": "0" * 64},
            ),
            (
                exports,
                exports.c.item_id == item.id,
                {"canonical_url": "https://example.invalid/other"},
                {"canonical_url": item.url},
            ),
            (
                self.chunks,
                self.chunks.c.chunk_id == "c0",
                {"chunk_text": "modified under old version"},
                {"chunk_text": "Left margin. amber passage. Non-exportable appendix."},
            ),
            (grants, grants.c.item_id == item.id, {"principal": "new"}, {"principal": "one"}),
        ):
            with self.subTest(change=change):
                mutate(table, selector, **change)
                with self.assertRaises(LookupError):
                    self.service.fetch("one", item.id)
                self.assertFalse(self.service.search("one", "amber")["results"])
                mutate(table, selector, **undo)
                self.assertEqual(self.service.fetch("one", item.id)["id"], item.id)

    def test_scoped_dense_contract(self):
        calls = []

        def synthetic_dense(p, q, rows):
            calls.append((p, tuple(r.id for r in rows)))
            return [self.rows["indigo"].id, self.rows["emerald"].id, self.rows["amber"].id]

        svc = EvidenceService(self.repo, scoped_dense=synthetic_dense)
        self.assertEqual(svc.search("one", "opaque")["results"], [self.rows["amber"].listing()])
        self.assertEqual(svc.search("one", "10.5555/emerald"), {"results": []})
        self.assertEqual(calls, [("one", (self.rows["amber"].id,))])

    def test_sqlalchemy_postgres_pgvector_statement_contract(self):
        stmt = dense_statement(
            "one", [self.rows["amber"].id], [0.3, 0.7], model_id="test-encoder", revision="v1"
        )
        sql = str(stmt.compile(dialect=postgresql.dialect()))
        for fragment in (
            "mcp_evidence_grants.principal",
            "external_transfer IS true",
            "papers.content_hash",
            "paper_chunks.chunk_text",
            "eligible_full_chunks",
            "start_char =",
            "chunk_embeddings.model_revision",
            "dimension",
            "<=>",
        ):
            self.assertIn(fragment, sql)
        self.assertNotIn("test-encoder", sql)  # bound value, not string interpolation
        self.assertFalse(any(m in sql for m in ("(*)", "source_filename")))
        self.assertIn(
            "mcp_evidence_releases.item_id =",
            str(
                permitted_select("one", item_id=self.rows["amber"].id).compile(
                    dialect=postgresql.dialect()
                )
            ),
        )

    def test_sql_over_real_http(self):
        # Run the same narrow adapter as in production design with a real SDK
        # network client, not an internal endpoint or synthetic success mock.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            app = make_server(self.service, lambda: "one").streamable_http_app(
                stateless_http=True, json_response=True, host="127.0.0.1"
            )
            instance = uvicorn.Server(
                uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False)
            )
            worker = threading.Thread(target=instance.run, kwargs={"sockets": [sock]}, daemon=True)
            worker.start()
            try:
                for _ in range(200):
                    if instance.started:
                        break
                    time.sleep(0.025)
                self.assertTrue(instance.started)
                asyncio.run(self.exercise(f"http://127.0.0.1:{port}/mcp"))
            finally:
                instance.should_exit = True
                worker.join(8)
                self.assertFalse(worker.is_alive())

    def test_actual_sql_through_official_client(self):
        asyncio.run(self.exercise(make_server(self.service, lambda: "one")))

    async def exercise(self, endpoint):
        async def check():
            async with Client(endpoint, read_timeout_seconds=8) as client:
                results = await client.call_tool("search", {"query": "10.5555/amber"})
                self.assertEqual(len(results.structured_content["results"]), 1)
                visible = await client.call_tool(
                    "fetch", {"id": results.structured_content["results"][0]["id"]}
                )
                self.assertEqual(visible.structured_content["text"], "amber passage")
                missing = await client.call_tool("search", {"query": "10.5555/indigo"})
                self.assertEqual(missing.structured_content["results"], [])
                denied = await client.call_tool("fetch", {"id": self.rows["emerald"].id})
                unidentified = await client.call_tool("fetch", {"id": "ev1_" + "f" * 64})
                self.assertEqual(denied.content, unidentified.content)
                self.assertTrue(denied.is_error)

        await check()
        if isinstance(endpoint, str) and (path := os.environ.get("ECARGO_MCP_SQL_TRACE")):
            Path(path).write_text(
                json.dumps(
                    {
                        "transport": "SDK TCP Streamable HTTP",
                        "db": "temporary SQLite",
                        "corpus": "3 invented passages, ACL-scoped",
                        "checks": [
                            "search exact licensed source",
                            "fetch approved substring",
                            "exact-source rights-denied returns empty",
                            "fetch denied ID",
                            "fetch nonexistent ID equals denied",
                        ],
                        "tool_calls": 5,
                        "pgvector_runtime": "not run; statement compilation only",
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
