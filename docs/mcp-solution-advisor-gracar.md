# Staged GRACAR Solution Advisor extension (assignment-v2)

Promoted to the existing owner-only fictional test service on December 31 after an idle cutover. No other identity, evidence scope, quota, expiry or host changed; real ChatGPT verification remains pending.

## Why this model

Professor Zhu's [GRACAR reference implementation](https://github.com/haibinnipissing/E-CARGO-Codes/blob/main/Python_Pulp_GRACAR.txt)
implements Group Role Assignment with Conflicting Agents on Roles, with the same
total qualification objective and exact role staffing as the basic GRA variant.
The added hard condition forbids two specified agents from occupying the same
role; it does **not** forbid both from being assigned to different roles.
The source identifies it as Problem 4 in [GRA+](https://doi.org/10.1109/TSMC.2022.3199096)
and references Avoiding Conflicts by Group Role Assignment (2016).
This was verified against the published reference, not inferred from the acronym.

The GRACCA reference instead represents cooperative/conflict factors with
additional pair variables; this implementation does not equate a soft
relationship factor with a hard exclusion. Role-specific conflict scope,
whole-group exclusion, cooperative requirements, multi-role conflict models,
weights with conflicts, eligibility constraints and variable coverage remain
reference-only. Never weaken conditions to fit a known model.

## Input and solver

Use the same Advisor tools with schema_version assignment-v2. The
same_role_conflicts field is a complete explicit list of pairs with ascending
zero-based indices, e.g. agent_a 0 and agent_b 1, no duplicates or self pairs.
Each pair applies to *all roles*, not one selected role. Null means unknown
and blocks readiness; empty means the user explicitly confirmed no such
conflicts and may use the prior GRA/WGRA/GMRA subset. A nonempty list with
unweighted objective and single-role cap selects GRACAR. Additional unsupported
constraints must still be flagged; no new assumptions are inferred.
Confirmation digest includes the exact list and schema version, and the
unchanged v1 digest is preserved. The owner pilot remains fictional-only,
anonymous ordered indices and confirmed Q entries, no persisted business data.

The independent solver collects each exact-sized conflict-free candidate group
for a role, then computes maximum total score using an acyclic dynamic program
whose state is the next role plus the set of agents already assigned. Because
every feasible exact-demand assignment has one group in each role and no agent
is repeated, it corresponds to a path considered by the DP; maximizing over
all such paths obtains the exact optimum. A missing path proves infeasibility
within this typed subset. The output is independently checked for exact
role demand, agent capacities, binary pairs, and every stated conflict pair.
This is a bounded reference solver (12 agents,6 roles), not a general
NP-hard solver or scalability result. Base v1 still handles its 50/20 bound.
No code was copied from the external reference.

## Measured acceptance

Independent enumeration of every per-agent idle/role choice agreed on 157
random synthetic cases: 87 optimal, 70 infeasible; three generated cases were
not eligible for this random bank because no conflict pair could be nominated.
The maximum 12-agent/6-role synthetic two-agent-per-role case took 8.73ms;
the measured time is diagnostic, not a latency warranty. Hard same-role
exclusion changes the synthetic fixture objective as expected; cross-role
placement is legal, complete conflict graph with role demand two is infeasible,
and missing/duplicate/self/reversed/invalid-index/unsupported scope or stale
confirmation are checked. Old v1 300 oracle comparisons still passed and its
exact digest is preserved. Actual protected TLS official MCP SDK regression
passed 17 calls (including owner v2 assess/solve, conflict change confirmation
refusal, unauthorized recipient direct invocation); anonymous/revoked denial
and ordinary retrieval unchanged in synthetic fixture. No external AI model,
real user, real business data or source-body transfer.

Deployment performed after the prior owner-only pilot was objectively idle. Local TLS origin and public HTTPS verified: anonymous GET/POST 401, OAuth discovery 200, HTML guide 302, QR 401. A startup verification race was traced to an initially blank executable path in the dedicated tunnel process record (same PID, exact start time, later exact executable, dedicated command). Only the missing record field was repaired with backup; no unknown process was stopped. The startup helper now waits briefly for a fresh process handle with matching start ticks and nonempty path before recording. PowerShell AST parse and isolated actual process identity helper test passed. Live source is the verified GRACAR branch; rollback is the prior v1 source and identical existing config. No real owner tool calls by development; host refresh and real testing still pending.
