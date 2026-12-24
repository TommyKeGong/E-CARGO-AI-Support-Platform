"""Question-blind paragraph geometry checks and deterministic metadata-only selection."""

from __future__ import annotations

import math
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import defaultdict

from geometry import normalize, sha

CAP = 640
MIN = 100
CITATION = re.compile(r"\[\s*\d|https?://|\bdoi\s*:", re.IGNORECASE)
MATH = re.compile(r"[=±×÷≤≥∑∏∫√∞∂∇∀∃≈≠∈∉⊂∪∩]|[Α-ω]|[₀-₉⁰-⁹]|\b\w+_\w+")
QUOTE = re.compile(r'["“”«»]|(?:^|\s)\'[^\']+\'(?:\s|[.,!?])')
CAPTION = re.compile(
    r"^(?:figure|fig\.|table|algorithm|definition|theorem|lemma|assumption|references|bibliography|acknowledg\w*|funding|conflicts? of interest|author contributions|data availability|appendix|keywords|abstract|copyright)\b|\b(?:fig(?:ure)?\.?|table|equation|eq\.|algorithm)\s*\d",
    re.IGNORECASE,
)
DEPENDENT = re.compile(
    r"^(?:and|but|or|thus|therefore|however|also|furthermore|consequently|moreover|this|these|it|they|such|as mentioned|in this case)\b",
    re.IGNORECASE,
)
ABBREV = re.compile(
    r"(?:e\.g\.|i\.e\.|et al\.|dr\.|mr\.|ms\.|prof\.|vs\.|approx\.|no\.|fig\.|eq\.|vol\.)$",
    re.IGNORECASE,
)


def unique_at(haystack, needle):
    start = haystack.find(needle)
    if start < 0 or haystack.find(needle, start + 1) >= 0:
        return None
    return start


def mechanical_reason(body, line_count):
    if len(body) < MIN:
        return "too-short"
    if line_count < 2:
        return "not-paragraph-like-layout"
    if sum(c.isalpha() for c in body) / len(body) < 0.55:
        return "low-prose-character-ratio"
    if CITATION.search(body):
        return "reference-or-link-token"
    if MATH.search(body):
        return "math-or-symbol"
    if QUOTE.search(body):
        return "quotation-marker"
    if CAPTION.search(body):
        return "caption-reference-heading-or-metadata"
    if not re.match(r"^[A-Z]", body) or not re.search(r"[.!?]$", body):
        return "uncertain-paragraph-boundary"
    return None


def sentence_groups(body):
    """Conservative full-sentence greedy groups; no cross-page or clipping."""
    if len(body) <= CAP:
        return [(0, len(body))]
    ends = []
    for m in re.finditer(r"(?<=[.!?]) (?=[A-Z])", body):
        if ABBREV.search(body[: m.start()]):
            return []
        ends.append(m.start())
    ends.append(len(body))
    starts = [0] + [end + 1 for end in ends[:-1]]
    result = []
    lo = None
    hi = None
    for start, end in zip(starts, ends, strict=True):
        if end - start > CAP or end <= start:
            return []
        if lo is None:
            lo, hi = start, end
        elif end - lo <= CAP:
            hi = end
        else:
            result.append((lo, hi))
            lo, hi = start, end
    if lo is not None:
        result.append((lo, hi))
    return result


def poppler_page(pdf, page, flag):
    proc = subprocess.run(
        [
            "pdftotext",
            "-f",
            str(page),
            "-l",
            str(page),
            flag,
            "-enc",
            "UTF-8",
            str(pdf),
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    return proc.stdout


def blocks(pdf, page):
    data = poppler_page(pdf, page, "-bbox-layout")
    root = ET.fromstring(data)
    result = []
    for block in root.iter():
        if block.tag.rsplit("}", 1)[-1] != "block":
            continue
        lines = []
        for line in block:
            if line.tag.rsplit("}", 1)[-1] != "line":
                continue
            lines.append(
                " ".join(
                    word.text or ""
                    for word in line
                    if word.tag.rsplit("}", 1)[-1] == "word"
                )
            )
        if lines:
            result.append((normalize("\n".join(lines)), len(lines)))
    return result


def candidate_pool(key, source, pin, seed):
    accepted = []
    held = []
    for page, primary in sorted(source["pages"].items()):
        independent = normalize(
            poppler_page(source["pdf"], page, "-raw").decode("utf-8")
        )
        for number, (body, lines) in enumerate(blocks(source["pdf"], page), 1):
            if not body:
                continue
            block_id = f"{key}-p{page:02}-b{number:03}"
            base = {
                "source": key,
                "physical_page": page,
                "layout_block": block_id,
                "layout_block_sha256": sha(body.encode()),
                "layout_block_chars": len(body),
                "layout_line_count": lines,
            }
            reason = mechanical_reason(body, lines)
            primary_at = unique_at(primary, body)
            raw_at = unique_at(independent, body)
            if reason is None and (primary_at is None or raw_at is None):
                reason = "nonunique-or-inexact-dual-extraction"
            if reason is not None:
                held.append({**base, "reason": reason})
                continue
            groups = sentence_groups(body)
            if not groups:
                held.append(
                    {**base, "reason": "long-block-ambiguous-sentence-boundary"}
                )
                continue
            for l, h in groups:
                text = body[l:h]
                reason = None
                if len(text) < MIN or len(text) > CAP:
                    reason = "segment-length-bound"
                elif DEPENDENT.search(text):
                    reason = "dependent-opening"
                elif not re.match(r"^[A-Z]", text) or not re.search(r"[.!?]$", text):
                    reason = "uncertain-segment-boundary"
                elif (
                    unique_at(primary, text) != primary_at + l
                    or unique_at(independent, text) != raw_at + l
                ):
                    reason = "segment-dual-extraction-mismatch"
                if reason:
                    held.append(
                        {
                            **base,
                            "relative_start": l,
                            "relative_end": h,
                            "reason": reason,
                        }
                    )
                    continue
                low, high = primary_at + l, primary_at + h
                row = {
                    "source": key,
                    "doi": pin["doi"],
                    "edition_sha256": pin["pdf_sha256"],
                    "physical_page": page,
                    "start": low,
                    "end": high,
                    "unicode_chars": high - low,
                    "utf8_bytes": len(text.encode()),
                    "text_sha256": sha(text.encode()),
                    "layout_block": block_id,
                    "layout_block_sha256": base["layout_block_sha256"],
                    "layout_line_count": lines,
                    "raw_start": raw_at + l,
                    "raw_end": raw_at + h,
                    "primary_normalized_page_sha256": sha(primary.encode()),
                    "raw_normalized_page_sha256": sha(independent.encode()),
                    "release_authority": False,
                    "production_id": False,
                }
                row["candidate_id"] = "v1-b-draft-" + sha(
                    (
                        seed
                        + key
                        + str(page)
                        + str(low)
                        + str(high)
                        + row["text_sha256"]
                    ).encode()
                )
                accepted.append(row)
    # No overlapping geometry, including duplicate layout blocks; conservatively hold all conflicts.
    conflicts = set()
    sorted_rows = sorted(
        accepted, key=lambda r: (r["physical_page"], r["start"], r["end"])
    )
    for i, r in enumerate(sorted_rows):
        for v in sorted_rows[i + 1 :]:
            if v["physical_page"] != r["physical_page"] or v["start"] >= r["end"]:
                break
            conflicts.update([r["candidate_id"], v["candidate_id"]])
    keep = []
    for row in sorted_rows:
        if row["candidate_id"] in conflicts:
            held.append({**row, "reason": "overlapping-layout-candidate"})
        else:
            keep.append(row)
    return keep, held


def _seed_key(seed, key):
    return sha((seed + key).encode())


def select_budget(rows, target_by_page, seed):
    """Exact integer subset sum: char deviation, page deviation, seeded ID tie."""
    target = sum(target_by_page.values())
    upper = math.floor(target * 1.02)
    lower = math.ceil(target * 0.98)
    if not target:
        raise ValueError("Missing target geometry")
    assert len({r["candidate_id"] for r in rows}) == len(rows)
    groups = defaultdict(list)
    for row in rows:
        if not MIN <= row["unicode_chars"] <= CAP:
            raise ValueError("Invalid selected candidate size")
        groups[row["physical_page"]].append(row)
    page_set = sorted(set(groups) | set(target_by_page))
    # Global deterministic ordering by hashed seed and candidate identity.
    ordered = sorted(
        rows, key=lambda r: (_seed_key(seed, r["candidate_id"]), r["candidate_id"])
    )
    index = {r["candidate_id"]: i for i, r in enumerate(ordered)}
    total_possible = sum(r["unicode_chars"] for r in rows)
    if total_possible < lower:
        chosen = sorted(rows, key=lambda r: (r["physical_page"], r["start"], r["end"]))
        return chosen, {
            "target": target,
            "lower": lower,
            "upper": upper,
            "observed": total_possible,
            "budget_matched": False,
            "status": "hold-insufficient-verified-candidate-characters",
        }
    states = {0: (0, ())}
    for pg in page_set:
        per = {0: ()}
        for row in sorted(groups[pg], key=lambda r: index[r["candidate_id"]]):
            length = row["unicode_chars"]
            idx = index[row["candidate_id"]]
            for count, pick in list(per.items()):
                n = count + length
                if n > upper:
                    continue
                option = tuple(sorted((*pick, idx)))
                if n not in per or option < per[n]:
                    per[n] = option
        nxt = {}
        ideal = target_by_page.get(pg, 0)
        for summed, (cost, pick) in states.items():
            for n, selected in per.items():
                total = summed + n
                if total > upper:
                    continue
                candidate = (cost + abs(n - ideal), tuple(sorted((*pick, *selected))))
                if total not in nxt or candidate < nxt[total]:
                    nxt[total] = candidate
        states = nxt
    total = min(states, key=lambda n: (abs(n - target), states[n][0], states[n][1]))
    selected = [ordered[i] for i in states[total][1]]
    status = (
        "draft-pending-independent-review"
        if lower <= total <= upper
        else "hold-budget-unmatched"
    )
    return sorted(selected, key=lambda r: (r["physical_page"], r["start"], r["end"])), {
        "target": target,
        "lower": lower,
        "upper": upper,
        "observed": total,
        "budget_matched": lower <= total <= upper,
        "page_absolute_deviation": states[total][0],
        "status": status,
    }
