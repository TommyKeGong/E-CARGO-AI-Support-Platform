"""Offline application of the frozen MRAdmission1 gate; no unobserved timing."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED = {
    "PROTOCOL.md": "552a8b31423e65d4c13d95201a686891bda5bfccb62082d9f2dc7c8dd5086d8d",
    "run.py": "7191b60af28d20c5d8a440d8525ca220417b70bd22895b2087dfa2ee8585a10c",
    "before.json": "7fa675615645c0ab5b10a770f34202b9a0f1e450a7f32de3ef58b562e3ebd41d",
    "candidate.json": "d65b7802185f82376b8ef1c7f9d0bafaf8ca407fe9b6556cc3dc34a4500a1d8b",
}


def main():
    for file, digest in EXPECTED.items():
        assert hashlib.sha256((HERE / file).read_bytes()).hexdigest() == digest, file
    before, proposed = (
        json.loads((HERE / file).read_text(encoding="utf-8"))
        for file in ("before.json", "candidate.json")
    )
    assert (before["arm"], proposed["arm"]) == ("before", "candidate")
    assert before["authority_delay_s"] == proposed["authority_delay_s"] == 0.4
    assert before["descriptor_sha256"] == proposed["descriptor_sha256"]
    assert [b["requests"] for b in before["actual_bursts"]] == [12, 16]
    assert [b["requests"] for b in proposed["actual_bursts"]] == [12, 16]
    assert any(b["inflight_peak"] > 8 for b in before["actual_bursts"])
    assert all(b["inflight_peak"] <= 8 for b in proposed["actual_bursts"])
    rows = []
    retries_total = 0
    for a, b in zip(before["actual_bursts"], proposed["actual_bursts"], strict=True):
        assert a["label"] == b["label"] and a["requests"] == b["requests"]
        n = a["requests"]
        old = {r["index"]: r for r in a["responses"]}
        new = {r["index"]: r for r in b["responses"]}
        retries = {r["index"]: r for r in b["serial_temporary_retries"]}
        assert len(old) == len(new) == n
        assert set(old) == set(new) == set(range(n))
        assert set(retries) == {i for i, row in new.items() if row["status"] == 503}
        assert len(retries) == len(b["serial_temporary_retries"])
        assert len(retries) == b["statuses"]["503"]
        assert a["statuses"]["503"] == 0 and not a["serial_temporary_retries"]
        assert a["authority_posts_during_burst"] == n
        assert b["authority_posts_during_burst"] == n - len(retries)
        for index, row in old.items():
            ordinary = 200 if row["valid"] else 401
            assert row["status"] == ordinary
            assert new[index]["valid"] == row["valid"]
            actual = retries[index] if index in retries else new[index]
            assert actual["status"] == ordinary
            assert actual["result_sha256"] == row["result_sha256"]
            if index in retries:
                assert new[index]["result_sha256"] is None
        assert a["metadata_200"] and b["metadata_200"] and a["health_200"] and b["health_200"]
        retries_total += len(retries)
        rows.append({
            "label": a["label"], "n": n, "baseline_peak": a["inflight_peak"],
            "candidate_peak": b["inflight_peak"], "baseline_statuses": a["statuses"],
            "candidate_statuses": b["statuses"], "temporary_serial_retries": len(retries),
            "all_eventual_outcomes_equal": True,
            "baseline_initial_burst_wall_ms": a["batch_wall_ms"],
            "candidate_initial_burst_wall_ms": b["batch_wall_ms"],
        })
    assert retries_total > 0
    for arm in (before, proposed):
        assert arm["actual_serial_search_fetch_exact"]
        assert arm["withdrawn_reader_next_401"] and arm["other_reader_200"]
        assert arm["private_cli_and_authority_stopped"] and arm["private_cluster_stopped"]
        assert arm["private_fixture_removed"]
        assert not any(arm[k] for k in ("external_host_calls", "generation_calls", "public_listeners"))
    return {
        "passed_preregistered_gate": True, "source_receipt_replay_only": True,
        "rows": rows, "retry_count": retries_total,
        "all_serial_temporary_retries_matched_ordinary_outcome": True,
        "retry_time_not_recorded": True, "latency_claim": "initial burst only, no end-to-end speed claim",
        "real_host_or_production_load_test": False,
    }


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True, indent=2))
