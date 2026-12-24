"""Exact local wheel trial, assertions report metadata only; no external model."""

import argparse
import asyncio
import hashlib
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--agra-pdf", type=Path, required=True)
    p.add_argument("--training-pdf", type=Path, required=True)
    a = p.parse_args()
    script = Path(__file__).with_name("manual.py")
    base = [
        sys.executable,
        str(script),
        "--agra-pdf",
        str(a.agra_pdf),
        "--training-pdf",
        str(a.training_pdf),
    ]

    def run(*args, base=base):
        return subprocess.run(
            [*base, *args], check=False, capture_output=True, text=True, timeout=45
        )

    r = run("--dry-run")
    assert r.returncode == 0
    data = json.loads(r.stdout)
    confirm = data["local_human_confirmation"]
    assert all(not x["external_transfer"] for x in data["passages"])
    for args in [
        ("--question", "training"),
        ("--confirm", "bad", "--question", "training"),
    ]:
        r = run(*args)
        assert r.returncode == 2 and "Exact local evidence" not in r.stdout
    for q, ref in zip(
        [
            "How does adaptive group role assignment reduce project makespan, in 10.3390/app162010298?",
            "How does training support construction personnel growth in 10.3390/buildings13020482?",
        ],
        data["passages"],
    ):
        r = run("--confirm", confirm, "--question", q)
        assert r.returncode == 0
        lines = r.stdout.splitlines()
        assert "Exact local evidence" in r.stdout
        assert hashlib.sha256(lines[-1].encode()).hexdigest() == ref["excerpt_sha256"]
        print("Verified", ref["evidence_id"], ref["pdf_page"], ref["locator"])
    r = run(
        "--confirm",
        confirm,
        "--question",
        "What is described in DOI 10.99999/no-such-paper?",
    )
    assert r.returncode == 0 and "No local approved evidence" in r.stdout
    r = run("--dry-run", base=[*base[:-1], str(a.agra_pdf)])
    assert r.returncode == 2 and "Exact local evidence" not in r.stdout
    for q, ref in zip(
        [
            "How does adaptive group role assignment reduce project makespan?",
            "How does training support construction personnel growth?",
        ],
        data["passages"],
    ):
        r = run("--confirm", confirm, "--question", q)
        assert r.returncode == 0
        lines = r.stdout.splitlines()
        doc = next(
            json.loads(line)
            for line in lines
            if line.startswith("{") and '"metadata"' in line
        )
        assert (
            doc["id"] == ref["evidence_id"]
            and doc["metadata"]["edition"] == ref["edition_sha256"]
        )
        assert hashlib.sha256(lines[-1].encode()).hexdigest() == ref["excerpt_sha256"]
        print("No-DOI verified", ref["evidence_id"], ref["pdf_page"], ref["locator"])
    asyncio.run(revoke(a))
    print("PASS: 10 cases, no source text printed in receipt")


async def revoke(args):
    from ecargo_evidence_local.mcp_adapter import make_server
    from ecargo_evidence_local.service import EvidenceService, MemoryRepository, Release
    from manual import LocalDisplayRepository, approval, load
    from mcp import Client

    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        paths = {"agra": tmp / "agra.pdf", "training": tmp / "training.pdf"}
        shutil.copyfile(args.agra_pdf, paths["agra"])
        shutil.copyfile(args.training_pdf, paths["training"])
        rows, receipts = load(paths)
        external = MemoryRepository(
            tuple(Release(x, frozenset({"local-human"}), False) for x in rows)
        )
        assert not external.visible("local-human")
        repo = LocalDisplayRepository(paths, receipts, approval(receipts))
        assert not repo.visible("local-human")
        server = make_server(
            EvidenceService(repo, retrieval_mode="bm25"), lambda: repo.capability
        )
        async with Client(server, cache=None, read_timeout_seconds=20) as c:
            query = "How does adaptive group role assignment reduce project makespan?"
            result = await c.call_tool("search", {"query": query})
            assert not result.is_error
            found = result.structured_content["results"][0]["id"]
            assert found == receipts[0]["evidence_id"]
            # Replace only the temporary copy with the other exact edition.
            shutil.copyfile(paths["training"], paths["agra"])
            gone = await c.call_tool("fetch", {"id": found})
            assert gone.is_error and not gone.structured_content
            repeat = await c.call_tool("search", {"query": query})
            assert not repeat.is_error and repeat.structured_content == {"results": []}
            paths["agra"].unlink()
            missing = await c.call_tool("fetch", {"id": found})
            assert missing.is_error and not missing.structured_content
            assert not external.visible("local-human")
        print(
            "Same-session replacement and removal denied; normal external visibility 0"
        )


if __name__ == "__main__":
    main()
