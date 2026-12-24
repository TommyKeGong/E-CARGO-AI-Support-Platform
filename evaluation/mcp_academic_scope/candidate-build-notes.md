# Candidate pool handoff

Use **candidate-metadata-v2.jsonl**, corresponding to private text
`../p1-approved/p1-candidates-v2.jsonl` and candidate-receipt-v2.json.
The earlier unversioned 326-span draft is superseded, not a candidate cohort;
it had temporarily re-filtered the existing historic licensed spans before the
instruction to retain the old 265. Final scope and question hashes are unchanged.
The draft also preceded independent discovery of old peer-review overlay content
in the updated offload PDF; v2 excludes all physical pages 7 and 22–28. The
receipt records exclusions. This is not a comparison of rankings or answers;
no ranking, qrels or model output informed either candidate construction.

265 previous entries retain their original stable IDs, offsets and text hashes.
67 new entries are generated mechanically through sentence bounds and risk
thresholds and have not been independently admitted. The author of this utility
also authored P1 questions, so the candidate construction is deterministic,
question-free as a program, not blinded human/expert annotation. The reviewer
must independently inspect each new candidate against the current-version visual
PDF layer and reject incomplete sentence, caption/table, formula/code, quoted
or nonauthor material, duplicated overlay content, personal data, and any other
uncertain spans. Existing prior-release pool is held unchanged per instruction,
with diagnostic flags recorded (not new approval). Preserve all holds and
exact provenance. Only benchmark-to-self isolated loopback after agent scope
verification; no real platform/production permissions.

Reproduction from repository (must write text under the sibling isolated folder
and use new exclusive output filenames):
```sh
PYTHONDONTWRITEBYTECODE=1 ../.venv/bin/python \
 evaluation/mcp_academic_scope/build_candidates.py \
 --metadata evaluation/mcp_academic_scope/replay-metadata.jsonl \
 --receipt evaluation/mcp_academic_scope/replay-receipt.json \
 --private-candidates ../p1-approved/replay-candidates.jsonl
```
Check digests against v2 receipt. No repository PDF, full passage text, vector,
or qrels.
