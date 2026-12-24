# Independent L3 draft acceptance

Run 13 unit cases:
```sh
PYTHONPATH=backend ../.venv/bin/python -B -m pytest -q -p no:cacheprovider \
  evaluation/mcp_review_draft/test_review_draft.py
```

Run actual independent subprocess CLI smoke using synthetic UTF-8 and generated
fictional PDF inputs:
```sh
mkdir -p evaluation/mcp_review_draft/.work
PYTHONPATH=backend ../.venv/bin/python -B evaluation/mcp_review_draft/run.py \
  --scratch "$(realpath evaluation/mcp_review_draft/.work)" \
  --receipt evaluation/mcp_review_draft/observed-replay.json
```

Optional independently worker-verified public publisher PDF (local only): add
`--licensed-pdf /absolute/approved/gmraccf.pdf`. The exact file SHA, physical
page count, normalized physical page 2 SHA and normalized characters 0–434
SHA must match the independent verification. This supplies declared public
bibliographic metadata and license reference, with a fictional candidate
review scope, not actual authorization. No other file in the source folder
is opened. Do not supply a different source as this pinned real-case check.

Actual final run: 19 CLI subprocesses, 16/16 checks and 13/13 unit cases;
repeated and reordered queue bytes matched, changed artifact pin/metadata/
coordinates/recipient scope generated fresh IDs, unapproved/incomplete/
duplicate/overlap input refused or held, no overwrite/symlink, metadata-only
outputs, actual unchanged L1 catalog and release parser denied exact draft.
The worker-confirmed GMRACCF publisher PDF had 15 physical pages, and page 2
normalized span 0–434 matched its independently declared SHA. The draft
candidate remained **pending, release_authority=false** despite the CC BY4
declaration. The synthetic queue and licensed queue hashes matched on two
independent runs. All temporary test artifacts were destroyed. No database
or network calls in this code path (not a network-packet capture).
