"""Isolated operation-only microbenchmark; not a deployed cache or end-to-end result."""

from __future__ import annotations

import json
import time
from statistics import median

from app.evidence.service import Evidence


def run():
    out = []
    for n in (500, 1687):
        items = [
            Evidence(
                f"row{i:04}",
                "invented-v1",
                "p1",
                f"Fixture {i}",
                f"Invented {i}. Common capacity record. " + "neutral " * (i % 9 + 1),
                f"https://example.invalid/row{i:04}",
                1,
                f"10.5555/row{i:04}",
                None,
                "Invented synthetic fixture",
                "https://example.invalid/license",
            )
            for i in range(n)
        ]

        def repeated(items=items):
            return [(r.id, r.id, r.id) for r in items]

        def single(items=items):
            return [(key, key, key) for r in items if (key := r.id)]

        assert repeated() == single()
        times = {"three_id_computations": [], "one_id_plus_local_reuse": []}
        for order in range(12):
            for key, fn in (
                [
                    ("three_id_computations", repeated),
                    ("one_id_plus_local_reuse", single),
                ]
                if order % 2 == 0
                else [
                    ("one_id_plus_local_reuse", single),
                    ("three_id_computations", repeated),
                ]
            ):
                start = time.perf_counter()
                result = fn()
                times[key].append((time.perf_counter() - start) * 1000)
                assert len(result) == n
        out.append(
            {
                "n": n,
                "repeats_each": 12,
                "median_ms": {k: round(median(v), 4) for k, v in times.items()},
                "identical_values": True,
            }
        )
    print(
        json.dumps(
            {
                "scope": "standalone preconstructed synthetic immutable Evidence ID operation, excludes authorization, SQL, SDK, ranking, allocation outside operation; no production cache",
                "measurements": out,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    run()
