"""Try one evidence question using a locally installed E-CARGO evidence wheel.

No model, remote AI host, network connector or credential required.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.resources
import logging
import os
import re
import sys
import tempfile
from pathlib import Path

ID = re.compile(r"ev1_[0-9a-f]{64}\Z")


def display(value):
    # Escape every non-printable character including terminal escape, newline,
    # bidi and other Unicode controls. Preserve printable Unicode content.
    if type(value) is int:
        return str(value)
    if not isinstance(value, str):
        raise TypeError("unexpected display field")
    return "".join(
        c
        if c.isprintable()
        else (f"\\u{ord(c):04x}" if ord(c) <= 0xFFFF else f"\\U{ord(c):08x}")
        for c in value
    )


def console():
    if sys.prefix == sys.base_prefix:
        raise ValueError("isolated venv required")
    prefix = Path(sys.prefix).absolute()
    path = prefix / (
        "Scripts/ecargo-evidence-local.exe"
        if os.name == "nt"
        else "bin/ecargo-evidence-local"
    )
    if (
        not path.is_file()
        or path.is_symlink()
        or path.resolve().parent != path.parent.resolve()
    ):
        raise ValueError("installed local console required")
    return path


def selected(value, size):
    if not isinstance(value, str) or not re.fullmatch("[0-9]{1,2}", value):
        raise ValueError("invalid selection")
    n = int(value)
    if not 0 <= n <= size:
        raise ValueError("selection outside results")
    return n


def validate_listing(row):
    if (
        not isinstance(row, dict)
        or set(row) != {"id", "title", "url"}
        or not isinstance(row["id"], str)
        or not ID.fullmatch(row["id"])
        or not isinstance(row["title"], str)
        or not isinstance(row["url"], str)
    ):
        raise ValueError("unexpected search result")
    return row


async def try_question(server, query, choose):
    from mcp import Client

    async with Client(server, read_timeout_seconds=15) as client:
        result = await client.call_tool("search", {"query": query})
        if result.is_error:
            print(
                "Search unavailable or ambiguous. Ask about one known source or topic."
            )
            return 1
        data = result.structured_content
        if (
            not isinstance(data, dict)
            or set(data) != {"results"}
            or not isinstance(data["results"], list)
            or len(data["results"]) > 5
        ):
            raise ValueError("unexpected search response")
        listings = [validate_listing(row) for row in data["results"]]
        if len({row["id"] for row in listings}) != len(listings):
            raise ValueError("duplicate evidence IDs")
        if not listings:
            print(
                "No approved evidence returned. This does not establish whether the claim is true or false."
            )
            return 0
        for n, row in enumerate(listings, 1):
            print(
                f"{n}. {display(row['title'])}\n   ID: {row['id']}\n   Source: {display(row['url'])}"
            )
        try:
            n = selected(choose(), len(listings))
        except (ValueError, EOFError):
            print("Invalid selection; nothing fetched.")
            return 2
        if n == 0:
            print("No evidence fetched.")
            return 0
        item = listings[n - 1]
        result = await client.call_tool("fetch", {"id": item["id"]})
        if result.is_error:
            print(
                "Selected evidence unavailable, possibly withdrawn or replaced. No excerpt displayed."
            )
            return 1
        doc = result.structured_content
        if (
            not isinstance(doc, dict)
            or set(doc) != {"id", "title", "url", "text", "metadata"}
            or any(doc.get(k) != item[k] for k in item)
        ):
            raise ValueError("unexpected fetched evidence")
        meta = doc["metadata"]
        if not isinstance(meta, dict) or not {
            "edition",
            "locator",
            "pdf_page",
        }.issubset(meta):
            raise ValueError("missing provenance")
        if (
            not isinstance(meta["edition"], str)
            or not re.fullmatch("[0-9a-f]{64}", meta["edition"])
            or type(meta["pdf_page"]) is not int
        ):
            raise ValueError("unexpected provenance")
        # Prepare all fields before printing the excerpt.
        excerpt = display(doc["text"])
        fields = [
            ("Evidence ID", doc["id"]),
            ("Source", doc["url"]),
            ("Physical page", meta["pdf_page"]),
            ("Version", meta["edition"]),
            ("Locator", meta["locator"]),
        ] + [
            (k, meta[k])
            for k in ("doi", "isbn", "attribution", "license_url")
            if k in meta
        ]
        rendered = "\n".join(f"{label}: {display(value)}" for label, value in fields)
        print("\nFetched exact evidence (not a generated answer):")
        print(rendered)
        print("Excerpt:", excerpt)
        return 0


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid local evidence options. See --help.\n")


def main(argv=None):
    p = Parser(description=__doc__)
    p.add_argument("--query", help="one search question (omit to enter interactively)")
    p.add_argument(
        "--pack", type=Path, help="operator-approved absolute local pack path"
    )
    p.add_argument("--principal", help="explicit pack principal")
    choices = p.add_mutually_exclusive_group()
    choices.add_argument(
        "--select", help="one result number (0 = list only; default 1)"
    )
    choices.add_argument(
        "--choose", action="store_true", help="prompt for result after listing"
    )
    args = p.parse_args(argv)
    logging.disable(logging.CRITICAL)
    try:
        if (args.pack is None) != (args.principal is None) or (
            args.pack is not None
            and (
                not args.pack.is_absolute()
                or not re.fullmatch("[A-Za-z0-9_.-]{1,64}", args.principal)
            )
        ):
            raise ValueError("explicit pack binding required")
        if args.select is not None:
            selected(args.select, 5)
        command = console()
        from mcp import StdioServerParameters

        query = (
            args.query if args.query is not None else input("One evidence question: ")
        )
        if not query.strip() or len(query) > 512:
            raise ValueError("question length")
        with tempfile.TemporaryDirectory(prefix="ecargo-evidence-try-") as tmp:
            tmp = Path(tmp)
            if args.pack is None:
                print("Fictional built-in corpus (not real papers).")
                pack = tmp / "synthetic.json"
                content = (
                    importlib.resources.files("ecargo_evidence_local")
                    .joinpath("synthetic.json")
                    .read_bytes()
                )
                fd = os.open(pack, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as out:
                    out.write(content)
                principal = "local-demo"
            else:
                print(
                    "Explicit operator-approved local pack; evidence stays on this machine."
                )
                pack, principal = args.pack, args.principal
            server = StdioServerParameters(
                command=str(command),
                args=["--pack", str(pack), "--principal", principal],
                cwd=tmp,
                env={"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
            )
            choose = (
                (lambda: input("Choose one result (0 = none): "))
                if args.choose
                else (lambda: args.select or "1")
            )
            return asyncio.run(try_question(server, query, choose))
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 -- never echo a path or a tool payload from a third-party error.
        print(
            "Local evidence session unavailable or invalid. Use an installed local venv and explicit approved pack, if any."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
