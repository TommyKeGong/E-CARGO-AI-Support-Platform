"""Fixed synthetic local manifest scale benchmark; see preregistration."""
import argparse
import json
import statistics
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

from ecargo_evidence_local.service import Evidence, EvidenceService
from fictional_pdf import write_pdf
import reviewed_manifest as m


def fixture(root, rows, n_sources):
    directory = root / "documents"
    directory.mkdir()
    sources, items = [], []
    for i in range(n_sources):
        name = f"fictional-{i:02}"
        n = rows // n_sources + (i < rows % n_sources)
        pages = [f"Fictional ledger {i:02} page {j:03} holds amber token {i*n+j:05}."
                 for j in range(n)]
        path = directory / (name + ".pdf")
        write_pdf(path, pages)
        source = dict(source=name, edition=m.sha(path.read_bytes()),
                      title=f"Fictional ledger {i:02}", url_base="https://example.invalid/"+name,
                      doi="10.5555/"+name, isbn=None, attribution="Fictional fixture",
                      license_url="https://example.invalid/license", external_transfer=False,
                      local_display=True, page_count=n)
        sources.append(source)
        for j, text in enumerate(pages, 1):
            locator = f"p{j}:0-{len(text)}"
            row = Evidence(name, source["edition"], locator, source["title"], text,
                           source["url_base"]+f"#page={j}", j, source["doi"], None,
                           source["attribution"], source["license_url"])
            items.append(dict(id=row.id, source=name, edition=row.edition, locator=locator,
                              page=j, text_sha256=m.sha(text.encode()), external_transfer=False,
                              local_display=True))
    manifest = root / "manifest.json"
    grants = root / "grants.json"
    raw = json.dumps(dict(schema=m.FORMAT, sources=sources, items=items)).encode()
    manifest.write_bytes(raw)
    grants.write_text(json.dumps(dict(schema=m.GRANTS, manifest_sha256=m.sha(raw),
                                     ids=[x["id"] for x in items], external_transfer=False)),
                      encoding="utf-8")
    return directory, manifest, grants, m.confirmation(raw), items


def benchmark(rows, sources):
    with tempfile.TemporaryDirectory(prefix="ecargo manifest benchmark ") as d:
        directory, manifest, grants, confirmation, items = fixture(Path(d), rows, sources)
        setups, services, counts, times = {}, {}, {}, {}
        for tag, enabled in [("baseline", False), ("candidate", True)]:
            start = time.perf_counter()
            repo = m.ReviewedManifestRepository(manifest, directory, grants, confirmation,
                                                cache_validated=enabled)
            services[tag] = (repo, EvidenceService(repo, retrieval_mode="bm25"))
            setups[tag] = (time.perf_counter()-start)*1000
            counts[tag] = dict(pdf_reads=0, pdf_parses=0)
            times[tag] = defaultdict(list)
        sequence = [
            ("broad", "search", "amber ledger"),
            ("broad", "search", "amber ledger"),
            ("doi", "search", "10.5555/fictional-00"),
            ("fetch", "fetch", items[0]["id"]),
            ("no_hit", "search", "quartz absent"),
        ]
        compares = 0
        original_read, original_pdf = m.read_local, m.pypdf.PdfReader
        for round_index in range(4):
            tags = ["baseline", "candidate"] if round_index % 2 == 0 else ["candidate", "baseline"]
            observed = {}
            for tag in tags:
                repo, service = services[tag]
                outputs = []
                counter = counts[tag]

                def read(path, limit):
                    if path.suffix == ".pdf":
                        counter["pdf_reads"] += 1
                    return original_read(path, limit)

                def pdf(*args, **kwargs):
                    counter["pdf_parses"] += 1
                    return original_pdf(*args, **kwargs)

                with patch.object(m, "read_local", read), patch.object(m.pypdf, "PdfReader", pdf):
                    for kind, method, arg in sequence:
                        start = time.perf_counter()
                        results = getattr(service, method)(repo.capability, arg)
                        times[tag][kind].append((time.perf_counter()-start)*1000)
                        outputs.append(results)
                observed[tag] = outputs
            assert observed["baseline"] == observed["candidate"]
            assert all(observed["baseline"][i]["results"] for i in (0, 1, 2))
            assert observed["baseline"][-1] == {"results": []}
            compares += len(sequence)
        return {
            "rows": rows, "sources": sources, "fixture_bytes":
                sum(p.stat().st_size for p in directory.iterdir()),
            "equal_responses": compares, "setup_ms": setups, "counts": counts,
            "median_ms": {tag: {k: statistics.median(v) for k, v in data.items()} |
                          {"all": statistics.median([x for values in data.values() for x in values])}
                          for tag, data in times.items()},
            "sample_ms": times,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args()
    report = {"workloads": [benchmark(n,s) for n,s in [(30,6),(100,10),(500,26)]],
              "fictional_only": True, "model_calls": 0, "rounds_per_size": 4}
    a.output.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n", encoding="utf-8")
    print(json.dumps({**report, "workloads": [{k:v for k,v in x.items() if k!="sample_ms"}
                                             for x in report["workloads"]]}, sort_keys=True))


if __name__ == "__main__":
    main()
