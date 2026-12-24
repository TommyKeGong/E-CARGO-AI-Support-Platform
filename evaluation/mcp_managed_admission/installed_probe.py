"""Qualify the new 09e46d7 installed operator artifact, not another source run."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
MANAGED = ROOT / "evaluation/mcp_managed_runtime"
COMMIT = "09e46d787781fd713616ff5308bc1e2f6920fdb5"
VERSION = "1.0.0+git.09e46d787781"
WHEEL_SHA = "1b5492c197ac860b687cab496a591ffd25b0f977e10aa0375d35e5cc82990457"
WHEEL_BYTES = 62929
MANIFEST_SHA = "8f66231dc3ac5dd133537336df2d8d4fd54408952c591e198e1cfb88c22d368f"
PROBE_SHA = "bdb38548d00806bc2cfb49dcbe2c5729b017658bce512ded11703d2ea4eb50d0"
INTEGRATION_SHA = "9c0110bc0f55a5ff36ffe676537a0b307edcadfad634dea926ed9441240d06e1"
BURST_SHA = "7191b60af28d20c5d8a440d8525ca220417b70bd22895b2087dfa2ee8585a10c"
UNIT_SHA = "5d57d4839b3112f6f5a27eeb4b166af928202355dfc9b0421e5164ddf3aaaf16"
BASELINE_SHA = "7fa675615645c0ab5b10a770f34202b9a0f1e450a7f32de3ef58b562e3ebd41d"


def pin(path, digest):
    b = path.read_bytes()
    assert hashlib.sha256(b).hexdigest() == digest
    return b


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = obj
    spec.loader.exec_module(obj)
    return obj


def dump(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, sort_keys=True, indent=2)
        f.write("\n")


def gate(candidate):
    # Compare with the actual previously frozen before-arm statuses; no
    # baseline rerun, no scheduling/timing claim, no unobserved retry times.
    baseline = json.loads(pin(HERE/"before.json", BASELINE_SHA))
    assert baseline["descriptor_sha256"] == candidate["descriptor_sha256"]
    assert baseline["authority_delay_s"] == candidate["authority_delay_s"] == .4
    rows = []
    for old, new in zip(baseline["actual_bursts"], candidate["actual_bursts"], strict=True):
        assert old["label"] == new["label"] and old["requests"] == new["requests"]
        n = old["requests"]
        previous = {r["index"]:r for r in old["responses"]}
        initial = {r["index"]:r for r in new["responses"]}
        retries = {r["index"]:r for r in new["serial_temporary_retries"]}
        assert set(previous) == set(initial) == set(range(n))
        assert len(retries) == len(new["serial_temporary_retries"]) == new["statuses"]["503"]
        assert set(retries) == {i for i,r in initial.items() if r["status"] == 503}
        assert old["inflight_peak"] > 8 and new["inflight_peak"] <= 8
        assert new["authority_posts_during_burst"] == n-len(retries)
        for index, row in previous.items():
            final = retries[index] if index in retries else initial[index]
            assert row["valid"] == initial[index]["valid"]
            assert row["status"] == final["status"] == (200 if row["valid"] else 401)
            assert row["result_sha256"] == final["result_sha256"]
            if index in retries:
                assert initial[index]["result_sha256"] is None
        assert new["metadata_200"] and new["health_200"]
        rows.append({"label":new["label"],"requests":n,
                     "baseline_peak":old["inflight_peak"],"installed_peak":new["inflight_peak"],
                     "baseline_ordinary_statuses":old["statuses"],"installed_initial_statuses":new["statuses"],
                     "temporary_serial_retries":len(retries),"all_eventual_outcomes_equal":True,
                     "baseline_initial_burst_wall_ms":old["batch_wall_ms"],
                     "installed_initial_burst_wall_ms":new["batch_wall_ms"]})
    assert [r["requests"] for r in rows] == [12,16]
    assert sum(r["temporary_serial_retries"] for r in rows) > 0
    assert all(candidate[key] for key in (
        "actual_serial_search_fetch_exact","withdrawn_reader_next_401","other_reader_200",
        "private_cli_and_authority_stopped","private_cluster_stopped","private_fixture_removed",
    ))
    assert not any(candidate[k] for k in ("external_host_calls","generation_calls","public_listeners"))
    return {"gate_passed":True,"actual_installed_candidate":True,
            "historical_source_baseline_sha256":BASELINE_SHA,"rows":rows,
            "retry_count":sum(r["temporary_serial_retries"] for r in rows),
            "timing_limit":"Initial burst only; retries have real additional cost not timed here.",
            "real_provider_host_or_production_claim":False}


def exercise(args):
    pin(MANAGED/"wheel_probe.py",PROBE_SHA)
    pin(MANAGED/"run.py",INTEGRATION_SHA)
    pin(HERE/"run.py",BURST_SHA)
    source_unit=pin(HERE/"test_admission.py",UNIT_SHA)
    assert source_unit.count(b"from app.evidence.managed_runtime import")==1
    wheel=args.wheel.resolve(strict=True)
    assert len(pin(wheel,WHEEL_SHA))==WHEEL_BYTES
    venv=args.venv.absolute()
    scratch=args.scratch.resolve(strict=True)
    assert not any(scratch.iterdir())
    args.outdir.mkdir(mode=0o700,exist_ok=False)
    sys.path.insert(0,str(MANAGED))
    probe=module("installed_mr_original_probe", MANAGED/"wheel_probe.py")
    admission=module("installed_mr_frozen_admission",HERE/"run.py")
    assert probe.integration is admission.integration
    i=probe.integration
    with (
        patch.object(probe,"EXPECTED_COMMIT",COMMIT),
        patch.object(probe,"EXPECTED_VERSION",VERSION),
        patch.object(probe,"EXPECTED_WHEEL",WHEEL_SHA),
        patch.object(probe,"WHEEL_BYTES",WHEEL_BYTES),
    ):
        # Prior 17-boundary qualification; every server launched from the
        # exact installed wheel by the original probe, not by source.
        path=args.outdir/"installed-qualification.json"
        probe.exercise(SimpleNamespace(venv=venv,scratch=scratch,pg_bin=args.pg_bin,
                                      wheel=wheel,out=path))
        info=json.loads(path.read_text())
        assert info["source_manifest_sha256"]==MANIFEST_SHA
        assert info["exact_source_commit"]==COMMIT and info["installed_version"]==VERSION
        assert info["package_manifest_files"]==18
        print("Installed actual 17-boundary managed runtime passed",flush=True)
        with tempfile.TemporaryDirectory(dir=scratch.parent,prefix="installed-admission-empty-") as tmp:
            empty=Path(tmp)
            entry,env,meta=probe.verify_installation(venv,empty,wheel)
            assert meta["source_manifest_sha256"]==MANIFEST_SHA

            def installed_command(config):
                return [str(entry),"--enable-managed-local","--config",str(config)]

            def isolated_env(dsn,secret):
                return dict(env,**{i.runtime.DATABASE_ENV:dsn,i.runtime.SECRET_ENV:secret})

            with (
                patch.object(i,"command",installed_command),
                patch.object(i,"isolated_env",isolated_env),
                patch.object(i,"launch_cwd",lambda _cfg:empty),
                patch.object(i,"EXPECTED_SOFTWARE_VERSION",VERSION),
            ):
                candidate=admission.run_trial(i.exact_binaries(args.pg_bin),scratch,"candidate")
            assert not any(empty.iterdir()) and not any(scratch.iterdir())
            candidate.update({"runtime":"installed managed-local wheel console",
                              "installed_version":VERSION,"wheel_sha256":WHEEL_SHA,
                              "source_manifest_sha256":MANIFEST_SHA,
                              "actual_console_entrypoint":True,"empty_cwd_before_after_unchanged":True,
                              "source_pythonpath":False})
            dump(args.outdir/"installed-admission.json",candidate)
            verified=gate(candidate)
            dump(args.outdir/"installed-admission-vs-source.json",verified)
            print("Installed actual slow-authority admission gate passed",flush=True)
            # Run the exact direct ASGI unit test under the actually installed
            # namespace. Fixed import relocation only, no behavioral change.
            corrected=source_unit.replace(b"from app.evidence.managed_runtime import",
                                          b"from ecargo_evidence_server.managed_runtime import")
            with tempfile.TemporaryDirectory(dir=scratch.parent,prefix="installed-admission-unit-") as u:
                script=Path(u)/"installed_unit.py"
                script.write_bytes(corrected)
                proc=subprocess.run([str(venv/"bin/python"),"-I","-B",str(script)],
                                    cwd=empty,env=env,capture_output=True,text=True,
                                    timeout=35,check=True)
                assert "Ran 1 test" in proc.stderr and "OK" in proc.stderr
            assert not any(empty.iterdir()) and not any(scratch.iterdir())
            dump(args.outdir/"installed-asgi-unit.json",{
                "installed_version":VERSION,"original_unit_sha256":UNIT_SHA,
                "single_import_relocation":True,
                "relocated_unit_sha256":hashlib.sha256(corrected).hexdigest(),
                "actual_test_methods":1,"passed":True,"exit_code":proc.returncode,
                "no_new_network_or_model":True,"empty_cwd_unchanged":True})
    print("All actual independent installed qualification stages passed",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("venv","wheel","pg-bin","scratch","outdir"):
        p.add_argument("--"+n,type=Path,required=True)
    exercise(p.parse_args())
