# Solution Advisor through the E-CARGO MCP server (candidate v1)

This is an additive, separately authorized experiment on the invited MCP
transport, not a change to the live Research Copilot or a claim of complete
E-CARGO modeling. The user's own AI host controls the natural conversation. Initial pilot is restricted to fictional test data: the user must explicitly confirm data_basis=fictional_test; the server cannot independently establish whether numbers are fictional.
Two tools, advisor_assess_assignment and advisor_solve_assignment, perform
deterministic validation and calculation. No Qwen, Docker, API key, solver
package, or external network call is required by these tools.

## Workflow

1. The host helps the user define a civilian business assignment in plain
   language. It tracks the ordered agents and roles in the current chat;
   only anonymous zero-based positions and numerical constraints travel to
   the Advisor, not real names or chat text. Roles describe required tasks,
   not every physical resource; the server does not infer a formal Environment.
2. Call advisor_assess_assignment with schema_version assignment-v1. Unknown
   values remain null; the result reports candidate model and material missing
   data, invalid inputs, unsupported constraints, or count infeasibility.
3. Once ready, show the entire ordered inputs and proposed model to the user.
   Get explicit approval to solve, then use the returned input_digest and
   user_confirmed=true with the same draft. A changed draft needs fresh approval.
   This is host attestation, not a second authenticated signature.
4. Display assignment indices mapped to the user's own labels, counts,
   objective and any assumptions. Do not claim real operational action.
   If the model is unsupported, use evidence retrieval for literature
   guidance instead of silently dropping constraints.

Supported formulations are exact demands L[j], maximum per-agent distinct
roles LA[i], binary pair assignments, normalized qualification Q[i,j].
GRA: capacities at most one. GMRA: at least one capacity above one. WGRA:
capacities at most one and explicit positive integer relative role weights.
The weighted objective uses the unnormalized sum Q*W; dividing by a common
positive maximum does not alter its maximizer. Units: Q supplied as exact
integers 0..10000 representing normalized 0..1; result sums in those units;
WGRA sum units are Q units times the user-supplied integer weight. Unknown
scores are not zero, and zero does not prohibit assignment. No ties are
claimed unique. The solver uses a new independent integer min-cost-flow
implementation with binary pair capacities and a fixed flow requirement,
not copied third-party solver code. Output is independently rechecked for
valid indices, distinct pairs, all exact role demands and agent caps.

Source-based scope: [Professor Zhu's GRA/WGRA reference](https://github.com/haibinnipissing/E-CARGO-Codes/blob/main/Python_Pulp_GRA.txt),
[GMRA reference](https://github.com/haibinnipissing/E-CARGO-Codes/blob/main/Python_Pulp_GMRA.txt),
and [GRA+ paper DOI](https://doi.org/10.1109/TSMC.2022.3199096).
The prior internal Solution Advisor's domain contract also informed the
input/confirmation separation. This is a reviewed engineering subset, not
a certification of a complete academic ontology. None of the more complex
variants, time/sequence/eligibility constraints, minimum/maximum demand
ranges, cooperation/conflict, weighted GMRA, preferences beyond the stated
objective, or resource sharing is solved by v1. The host must clarify whether
any additional constraints exist rather than assuming they do not.

## Scope and deployment

Default is unchanged: no Advisor tools. A separate explicit configuration
pair advisor_principals (1Ã¢â‚¬â€œ3 exact existing invitation IDs) and advisor_review
(operator review identifier) opt in. The service requires authenticated
evidence:read transport **plus** this independent app-level capability
permission and active invitation on every Advisor call (again after solve).
No additional OAuth scopes are inferred. Other invitees are excluded from authenticated tool discovery and denied
at direct invocation, even if they guess a tool name. The operator must ensure exact identities and authorization;
do not place the allowlist in GitHub or share actual business data.

Stateless, input bounded to 50 agents, 20 roles, 100 assignments; no private
text or names, persistence, automatic action, arbitrary code, external model,
or network access. Existing admission controls are unchanged. Existing
evidence quota counters are not debited by Advisor operations. No change to
actual users, site, Cloudflare plan, release, invitation, or live origin.
Rollback is removal of the two opt-in config fields and restart of the
previous verified source; no data migration required.
Native ChatGPT/Codex host behavior and app refresh remain to be evaluated
with fictional inputs after separate approval. Use only authorized data.

## Measured local acceptance

An independent exhaustive binary enumeration matched solver objective or
infeasibility on 300 deterministic 3x3 cases: GRA 59 feasible/41 infeasible,
WGRA 55/45, GMRA 81/19. The maximum supported 50x20, 100-assignment
synthetic case used ~20 ms on test Windows. Feasibility is checked after
solve. Thirteen actual local HTTPS/TLS official MCP SDK calls included
assessment, optimal result, unknown/unsupported/impossible data, altered
digest and false confirmation refusals, separate authorization, and unchanged
evidence search/fetch. Both anonymous and revoked HTTP calls returned 401.
No real invitees, live business inputs, or external transfers tested. Separate authenticated tool discovery proved the synthetic research-only identity received no Advisor tools; both direct Advisor calls were denied. Non-fictional declaration refused.

Run scripts/test_solution_advisor_mcp.py in the reviewed compatible MCP venv
with PYTHONPATH=backend. The solver benchmark is not an AI extraction-quality
test, nor a guarantee of usefulness in all real-world assignments.

Actual approved full 6,784-window release regression (local synthetic identity, no actual user quota) passed all 7 operations, including exact book and article section fetches; 0 quota anomalies, 0 external transfers, 141 MiB peak process, 726 ms exercise wall time. Advisor remained disabled for this regression.

Combined full current approved 6,784-window release and Advisor via same isolated TLS instance: 9/9 actual SDK operations, including exact literature fetches and assessment/optimal solving, 0 quota anomalies, 141.3 MiB peak, 706 ms exercise time. No real users or external transfers.
