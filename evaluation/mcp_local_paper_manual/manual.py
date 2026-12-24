"""One local human's two-excerpt paper trial; no external transfer authorization."""

import argparse
import asyncio
import hashlib
import io
import json
import logging
import re
import sys
import unicodedata
from pathlib import Path

# Identical two reviewed J3 source/excerpt pins, no text included.
PINS = {
    "agra": (
        "758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14",
        35,
        889,
        1273,
        "9f26eacd274217868f5d1260487a9b3719f3d668d66196f59fca6d670e008c98",
        "ev1_c4c94c847dcee50e9af085ded02d00dcd06d2b090712a86dcfa9ca53e6ca926f",
        "Adaptive Group Role Assignment for Reducing Project Makespan",
        "10.3390/app162010298",
        "https://www.mdpi.com/2076-3417/16/20/10298/pdf#page=1",
        "Yin Sheng, Haibin Zhu, Xiaopeng Huang & Yuhang Zhang (2026); excerpt normalized from the publisher PDF",
    ),
    "training": (
        "c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3",
        16,
        1178,
        1638,
        "8b042ce513a92b8f8077f2bfeafa52611145d48b55eb7ed8cdc9628077f670a9",
        "ev1_4e2f9b17c1f2dba32b3332edbfd996ed1f3cb0df0e9bf43c6f666134cae64f6d",
        "Multi-Role Collaborative Behavior in the Construction Industry through Training Strategies",
        "10.3390/buildings13020482",
        "https://www.mdpi.com/2075-5309/13/2/482/pdf#page=1",
        "Xue Yan, Ruisi Yang, Heap-Yih Chong & Minyu Feng (2023); excerpt normalized from the publisher PDF",
    ),
}
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
WHEEL = "1.0.0+git.d2b119bb1884"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(paths):
    from importlib.metadata import version

    import pypdf
    from ecargo_evidence_local.service import Evidence, MemoryRepository, Release

    if (
        sys.prefix == sys.base_prefix
        or version("ecargo-evidence-local") != WHEEL
        or version("mcp") != "2.4.1"
        or pypdf.__version__ != "6.21.4"
    ):
        raise ValueError("Pinned local runtime required")
    rows = []
    receipts = []
    if set(paths) != set(PINS):
        raise ValueError("Invalid local source selection")
    for name, (
        edition,
        pages,
        start,
        end,
        digest,
        id,
        title,
        doi,
        url,
        attribution,
    ) in PINS.items():
        path = paths[name]
        if (
            not path.is_absolute()
            or path.anchor.startswith(("\\", "//"))
            or not path.is_file()
            or path.is_symlink()
        ):
            raise ValueError("Local regular file required")
        with path.open("rb") as f:
            raw = f.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024 or sha(raw) != edition:
            raise ValueError("Wrong source edition")
        pdf = pypdf.PdfReader(io.BytesIO(raw))
        if len(pdf.pages) != pages:
            raise ValueError("Wrong page count")
        normalized = " ".join(
            unicodedata.normalize(
                "NFKC",
                re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", pdf.pages[0].extract_text()),
            ).split()
        )
        if not 0 <= start < end <= len(normalized):
            raise ValueError("Wrong excerpt span")
        text = normalized[start:end]
        if sha(text.encode()) != digest:
            raise ValueError("Wrong excerpt digest")
        item = Evidence(
            name,
            edition,
            f"p1:{start}-{end}",
            title,
            text,
            url,
            1,
            doi,
            None,
            attribution,
            LICENSE,
        )
        if item.id != id:
            raise ValueError("Wrong evidence identity")
        rows.append(item)
        receipts.append(
            {
                "evidence_id": id,
                "edition_sha256": edition,
                "excerpt_sha256": digest,
                "doi": doi,
                "pdf_page": 1,
                "locator": item.locator,
                "license_url": LICENSE,
                "external_transfer": False,
            }
        )
    # Preserve the real repository's external-deny semantics; no reusable pack.
    releases = tuple(Release(item, frozenset({"local-human"}), False) for item in rows)
    if MemoryRepository(releases).visible("local-human"):
        raise ValueError("Unexpected external visibility")
    return tuple(rows), receipts


def approval(receipts):
    return "LOCAL-HUMAN-ONLY:" + sha(
        json.dumps(receipts, sort_keys=True, separators=(",", ":")).encode()
    )


class LocalDisplayRepository:
    """Non-exportable, process-private capability; no external release or principal grant."""

    def __init__(self, paths, receipts, confirmation):
        if confirmation != approval(receipts):
            raise ValueError("Local human display not confirmed")
        self.paths = dict(paths)
        self.receipts = receipts
        self.capability = object()

    def visible(
        self, principal, *, doi=None, isbn=None, item_id=None, identifiers=None
    ):
        from ecargo_evidence_local.identifiers import evidence_keys, validate_candidates

        if principal is not self.capability:
            return ()
        validate_candidates(identifiers)
        if identifiers is not None and any(x is not None for x in (doi, isbn, item_id)):
            raise ValueError("Mixed selectors")
        try:
            rows, receipts = load(self.paths)
        except (ValueError, OSError):
            return ()
        if receipts != self.receipts:
            return ()
        # Local human display is a separate purpose, not external transfer.
        return tuple(
            x
            for x in rows
            if (doi is None or x.doi == doi)
            and (isbn is None or isbn == x.isbn)
            and (item_id is None or item_id == x.id)
            and (
                identifiers is None
                or bool(set(identifiers) & evidence_keys(x.doi, x.isbn))
            )
        )


def display(s):
    return "".join(c if c.isprintable() else f"\\U{ord(c):08x}" for c in str(s))


async def search_one(repo, question, select):
    from ecargo_evidence_local.mcp_adapter import make_server
    from ecargo_evidence_local.service import EvidenceService
    from mcp import Client

    server = make_server(
        EvidenceService(repo, retrieval_mode="bm25"), lambda: repo.capability
    )
    async with Client(server, cache=None, read_timeout_seconds=20) as client:
        result = await client.call_tool("search", {"query": question})
        if result.is_error:
            return 1
        rows = result.structured_content["results"]
        if not rows:
            print("No local approved evidence returned; not proof of absence.")
            return 0
        for n, row in enumerate(rows, 1):
            print(f"{n}. {display(row['title'])} | {row['id']} | {display(row['url'])}")
        if not 0 <= select <= len(rows):
            return 2
        if select == 0:
            return 0
        id = rows[select - 1]["id"]
        result = await client.call_tool("fetch", {"id": id})
        if result.is_error:
            print("Selected evidence unavailable; no text displayed.")
            return 1
        doc = result.structured_content
        ref = next((x for x in repo.receipts if x["evidence_id"] == id), None)
        if (
            ref is None
            or doc["id"] != id
            or sha(doc["text"].encode()) != ref["excerpt_sha256"]
            or doc["metadata"]["edition"] != ref["edition_sha256"]
            or doc["metadata"]["pdf_page"] != ref["pdf_page"]
            or doc["metadata"]["locator"] != ref["locator"]
            or doc["metadata"]["doi"] != ref["doi"]
        ):
            return 1
        print("Exact local evidence, not a generated answer or proof of relevance:")
        print(
            display(
                json.dumps(
                    {k: v for k, v in doc.items() if k != "text"}, ensure_ascii=False
                )
            )
        )
        print(display(doc["text"]))
        return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agra-pdf", type=Path, required=True)
    p.add_argument("--training-pdf", type=Path, required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--confirm")
    p.add_argument("--question")
    p.add_argument("--select", type=int, default=1)
    args = p.parse_args(argv)
    logging.disable(logging.CRITICAL)
    try:
        paths = {"agra": args.agra_pdf, "training": args.training_pdf}
        _, receipts = load(paths)
        if args.dry_run:
            if args.confirm or args.question:
                return 2
            print(
                json.dumps(
                    {
                        "mode": "metadata-only",
                        "passages": receipts,
                        "local_human_confirmation": approval(receipts),
                    },
                    indent=2,
                )
            )
            return 0
        if args.confirm != approval(receipts):
            raise ValueError("Confirmation required")
        repo = LocalDisplayRepository(paths, receipts, args.confirm)
        q = (
            args.question
            if args.question is not None
            else input("One local evidence question: ")
        )
        if not q.strip() or len(q) > 512 or not 0 <= args.select <= 2:
            return 2
        return asyncio.run(search_one(repo, q, args.select))
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 -- CLI boundary; never print parser or source data
        print("Local trial unavailable or not confirmed; no excerpt displayed.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
