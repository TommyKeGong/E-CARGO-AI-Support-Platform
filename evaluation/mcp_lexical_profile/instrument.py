"""Evaluation-only observer; actual service calls unchanged, no profile argument data logged."""

from __future__ import annotations

import cProfile
import json
import pstats
import sys
import threading
import time
from pathlib import Path

from app.evidence import candidate_runtime as runtime
from app.evidence import service, sql_repository
from mcp.server.mcpserver.utilities.func_metadata import FuncMetadata
from sqlalchemy import event
from sqlalchemy.engine import Engine

OUT = Path(sys.argv.pop(1))
local = threading.local()
lock = threading.Lock()


def emit(row):
    with lock, OUT.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


@event.listens_for(Engine, "before_cursor_execute")
def before(_conn, _cursor, _statement, _params, context, _many):
    if getattr(local, "active", False):
        context._pfr_started = time.perf_counter()


@event.listens_for(Engine, "after_cursor_execute")
def after(_conn, _cursor, _statement, _params, context, _many):
    started = getattr(context, "_pfr_started", None)
    if started is not None and getattr(local, "active", False):
        local.sql_ms += (time.perf_counter() - started) * 1000
        local.sql_count += 1


def profile_method(fn, method):
    def wrapped(self, principal, value):
        kind = (
            "fetch"
            if method == "fetch"
            else "doi"
            if value.startswith("10.")
            else "broad"
        )
        local.active = True
        local.sql_ms = 0.0
        local.sql_count = 0
        prof = cProfile.Profile()
        local.stages = {}
        wall = time.perf_counter()
        cpu = time.thread_time()
        ok = False
        try:
            prof.enable()
            result = fn(self, principal, value)
            ok = True
            return result
        finally:
            prof.disable()
            cpu_ms = (time.thread_time() - cpu) * 1000
            wall_ms = (time.perf_counter() - wall) * 1000
            local.active = False
            groups = {}
            for (path, _line, name), (
                primitive,
                calls,
                self_sec,
                cumulative_sec,
                _callers,
            ) in pstats.Stats(prof).stats.items():
                file = Path(path).name
                label = None
                if file == "service.py" and name in {
                    "id",
                    "lexical",
                    "_tokens",
                    "__post_init__",
                    "listing",
                    "document",
                    "search",
                    "fetch",
                }:
                    label = f"service.{name}"
                elif file == "sql_repository.py" and name in {
                    "decoded",
                    "visible",
                    "permitted_select",
                }:
                    label = f"repository.{name}"
                elif file == "encoder.py" and name in {"encode", "iterencode"}:
                    label = f"json.{name}"
                elif name == "<built-in method builtins.sorted>":
                    label = "python.sorted"
                if label:
                    record = groups.setdefault(
                        label,
                        {
                            "calls": 0,
                            "primitive_calls": 0,
                            "self_wall_ms": 0.0,
                            "inclusive_wall_ms": 0.0,
                        },
                    )
                    record["calls"] += calls
                    record["primitive_calls"] += primitive
                    record["self_wall_ms"] += self_sec * 1000
                    record["inclusive_wall_ms"] += cumulative_sec * 1000
            emit(
                {
                    "kind": kind,
                    "ok": ok,
                    "service_wall_ms": wall_ms,
                    "service_thread_cpu_ms": cpu_ms,
                    "sql_cursor_execute_wall_ms": local.sql_ms,
                    "sql_cursor_execute_count": local.sql_count,
                    "groups": groups,
                    "coarse_stages": local.stages,
                }
            )

    return wrapped


def stage(fn, label):
    def wrapped(*args, **kwargs):
        start = time.perf_counter()
        cpu = time.thread_time()
        try:
            return fn(*args, **kwargs)
        finally:
            if getattr(local, "active", False):
                local.stages[label] = {
                    "wall_ms": (time.perf_counter() - start) * 1000,
                    "thread_cpu_ms": (time.thread_time() - cpu) * 1000,
                }

    return wrapped


sql_repository.SQLRepository.visible = stage(
    sql_repository.SQLRepository.visible, "repository_visible"
)
service.lexical = stage(service.lexical, "lexical")
runtime.SafeEvidenceService.search = profile_method(
    runtime.SafeEvidenceService.search, "search"
)
runtime.SafeEvidenceService.fetch = profile_method(
    runtime.SafeEvidenceService.fetch, "fetch"
)
original = FuncMetadata.convert_result


def convert(self, result):
    start = time.perf_counter()
    cpu = time.thread_time()
    try:
        return original(self, result)
    finally:
        emit(
            {
                "kind": "sdk_convert",
                "model_type": type(result).__name__,
                "wall_ms": (time.perf_counter() - start) * 1000,
                "thread_cpu_ms": (time.thread_time() - cpu) * 1000,
            }
        )


FuncMetadata.convert_result = convert
if __name__ == "__main__":
    runtime.main()
