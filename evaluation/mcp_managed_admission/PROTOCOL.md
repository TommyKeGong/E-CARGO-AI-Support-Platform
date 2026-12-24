# MRAdmission1 preregistered diagnostic: slow authority concurrent load

Scope: the newly verified local managed HTTPS **source** CLI at 7f511af/e407699.
Independent new synthetic native PG fixture and separate real HTTPS local
mock RFC7662 authority. No SOAK3, actual commercial host, existing data,
key, model, production or public endpoint. Do not modify old JWT/stdio or
installed 73cf201/e407699 artifacts. This is a controlled request/authorization
admission experiment, not a real service capacity or QA claim.

The actual protected tool execution semaphore is after token verification.
Whether parallel host/discovery requests drive concurrent introspection
beyond a bounded amount is the question. Baseline = unchanged managed source.
Freeze before seeing results. Each actual request is a stateless protected
SDK server JSON-RPC HTTP POST, scripted clients to control count precisely;
not independent humans or a real AI host. The mock authority delays **every
introspection POST by 0.40 seconds**, independent of token result. No tuning
that duration or counts after the baseline.

## Fixed conditions and order

1. Start a fresh dedicated local native fixture and actual managed CLI,
   correct CA, same public resource/issuer semantics and reader map. One
   serial valid warmup discovery and one invalid auth control.
2. Batch A: 12 simultaneous approved-token tools/list HTTP requests. Await
   completion of all. Measure the actual peak simultaneous HTTP POSTs
   received by the synthetic authority, number of POSTs and statuses,
   not inferred threads. Anonymous metadata and health during load should
   remain accessible. No generated content.
3. Batch B: 16 simultaneous tools/list requests, alternating eight approved
   and eight unknown (opaque fictional) tokens. Same delay and controls.
   These are fixed requests, not separate users. Count ordinary expected
   200/401 and any overload/error statuses.
4. For any candidate 503, retry each affected request **once, serially**
   after the batch; expected 200 for authorized and 401 for unknown. No
   retries after ordinary 401. Inspect only status/descriptor hashes, not
   credentials or raw authority bodies. Both batches are separate; reset
   the in-flight peak between bursts.
5. Actual serial protected search and exact fetch of a fictional passage.
   Atomically remove that subject from reader map while its authority token
   remains active, verify immediate 401 and another approved reader remains
   able to list. No cached positive authorization may bypass this.

## Predeclared decision

Only if baseline real peak authority concurrent POSTs exceeds **8** in
either burst, proceed with a managed-only candidate. Fixed per-process 8
in-flight managed HTTP slots, before SDK verification, including protected
RPC/receipt and any Authorization-bearing HTTP request; no unbounded queue,
no host-specific parsing or cache. Anonymous metadata/health are not slots
unless carrying an Authorization header. Saturation returns generic
HTTP503 with Retry-After: 1, no evidence, no authentication challenge,
Cache-Control no-store. Always release after completion/cancellation; do
not confuse transient overload with invalid-token 401.

Run the same unchanged fixture/runner/delay/order and request counts in a
new independent native cluster after the candidate. The gate is conjunctive:
baseline had peak >8; candidate peak <=8 in both bursts; at least one
verified temporary 503; every accepted request has its ordinary expected
status, allowed descriptor hashes exact, no unauthorized 200 or data in
503; each serial temporary retry has its ordinary expected result; health
and metadata accessibility preserved; actual search/fetch, fresh map
withdrawal and separate-reader access all preserved. Show actual counts and
descriptive round times, including extra retries. No fixed-percent latency
claim. If no gap or the gate fails, retain the baseline and do not retune or
repeat the experiment for a favorable outcome. Candidate applies only to
new managed source; no retroactive installed wheel, earlier HTTP or stdio
claims.
