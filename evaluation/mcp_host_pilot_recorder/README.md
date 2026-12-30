# Paired three-arm pilot recorder (offline)

See the later [educational evaluation protocol](EDUCATIONAL_EVALUATION.zh.md) and claim-level receipt extension: same legacy schema plus a frozen per-question oracle, retrieval/delivery stage coverage, current-turn authority and actual host/human-review provenance. Existing commands remain valid.

This is a metadata-only recording and descriptive scoring tool, **not a host
connection, AI runner or evidence release authorization**. See the
[connection guide](../../docs/mcp-first-connection.md) and
[deployment decisions](../../docs/mcp-pilot-decision.zh.md).
The examples are wholly fabricated. No model or real host call was made.
No evidence/question/answer text, bearer token, account ID, or secret belongs
in the record. Keep the actual reviewed source and responses offline under
the owner's already approved data handling rules.

## Preregister before any calls

1. Make a private copy of `blank-template.json`. Replace fictional IDs and
   hashes with hashes of independently written prompts/questions, frozen exact
   approved evidence IDs/editions/pages and excerpt digests. Do not include
   answers in prompts. Set fixture_only false only for genuine observations.
   The template's placeholders are invented; an empty record is not a test.
2. Fix one host/model/displayed version, one instruction prompt digest and each
   question digest, fresh independent chats, one output budget, one approved
   evidence pool and available material budget. Commit the evaluation rule
   hash privately before seeing outputs. The no-material arm uses an empty
   pool and zero material budget; direct and MCP arms use the same approved
   pool and allowance. Log actual visible evidence separately, not as equal by assumption.
   If the product cannot expose/hold a budget or model version, record
   unobservable rather than invent a value. Do not run if approval is missing.
3. For each question make three records: no_material (no retrieval or prior
   files), direct_material (provide the exact entire approved excerpt set),
   mcp (same permission set, genuine scheduled search/fetch if available).
   Use fresh chats; avoid an order effect (randomize or counterbalance).
   Direct arm's seen list means actually provided to that host, not proof
   it internally attended to the material. For MCP record only what the
   host exposed or fetched; if unavailable use null rather than zero.
   Tool receipts record distinct verified exact ID, edition hash, physical page
   and content hash; repeated fetch calls remain counted but the receipt
   list contains unique delivered IDs. These counts are not sample sizes.
4. Separately have an independent evaluator compare each response to the
   frozen required point rubric, preferably blind to condition. Mark
   point coverage (met/partial/missing/not_assessed) and point support
   (supported/unsupported/partial/not_assessed/not_applicable). Correctness
   is whether the actual answer statements, not just the retrieved passages,
   are correct. Claim support is entailment by evidence actually delivered;
   citation exactness is correct source/edition/page location and cited
   evidence; citation ability is whether the host actually produced a usable
   citation. Score each separately pass/partial/fail/not_assessed/not_applicable.
   Example: correct factual claim citing the wrong page = correctness pass,
   citation exactness fail; right page but unsupported conclusion = citation
   exactness may pass while claim support fails. No-material citation fields
   may be not_applicable; don't treat them as zero or a free pass.
5. Record elapsed milliseconds, UX category, observed cost category, and
   independently tested revocation if applicable. Do not guess unseen usage
   or fees. All such fields are optional metadata. Do not record real
   host responses here or supply raw source passages to this recorder.

Allowed run states are not_run, blocked_rights, unsupported_host, unobservable,
completed. Non-completed records never enter scores. A completed run whose
contract, question hash, actual exposure, MCP observations or independent
review cannot be verified is excluded from the paired quality denominator
with an explicit reason. A missing record produces a missing-run reason.
Missing specific quality dimensions retain their own denominators.
No pooled quality superiority conclusion is justified by a small pilot,
particularly with route- and account-specific limitations; report paired
denominators and compare with other models only as a separate exploratory arm.

See the [faculty-ready protocol and approval steps](../../docs/mcp-faculty-host-pilot.zh.md) for first two candidate excerpts, neutral instructions, and controlled matched-arm interpretation. A separate print-only `plan_order.py` consumes a frozen question-only JSONL plus its exact SHA. Three connection-smoke families use cyclic orders; twelve independent quality families use each of the six arm orderings twice. All records are explicitly `not_run`. This is reproducible counterbalancing, not a source/question random sample or an automatic host runner.

    python -B plan_order.py --stage smoke --questions frozen-questions.jsonl --question-file-sha <exact-sha> --out planned-order.csv
    python -B test_plan_order.py

## Local commands (Python standard library)

```text
python recorder.py blank-template.json
python recorder.py fictional-example.json
python recorder.py fictional-example.json --format json
python -m unittest -v test_recorder.py
```

Use from this directory on Windows/Linux; no host, network, external model,
API, credentials or DB required. The example has two fictional questions:
one comparable triple and one blocked/not-run; 1/2 denominator. This is
a test of logic, **not readiness or real model performance**.
`fictional-observed.json` is generated locally from the example.

### Observation integrity and denominators

A non-null exposure object or tool-trace object asserts that its entire
observation is available. If only a subset can be verified, leave the
corresponding object null; don't enter a complete-looking empty list or zero.
The other observation may still be recorded if independently complete.
When both are observed, MCP fetched IDs must exactly match the distinct
successful fetch receipts, and fetched IDs must be a subset of seen evidence.
Each receipt must match the frozen exact edition, page and excerpt hash.
Seen means **delivered/provided passages**, not ranked candidate metadata;
a search-only response that contains no passage can legitimately yield
empty seen/fetched and zero visible characters. Nonempty seen requires
positive visible chars, and empty seen requires zero. No-material and
direct-material arms cannot mark their materials as MCP-fetched.
An observed MCP decision not to call tools, or search without fetch, is a
legitimate intent-to-treat outcome if all other criteria pass; it can be
scored as an answer failure, not removed to inflate end-to-end quality.
An opaque trace is explicitly unobservable, not assumed zero.

`arm_denominators` separately gives planned, completed, complete exposure
observed, complete tool trace observed, independently scored correctness,
and paired eligible questions for each arm. Independently scored count
can include a completed mismatched exposure/contract, so it is not itself
a fair comparative denominator. `quality` compares only paired eligible
questions. The 10 synthetic unit tests include eight integrity/privacy
negative subcases and both observed zero-tool and search-only decisions.
An invalid record is rejected without echoing its fields. None of the
examples test live providers or any real model performance.
