"""Wall-clock instrumentation only; delegates to the exact frozen P2 runner."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
RUNNER = HERE / "run.py"
RUNNER_SHA = "7c2d08cfd2878c6be7a7584042f4dca32c02548caec570e1352da12351022b3f"
assert hashlib.sha256(RUNNER.read_bytes()).hexdigest() == RUNNER_SHA
spec = importlib.util.spec_from_file_location("p2_frozen_runner", RUNNER)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--timing-out", type=Path, required=True)
    timings, arguments = parser.parse_known_args()
    assert "--real" in arguments and "--synthetic" not in arguments
    sys.argv = [str(RUNNER), *arguments]
    previous = module.r1.run_condition
    rows = []

    async def timed(
        service, principal, approved, visible, questions, method, condition, calls
    ):
        ordinal = len(rows)
        expected_method = module.METHODS[ordinal // len(module.ARMS)]
        arm = list(module.ARMS)[ordinal % len(module.ARMS)]
        assert method == expected_method and condition == module.ARMS[arm][1]
        start = perf_counter()
        result = await previous(
            service, principal, approved, visible, questions, method, condition, calls
        )
        rows.append(
            {
                "method": method,
                "arm": arm,
                "condition": condition,
                "elapsed_seconds": round(perf_counter() - start, 6),
                "query_count": len(result),
                "search_calls": sum(row["search_calls"] for row in result),
                "fetch_calls": sum(row["fetch_calls"] for row in result),
                "query_encoder_calls": sum(
                    row["query_encoder_calls"] for row in result
                ),
            }
        )
        return result

    module.r1.run_condition = timed
    start = perf_counter()
    status = "failed"
    try:
        module.main()
        assert len(rows) == len(module.METHODS) * len(module.ARMS)
        status = "completed"
    finally:
        module.r1.run_condition = previous
        timings.timing_out.write_text(
            json.dumps(
                {
                    "purpose": "separate runtime/cost telemetry, not part of raw replay equality or quality scoring",
                    "runner_sha256": RUNNER_SHA,
                    "timing_wrapper_sha256": hashlib.sha256(
                        Path(__file__).read_bytes()
                    ).hexdigest(),
                    "status": status,
                    "wall_seconds_including_verification_indexing_and_teardown": round(
                        perf_counter() - start, 6
                    ),
                    "arm_rows": rows,
                },
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - suppress source or credential-bearing payloads
        import traceback

        loc = traceback.extract_tb(error.__traceback__)[-1]
        raise SystemExit(
            f"P2 timing run failed: {type(error).__name__} at line {loc.lineno}"
        ) from None
