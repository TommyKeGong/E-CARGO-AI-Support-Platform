# Stage 1 review: sourced multi-turn constraints

**Status: isolated candidate, not part of this branch's runtime and not
deployed by this documentation update.** The session-capacity change is
separate and is not included.

## What the retrospective found

In a small, earlier synthetic real-Qwen smoke, the warmed chatbot recorded
the initial facts in one English conversation but missed the next turn's
combined simultaneous limit and repeated its question. The initial
non-warmed attempt also did not yield usable structured facts; the precise
reason for that attempt was not established. These are observed limitations,
not a model-quality or bilingual acceptance result.

The separate Stage 1 R2 candidate records a **combined limit in a time
window** distinct from inventory, headcount, or an individual assignment
limit. It preserves the cited utterance and source turn, keeps ambiguous or
missing fields unconfirmed, and only updates a reviewed value after
revision-bound confirmation. It clarifies rather than guessing if the
model provides no usable evidence. A grounded multi-period requirement
stays in the draft without recommending an inapplicable static model.

## Model boundary

- [GRA/WGRA](https://github.com/haibinnipissing/E-CARGO-Codes/blob/c769c1cf82be999ebc3648b8a240c233145ef75d/Python_Pulp_GRA.txt#L20-L41)
  require exactly `L[j]` agents for role `j` and at most one role per agent.
  [WGRA weights](https://github.com/haibinnipissing/E-CARGO-Codes/blob/c769c1cf82be999ebc3648b8a240c233145ef75d/Python_Pulp_GRA.txt#L72-L83)
  change the objective, not capacity.
- [GMRA](https://github.com/haibinnipissing/E-CARGO-Codes/blob/c769c1cf82be999ebc3648b8a240c233145ef75d/Python_Pulp_GMRA.txt#L22-L43)
  retains exact role demand and gives each agent its own maximum number of
  roles `LA[i]`. A combined upper bound for a time window is neither
  `L[j]` nor `LA[i]`; these pinned static implementations have no time axis.

## Verification and next gate

The sealed two-source-file R2 candidate was rerun in isolation: **19/19
offline checks passed**, including the real ASGI entry code with a fake
provider for a session, two turns and typed confirmation. The check of
sidebar rendering was a source-level check, not a new browser test.
Coverage includes bilingual fixtures, repeated questions, incomplete or
conflicting text, fabricated sources, unconfirmed changes, stale approval,
and separation from per-item limits. The candidate digest starts
`e8b43e57`; no candidate runtime files are included in this documentation commit.

Before an acceptance claim, separately authorize a bounded real conversation
and verify both source-attributed turns and the correction/clarification
behavior against independent expectations. Report warm and cold reliability
separately. Stage 1 collects modeling inputs; Stage 2 agent/role assessment,
qualification matrix, solving and independent solution verification remain
unimplemented here.
