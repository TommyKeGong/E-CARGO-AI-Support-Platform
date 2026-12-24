"""Functional fault injection around real private filesystem and mocked read-only broker."""

from __future__ import annotations

import argparse
import json
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from app.evidence import pack_export as export
from app.evidence.operator_input import canonical, sha

OPAQUE = b'{"fixture":"synthetic publication bytes"}\n'
OTHER = b"competing publisher's original bytes"
SECRET_ERROR = "synthetic diagnostic content must never be returned"


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    deployment = str(uuid.uuid4())
    suffix = deployment.replace("-", "")[:12]
    target = tmp_path / "target.json"
    request = tmp_path / "request.json"
    plan = tmp_path / "review.json"
    output = tmp_path / "snapshot.json"
    target.write_bytes(
        canonical(
            {
                "format": 1,
                "deployment": deployment,
                "host": "127.0.0.1",
                "port": 54321,
                "database": "mcp_candidate_" + deployment.replace("-", ""),
                "operator": "mcp_op_" + suffix,
                "reader": "mcp_read_" + suffix,
                "allowed_principals": ["one"],
            }
        )
    )
    item = {
        "id": "ev1_" + "a" * 64,
        "source": "fictional",
        "edition": "b" * 64,
        "locator": "fictional p1",
        "pdf_page": 1,
        "text_sha256": "c" * 64,
    }
    request.write_bytes(
        canonical(
            {
                "format": 1,
                "purpose": export.PURPOSE,
                "deployment": deployment,
                "recipient": "one",
                "consumer": "fictional",
                "items": [item],
            }
        )
    )
    target.chmod(0o600)
    request.chmod(0o600)

    @contextmanager
    def broker(_target):
        yield object(), 0

    monkeypatch.setattr(export, "reader", broker)
    monkeypatch.setattr(export, "assemble", lambda _conn, _req: (OPAQUE, [item]))

    def argv(mode, approval=None, plan_file=plan, output_file=output):
        args = [
            mode,
            "--target",
            str(target),
            "--request",
            str(request),
            "--plan",
            str(plan_file),
            "--output",
            str(output_file),
        ]
        if approval is not None:
            args += ["--approved-plan-sha", approval, "--acknowledge-copy"]
        return args

    def direct_args(plan_file):
        return argparse.Namespace(
            mode="dry-run",
            target=target,
            request=request,
            plan=plan_file,
            output=output,
            approved_plan_sha=None,
            acknowledge_copy=False,
        )

    return plan, output, argv, direct_args


def call(capsys, args):
    code = export.main(args)
    captured = capsys.readouterr()
    assert captured.err == ""
    assert (
        SECRET_ERROR not in captured.out and OPAQUE.decode().strip() not in captured.out
    )
    return code, json.loads(captured.out)


def reviewed(capsys, argv):
    code, result = call(capsys, argv("dry-run"))
    assert code == 0 and not result["snapshot_written"]
    return result["plan_sha256"]


def test_preexisting_file_is_not_newly_written(fixture, capsys):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)
    output.write_bytes(OTHER)
    code, receipt = call(capsys, argv("export", approval))
    assert code == 1
    assert receipt == {"status": "unavailable-or-unapproved", "snapshot_written": False}
    assert output.read_bytes() == OTHER


def test_broker_closure_after_snapshot_link(fixture, capsys, monkeypatch):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)

    @contextmanager
    def broken_broker(_target):
        yield object(), 0
        raise RuntimeError(SECRET_ERROR)

    monkeypatch.setattr(export, "reader", broken_broker)
    code, receipt = call(capsys, argv("export", approval))
    assert code == 1
    assert receipt == {
        "status": "published-cleanup-uncertain",
        "snapshot_written": True,
        "temporary_cleanup_uncertain": False,
        "warning": export.WARN,
        "expected_file_sha256": sha(OPAQUE),
    }
    assert output.read_bytes() == OPAQUE


def test_broker_closure_after_review_plan(fixture, capsys, monkeypatch):
    plan, output, argv, _ = fixture

    @contextmanager
    def broken_broker(_target):
        yield object(), 0
        raise RuntimeError(SECRET_ERROR)

    monkeypatch.setattr(export, "reader", broken_broker)
    code, receipt = call(capsys, argv("dry-run"))
    assert code == 1
    assert receipt == {
        "status": "published-cleanup-uncertain",
        "snapshot_written": False,
        "plan_written": True,
        "temporary_cleanup_uncertain": False,
        "expected_file_sha256": sha(plan.read_bytes()),
    }
    assert not output.exists()


def test_broker_failure_before_publication(fixture, capsys, monkeypatch):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)

    @contextmanager
    def broken_broker(_target):
        raise RuntimeError(SECRET_ERROR)
        yield object(), 0

    monkeypatch.setattr(export, "reader", broken_broker)
    code, receipt = call(capsys, argv("export", approval))
    assert code == 1
    assert receipt == {"status": "unavailable-or-unapproved", "snapshot_written": False}
    assert not output.exists()


def fail_temp_unlink(monkeypatch):
    real_unlink = Path.unlink

    def broken_unlink(path, *args, **kwargs):
        if path.name.startswith(".pending-export-"):
            raise OSError(SECRET_ERROR)
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", broken_unlink)


def test_staging_cleanup_after_link(fixture, capsys, monkeypatch):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)
    with monkeypatch.context() as patch:
        fail_temp_unlink(patch)
        code, receipt = call(capsys, argv("export", approval))
    assert code == 1
    assert receipt["status"] == "published-cleanup-uncertain"
    assert receipt["snapshot_written"] is True
    assert receipt["temporary_cleanup_uncertain"] is True
    assert receipt["expected_file_sha256"] == sha(OPAQUE)
    assert output.read_bytes() == OPAQUE
    # Delete only this test's lingering staging hardlink, never its published path.
    pending = list(output.parent.glob(".pending-export-*"))
    assert len(pending) == 1 and pending[0].stat().st_mode & 0o777 == 0o600
    pending[0].unlink()
    assert output.read_bytes() == OPAQUE


def test_staging_cleanup_before_link(fixture, capsys, monkeypatch):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)

    def broken_fsync(_fd):
        raise OSError(SECRET_ERROR)

    with monkeypatch.context() as patch:
        patch.setattr(export.os, "fsync", broken_fsync)
        fail_temp_unlink(patch)
        code, receipt = call(capsys, argv("export", approval))
    assert code == 1
    assert receipt["status"] == "staging-cleanup-uncertain"
    assert receipt["snapshot_written"] is False
    assert receipt["temporary_cleanup_uncertain"] is True
    assert not output.exists()
    pending = list(output.parent.glob(".pending-export-*"))
    assert len(pending) == 1 and pending[0].stat().st_mode & 0o777 == 0o600
    pending[0].unlink()


@pytest.mark.parametrize("actually_linked", [False, True])
def test_unexpected_link_exception_is_uncertain(
    fixture, capsys, monkeypatch, actually_linked
):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)
    real_link = export.os.link

    def injected_link(src, dst, **kwargs):
        # Model a failure/interruption from a wrapped syscall, including the
        # boundary immediately after the actual link but before it reports success.
        if actually_linked:
            real_link(src, dst, **kwargs)
        raise OSError(SECRET_ERROR)

    monkeypatch.setattr(export.os, "link", injected_link)
    code, receipt = call(capsys, argv("export", approval))
    assert code == 1
    assert receipt["status"] == "publication-outcome-uncertain"
    assert receipt["snapshot_written"] is None
    assert receipt["expected_file_sha256"] == sha(OPAQUE)
    assert output.exists() == actually_linked
    if actually_linked:
        assert output.read_bytes() == OPAQUE


def test_atomic_link_competitor_not_overwritten(fixture, capsys, monkeypatch):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)
    real_link = export.os.link

    def competitor(src, dst, **kwargs):
        # Another process wins after our existence preflight but before link().
        Path(dst).write_bytes(OTHER)
        return real_link(src, dst, **kwargs)

    monkeypatch.setattr(export.os, "link", competitor)
    code, receipt = call(capsys, argv("export", approval))
    assert code == 1
    assert receipt == {"status": "unavailable-or-unapproved", "snapshot_written": False}
    assert output.read_bytes() == OTHER


def test_interrupt_after_link_does_not_claim_denial(fixture, capsys, monkeypatch):
    _, output, argv, _ = fixture
    approval = reviewed(capsys, argv)
    real_link = export.os.link

    def interrupted(src, dst, **kwargs):
        real_link(src, dst, **kwargs)
        raise KeyboardInterrupt

    monkeypatch.setattr(export.os, "link", interrupted)
    code, receipt = call(capsys, argv("export", approval))
    assert code == 130
    assert receipt["status"] == "publication-outcome-uncertain"
    assert receipt["snapshot_written"] is None
    assert output.read_bytes() == OPAQUE


def test_same_second_same_request_destination_distinct_plan(fixture):
    plan, output, _, direct_args = fixture
    a = export.operation(direct_args(plan), clock=lambda: 123456)
    second = plan.with_name("second.json")
    b = export.operation(direct_args(second), clock=lambda: 123456)
    one, two = json.loads(plan.read_bytes()), json.loads(second.read_bytes())
    assert one["created"] == two["created"] == 123456
    assert one["plan_id"] != two["plan_id"] and a["plan_sha256"] != b["plan_sha256"]
    assert not output.exists()
