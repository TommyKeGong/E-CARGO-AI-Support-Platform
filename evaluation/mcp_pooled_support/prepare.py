"""Build independent masked local review packets; never publish the packet texts."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import defaultdict

SEED = "P1S-20261224-registered-v1"
FROZEN = {
    "corpus": "8474dca6ca78cc51a0892e181dc3cb704edc1c74e1eaca113305d042c5cef956",
    "questions": "2c189d4338fc6650ec9ba8d57694abd062c08c8fb7ffaafdd7cf1e54ff8aa617",
    "qrels": "cac0afe53d51fe2cc8a13ff8afcbedfb2d16c5594668e32d64001be9ab51ee6b",
    "ranking": "9e7c380586c95a58d86240523fd2040cfe8bcb7b77c770970dd2a37f895446f2",
}
CONTROLS = {
    "P10": "Exact change in experimental findings between both specified versions",
    "P11": "Exact research-step sequence from the designated Research Guide",
    "P12": "Verified numerical effect on Canadian permanent residency application processing time",
}


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def ordered(items, *context):
    def key(item):
        return hash_bytes(json.dumps([SEED, *context, item], separators=(",", ":")).encode())
    return sorted(items, key=key)


def write(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
    with path.open("xb") as f:
        f.write(data)
    return hash_bytes(data)


def main():
    p = argparse.ArgumentParser()
    for k in (*FROZEN, "out", "receipt"):
        p.add_argument("--" + k, type=Path, required=True)
    a = p.parse_args()
    contents = {}
    for name, expected in FROZEN.items():
        data = getattr(a, name).read_bytes()
        assert hash_bytes(data) == expected
        contents[name] = data
    root = Path(__file__).resolve().parents[2]
    out = a.out.resolve()
    if out == root or root in out.parents:
        raise ValueError("Keep private packets and unmasking map outside the checkout")
    out.mkdir(mode=0o700, parents=False, exist_ok=False)
    rows = [json.loads(line) for line in contents["corpus"].splitlines()]
    corpus = {r["id"]: r for r in rows}
    assert len(corpus) == len(rows) == 315
    queries = {r["id"]: r["question"] for r in map(json.loads, contents["questions"].splitlines())}
    qrels = {q["id"]: q for q in json.loads(contents["qrels"])["questions"]}
    pool = defaultdict(set)
    for rr in json.loads(contents["ranking"])["rows"]:
        pool[rr["question_id"]].update(r["excerpt_id"] for r in rr["search_results"])
    assert set(pool) == set(qrels) == set(queries) and len(pool) == 12
    all_mapping, panels, sizes = {}, {"A": [], "B": []}, {}
    for q, question in queries.items():
        found = pool[q]
        sources = {corpus[x]["paper"] for x in found}
        eligible = {s: {i for i, r in corpus.items() if r["paper"] == s} - found for s in sources}
        avail = ordered([s for s in eligible if eligible[s]], q, "source")
        comp = []
        for i in range(2):
            if not avail:
                break
            src = avail[i % len(avail)]
            each = ordered(eligible[src], q, "draw", src)
            for e in each:
                if e not in comp:
                    comp.append(e)
                    break
        size = sizes[q] = {"retrieved_union":len(found), "matched_comparators":len(comp)}
        assert size["matched_comparators"] == len(set(comp)) and not found.intersection(comp)
        groups = [g["name"] for g in qrels[q]["evidence_groups"]]
        if not groups:
            groups = [CONTROLS[q]]
        for grader in ("A", "B"):
            keys = ordered(found.union(comp), q, grader, "presentation")
            mapping = {f"X{n:02}":i for n,i in enumerate(keys,1)}
            all_mapping.setdefault(grader, {})[q] = {
                "ids":mapping, "comparators":comp, "retrieved":sorted(found)
            }
            cards = []
            for k, i in mapping.items():
                r=corpus[i]
                cards.append({
                    "card":k, "title":r["title"], "doi":r["doi"], "edition":r["edition"],
                    "physical_pdf_page":r["page"], "text":r["text"]
                })
            panels[grader].append({"question_id":q, "question":question,
                "required_claims":[{"id":f"G{n}", "target":t} for n,t in enumerate(groups,1)],
                "cards":cards})
    hashes = {}
    for grader, cases in panels.items():
        hashes[grader] = write(out / f"packet-{grader}.json", {"grader":grader,"questions":cases})
    map_hash = write(out / "unmask-dont-give-to-raters.json", all_mapping)
    write(a.receipt, {"seed":SEED,"inputs":FROZEN,"public_protocol_sha256":hash_bytes(
        Path(__file__).with_name("PROTOCOL.md").read_bytes()),"case_counts":sizes,
        "total_retrieved_question_excerpt_pairs":sum(r["retrieved_union"] for r in sizes.values()),
        "total_comparison_question_excerpt_pairs":sum(r["matched_comparators"] for r in sizes.values()),
        "packet_sha256":hashes,"mask_map_sha256":map_hash})
if __name__ == "__main__":
    main()
