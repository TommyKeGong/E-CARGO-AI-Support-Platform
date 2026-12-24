"""Actual official SDK stdio process, synthetic default; optional pinned CC BY fixture.

No SQL, models, existing service, external host or network listener required.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from copy import deepcopy
from hashlib import file_digest, sha256
from importlib.metadata import version
from pathlib import Path

from app.evidence.service import Evidence
from mcp import Client, StdioServerParameters
from mcp.client.stdio import get_default_environment

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = Path(__file__).with_name("sample.json")
PRINCIPAL = "local-demo"
EMPTY = {"results": []}
UNKNOWN = "ev1_" + "0" * 64
PINNED_CORPUS = "cacf45f2c9d2446391256ed60949fc89b076bc6879c6c61df1c61684cdd7ed6d"
PINNED = {
    "agra-project-role-model": {
        "source": "agra",
        "edition": "758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14",
        "doi": "10.3390/app162010298",
        "title": "Adaptive Group Role Assignment for Reducing Project Makespan",
        "url_base": "https://www.mdpi.com/2076-3417/16/20/10298/pdf",
        "attribution": "Yin Sheng, Haibin Zhu, Xiaopeng Huang & Yuhang Zhang (2026); excerpt normalized from the publisher PDF",
        "text_sha256": "9f26eacd274217868f5d1260487a9b3719f3d668d66196f59fca6d670e008c98",
        "id": "ev1_c4c94c847dcee50e9af085ded02d00dcd06d2b090712a86dcfa9ca53e6ca926f",
    },
    "training-abstract-growth": {
        "source": "training",
        "edition": "c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3",
        "doi": "10.3390/buildings13020482",
        "title": "Multi-Role Collaborative Behavior in the Construction Industry through Training Strategies",
        "url_base": "https://www.mdpi.com/2075-5309/13/2/482/pdf",
        "attribution": "Xue Yan, Ruisi Yang, Heap-Yih Chong & Minyu Feng (2023); excerpt normalized from the publisher PDF",
        "text_sha256": "8b042ce513a92b8f8077f2bfeafa52611145d48b55eb7ed8cdc9628077f670a9",
        "id": "ev1_4e2f9b17c1f2dba32b3332edbfd996ed1f3cb0df0e9bf43c6f666134cae64f6d",
    },
}


def install(path, doc):
    stage = path.with_suffix(".tmp")
    stage.write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")
    if os.name == "posix":
        stage.chmod(0o600)
    stage.replace(path)


def launch(path=None, principal=None):
    args = ["-m", "app.evidence.stdio_pack"]
    if path is not None:
        args.extend(["--pack", str(path), "--principal", principal])
    return StdioServerParameters(
        command=sys.executable,
        args=args,
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "backend")},
    )


def expected_entry(source, item):
    return Evidence(
        item["source"],
        item["edition"],
        item["locator"],
        source["title"],
        item["text"],
        f"{source['url_base']}#page={item['page']}",
        item["page"],
        source["doi"],
        source["isbn"],
        source["attribution"],
        source["license_url"],
    )


async def synthetic(folder):
    path = folder / "fiction.json"
    pack = json.loads(SAMPLE.read_text(encoding="utf-8"))
    install(path, pack)
    calls = 0

    async def call(client, tool, args):
        nonlocal calls
        calls += 1
        return await client.call_tool(tool, args)

    def document(result):
        assert not result.is_error
        return result.structured_content

    def result_is_empty(result):
        assert document(result) == EMPTY

    def denied(result, base):
        assert result.is_error and result.content == base.content

    async with Client(launch(), read_timeout_seconds=10) as clean:
        result_is_empty(await call(clean, "search", {"query": "amber"}))
        base = await call(clean, "fetch", {"id": UNKNOWN})
        assert base.is_error
    async with Client(launch(path, PRINCIPAL), read_timeout_seconds=10) as client:
        listed = (await client.list_tools()).tools
        assert {t.name for t in listed} == {"search", "fetch"}
        for tool in listed:
            sole = "id" if tool.name == "fetch" else "query"
            assert tool.input_schema["required"] == [sole]
            assert set(tool.input_schema["properties"]) == {sole}
            assert tool.annotations.read_only_hint is True
        first, second = pack["items"]
        first_source, second_source = pack["sources"]
        before = expected_entry(first_source, first)
        other = expected_entry(second_source, second)
        listed_first = document(await call(client, "search", {"query": "amber"}))
        assert listed_first == {"results": [before.listing()]}
        assert (
            document(await call(client, "fetch", {"id": before.id}))
            == before.document()
        )
        result_is_empty(
            await call(client, "search", {"query": "10.5555/not-registered"})
        )
        assert (
            document(await call(client, "fetch", {"id": other.id})) == other.document()
        )
        missing = await call(client, "fetch", {"id": UNKNOWN})
        assert missing.is_error

        # Stays in the identical open SDK session, with no reconnect or cache reset.
        revoke = deepcopy(pack)
        revoke["items"][1]["external_transfer"] = False
        install(path, revoke)
        result_is_empty(await call(client, "search", {"query": second_source["doi"]}))
        denied(await call(client, "fetch", {"id": other.id}), missing)
        assert (
            document(await call(client, "fetch", {"id": before.id}))
            == before.document()
        )

        altered = deepcopy(pack)
        row = altered["items"][1]
        src = altered["sources"][1]
        row["text"] = "Newly approved fictional Birch project uses blue dividers."
        row["text_sha256"] = sha256(row["text"].encode()).hexdigest()
        install(path, altered)  # Same old Evidence ID despite changed content/hash.
        result_is_empty(await call(client, "search", {"query": "blue"}))
        denied(await call(client, "fetch", {"id": other.id}), missing)
        # Explicit reapproval of a new immutable source edition and Evidence ID.
        src["edition"] = sha256(b"fictional Birch second approved edition").hexdigest()
        row["edition"] = src["edition"]
        new = expected_entry(src, row)
        row["id"] = new.id
        assert new.id != other.id
        install(path, altered)
        denied(await call(client, "fetch", {"id": other.id}), missing)
        assert document(await call(client, "search", {"query": "blue"})) == {
            "results": [new.listing()]
        }
        assert document(await call(client, "fetch", {"id": new.id})) == new.document()

        # Missing/invalid/mismatched pack is a fail-closed empty snapshot. A valid
        # explicit replacement works again in this same local process.
        path.unlink()
        result_is_empty(await call(client, "search", {"query": "amber"}))
        path.write_text("{", encoding="utf-8")
        denied(await call(client, "fetch", {"id": before.id}), missing)
        install(path, {**altered, "principal": "wrong-principal"})
        result_is_empty(await call(client, "search", {"query": "blue"}))
        install(path, altered)
        assert (
            document(await call(client, "fetch", {"id": before.id}))
            == before.document()
        )
        modern_version = client.protocol_version
    # The historical initialize lifecycle still supports a real spawned process.
    async with Client(
        launch(path, PRINCIPAL), mode="legacy", read_timeout_seconds=10
    ) as legacy:
        assert (
            document(await call(legacy, "fetch", {"id": before.id}))
            == before.document()
        )
        legacy_version = legacy.protocol_version
    return {
        "tool_calls": calls,
        "empty_default": True,
        "only_search_fetch_args": True,
        "same_session_revoke_and_reauthorize_new_id": True,
        "old_id_mismatch_denied": True,
        "invalid_missing_wrong_principal_empty": True,
        "other_authorized_item_retained": True,
        "normal_and_no_hit": True,
        "modern_protocol": modern_version,
        "legacy_protocol": legacy_version,
        "old_id": other.id,
        "reapproved_id": new.id,
    }


def check_eof_and_environment():
    param = launch()
    safe_env = {**get_default_environment(), **param.env}
    assert not any(
        k in safe_env for k in ("DATABASE_URL", "ECARGO_MCP_DATABASE_URL", "PGPASSWORD")
    )
    # The official stdio protocol server should close cleanly on stdin EOF.
    result = subprocess.run(
        [param.command, *param.args],
        input=b"",
        capture_output=True,
        timeout=10,
        check=False,
        cwd=ROOT,
        env=safe_env,
    )
    assert result.returncode == 0 and result.stdout == b""
    # No real credential: explicit fictional test value proves refusal and no logging.
    bad = subprocess.run(
        [param.command, *param.args],
        input=b"",
        capture_output=True,
        timeout=10,
        check=False,
        cwd=ROOT,
        env={**safe_env, "DATABASE_URL": "invented-do-not-read"},
    )
    assert bad.returncode != 0 and bad.stdout == b""
    assert b"invented-do-not-read" not in bad.stderr
    return {"clean_empty_eof": True, "known_database_env_refused_without_output": True}


def make_licensed(folder):
    # Verified frozen E2 corpus hash plus both exact source PDF digests. Do not
    # reextract/copy complete PDFs, and do not publish the temporary excerpt pack.
    corpus = folder / "corpus.jsonl"
    if corpus.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Unexpected frozen corpus")
    data = corpus.read_bytes()
    assert sha256(data).hexdigest() == PINNED_CORPUS
    rows = {r["id"]: r for r in map(json.loads, data.splitlines())}
    sources, items = [], []
    for label, pin in PINNED.items():
        record = rows[label]
        with (folder / (pin["source"] + ".pdf")).open("rb") as source_file:
            assert file_digest(source_file, "sha256").hexdigest() == pin["edition"]
        assert record["paper"] == pin["source"] and record["edition"] == pin["edition"]
        assert record["doi"] == pin["doi"] and record["sha256"] == pin["text_sha256"]
        assert sha256(record["text"].encode()).hexdigest() == pin["text_sha256"]
        source = {
            k: pin[k]
            for k in ("source", "edition", "doi", "title", "url_base", "attribution")
        }
        source.update(
            isbn=None,
            license_url="https://creativecommons.org/licenses/by/4.0/",
            external_transfer=True,
        )
        item = {
            "source": source["source"],
            "edition": source["edition"],
            "locator": record["locator"],
            "page": record["page"],
            "text": record["text"],
            "text_sha256": record["sha256"],
            "external_transfer": True,
        }
        expected = expected_entry(source, item)
        assert expected.id == pin["id"]
        item["id"] = expected.id
        sources.append(source)
        items.append(item)
    return {
        "schema": "ecargo-stdio-pack-v1",
        "principal": PRINCIPAL,
        "sources": sources,
        "items": items,
    }


async def licensed(folder, corpus):
    pack = make_licensed(corpus)
    path = folder / "licensed-temporary.json"
    install(path, pack)
    receipts = []
    async with Client(launch(path, PRINCIPAL), read_timeout_seconds=10) as client:
        for source, item in zip(pack["sources"], pack["items"]):
            expected = expected_entry(source, item)
            found = await client.call_tool("search", {"query": source["doi"]})
            assert not found.is_error and found.structured_content == {
                "results": [expected.listing()]
            }
            doc = await client.call_tool("fetch", {"id": expected.id})
            assert not doc.is_error and doc.structured_content == expected.document()
            receipts.append(
                {
                    "doi": source["doi"],
                    "evidence_id": expected.id,
                    "edition_sha256": source["edition"],
                    "excerpt_sha256": sha256(
                        doc.structured_content["text"].encode()
                    ).hexdigest(),
                    "pdf_page": expected.page,
                    "license_url": source["license_url"],
                }
            )
        missing = await client.call_tool("search", {"query": "10.5555/not-registered"})
        assert not missing.is_error and missing.structured_content == EMPTY
    path.unlink()
    return {
        "tool_calls": 5,
        "frozen_e2_corpus_sha256": PINNED_CORPUS,
        "two_exact_e2_ids": receipts,
        "temporary_excerpt_pack_deleted": True,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--licensed-folder", type=Path)
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="ecargo-stdio-smoke-") as temp:
        folder = Path(temp)
        observed = {
            "synthetic": asyncio.run(synthetic(folder)),
            **check_eof_and_environment(),
        }
        if args.licensed_folder:
            observed["licensed"] = asyncio.run(licensed(folder, args.licensed_folder))
        else:
            observed["licensed"] = "not requested; synthetic only"
    observed.update(
        mcp_sdk=version("mcp"),
        transport="official spawned STDIO",
        network_listener=False,
        model_provider_calls=0,
        database_config_used=False,
        temporary_packs_removed=True,
        platform=sys.platform,
    )
    body = json.dumps(observed, indent=2) + "\n"
    args.receipt.write_text(body, encoding="utf-8")
    print(body)


if __name__ == "__main__":
    main()
