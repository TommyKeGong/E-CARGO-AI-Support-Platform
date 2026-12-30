"""Bounded one-answer owner-authorized private MCP STDIO; never public or bulk export."""
from __future__ import annotations
import argparse
import asyncio
import hashlib
import json
import logging
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_corpus import OwnerCorpusRepository
from app.evidence.service import Evidence, EvidenceService
from app.evidence.mcp_adapter import make_server

from app.evidence.owner_private_scope import BoundedService, RECIPIENT, SCHEMA, MAX_SEARCH, MAX_FETCH, MAX_CALLS, MAX_CHARS, MAX_TOTAL, TTL, sha, canonical, excerpt

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index",required=True,type=Path);p.add_argument("--index-sha",required=True)
    p.add_argument("--grant",required=True,type=Path);p.add_argument("--grant-sha",required=True);p.add_argument("--receipt",required=True,type=Path)
    a=p.parse_args();logging.disable(logging.CRITICAL)
    try:
        if not all(x.is_absolute() for x in (a.index,a.grant,a.receipt)) or a.receipt.parent!=a.grant.parent or a.receipt.exists():
            raise ValueError("New private session required")
        s=BoundedService(a.index,a.index_sha,a.grant,a.grant_sha,a.receipt)
        try:asyncio.run(make_server(s,lambda:RECIPIENT).run_stdio_async())
        finally:s.close()
    except KeyboardInterrupt:return 0
    except Exception:
        p.exit(1,"Private evidence session unavailable.\n")
    return 0

if __name__=="__main__":raise SystemExit(main())