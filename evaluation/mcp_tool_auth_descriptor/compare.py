"""Compare two actual descriptor-regression receipts; no new requests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED = [{"type": "oauth2", "scopes": ["evidence:read"]}]


def run():
    paths = [HERE / "before.json", HERE / "after.json"]
    before, after = (json.loads(p.read_text(encoding="utf-8")) for p in paths)
    assert {k: v for k, v in before.items() if k != "sessions"} == {
        k: v for k, v in after.items() if k != "sessions"
    }
    assert before["tool_calls"] == 24
    assert len(before["sessions"]) == 6
    assert set(before["sessions"]) == set(after["sessions"])
    stdio = protected = 0
    for key, old in before["sessions"].items():
        new = after["sessions"][key]
        assert {k: v for k, v in old.items() if k != "advertised_oauth_scopes"} == {
            k: v for k, v in new.items() if k != "advertised_oauth_scopes"
        }, key
        if key.startswith("stdio-"):
            assert old == new
            stdio += 1
        else:
            assert old["advertised_oauth_scopes"] == {"fetch": None, "search": None}
            assert new["advertised_oauth_scopes"] == {
                t: EXPECTED for t in ("search", "fetch")
            }
            assert (new["anonymous"], new["missing_scope"], new["withdrawn"],
                    new["resource_discovery"]) == (401, 403, 401, 200)
            protected += 1
    return {
        "comparison_only_not_new_runtime_execution": True,
        "before_tool_calls": before["tool_calls"],
        "after_tool_calls": after["tool_calls"],
        "stdio_sessions_exact": stdio,
        "protected_sessions_exact_except_advertised_oauth_descriptor": protected,
        "before_sha256": hashlib.sha256(paths[0].read_bytes()).hexdigest(),
        "after_sha256": hashlib.sha256(paths[1].read_bytes()).hexdigest(),
        "actual_commercial_host_tested": False,
    }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
