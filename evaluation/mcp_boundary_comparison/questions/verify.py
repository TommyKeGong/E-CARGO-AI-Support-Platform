"""Verify V1 original-source qrels, without ranking or exposing any source text."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path

import pypdf

HERE = Path(__file__).resolve().parent
PINS = {
    "questions-frozen.jsonl": "ebffb680e1ecd663bea3d6de440c8107047429280961f02a8d394fdab7ac7148",
    "origins.json": "d20632ba85eee8183085ffb50e1fa11ce8bd0cb866605751e8144de456576d3f",
    "source-qrels-candidate.json": "3976d7cda8cf675cde8097d9a91b73ba329138dc2783e8b31a1f3b657501691e",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(page: str) -> str:
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", page)
        ).split()
    )


def verify(paths: dict[str, Path]) -> dict:
    for name, expected in PINS.items():
        if sha((HERE / name).read_bytes()) != expected:
            raise ValueError("Frozen metadata changed")
    if pypdf.__version__ != "6.21.4":
        raise ValueError("Extractor version changed")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    questions = [
        json.loads(line)
        for line in (HERE / "questions-frozen.jsonl").read_text().splitlines()
    ]
    origins = json.loads((HERE / "origins.json").read_text())
    labels = json.loads((HERE / "source-qrels-candidate.json").read_text())
    source_pages = {}
    for key, meta in labels["sources"].items():
        path = paths[key]
        if sha(path.read_bytes()) != meta["edition"]:
            raise ValueError("PDF version changed")
        pdf = pypdf.PdfReader(path)
        if len(pdf.pages) != meta["physical_pages"]:
            raise ValueError("PDF page count changed")
        source_pages[key] = [normalize(page.extract_text()) for page in pdf.pages]
    refs = {}
    for ref in labels["source_references"]:
        key = ref["paper"]
        version = labels["sources"][key]
        page, start, end = (
            ref["physical_pdf_page"],
            ref["start_char"],
            ref["end_char"],
        )
        if not 1 <= page <= len(source_pages[key]):
            raise ValueError("Physical page unavailable")
        body = source_pages[key][page - 1]
        if (
            not 0 <= start < end <= len(body)
            or ref["edition"] != version["edition"]
            or ref["doi"] != version["doi"]
            or ref["unicode_chars"] != end - start
            or ref["locator"] != f"p{page}:{start}-{end}"
            or ref["sha256"] != sha(body[start:end].encode())
            or ref["id"] in refs
        ):
            raise ValueError("Reference identity changed")
        refs[ref["id"]] = ref
    assert [q["id"] for q in questions] == [q["id"] for q in origins["origins"]]
    assert [q["id"] for q in questions] == [q["id"] for q in labels["questions"]]
    by_id = {q["id"]: q for q in origins["origins"]}
    group_count = 0
    used = set()
    for label in labels["questions"]:
        origin = by_id[label["id"]]
        groups = label["groups"]
        assert groups
        assert len({g["id"] for g in groups}) == len(groups)
        for group in groups:
            alts = group["alternative_source_sets"]
            assert bool(alts) == origin["answerable_candidate"]
            for alt in alts:
                assert alt and len(set(alt)) == len(alt)
                assert all(refs[ref]["paper"] == origin["paper"] for ref in alt)
                used.update(alt)
            group_count += 1
        for role in ("partial_source_refs", "boundary_refs"):
            for ref in label.get(role, []):
                assert refs[ref]["paper"] == origin["paper"]
                used.add(ref)
    assert used == set(refs)
    return {
        "pins": PINS,
        "verified_source_versions": len(paths),
        "verified_source_references": len(refs),
        "verified_questions": len(questions),
        "verified_claim_group_structures": group_count,
        "source_text_emitted": False,
        "independent_semantic_review_done": False,
        "ranking_observed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--gmraccf", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            verify({"training": args.training, "gmraccf": args.gmraccf}),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
