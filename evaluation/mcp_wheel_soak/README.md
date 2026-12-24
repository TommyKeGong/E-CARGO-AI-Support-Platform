# SOAK1 installed wheel local longevity trial
Read PROTOCOL.md first. This is a low-frequency repeated local operational
test, not independent user traffic, model quality, production load or SLA.
The exact installed wheel and native private PostgreSQL fixture are used, no
checkout module, no OIDC provider, real user, live data or external endpoint.
The runner is foreground; the installed candidate subprocess and PG are held
in nested context managers with finite shutdown. Receipt published atomically
after each sample, with process PID/RSS from its local namespace; not host
aggregate RSS. Repeated official SDK contexts initially remain open until
token rotation, but TCP may reconnect after idle by transport design. At
sample 5 an owner deletes only a synthetic personal grant and both already
initialized and newly initialized clients are checked, including the other
authorized subject. Subsequent observed revocation is expected. The local
fixture signer rotates test JWTs and registry rows every five samples,
no accepted bypass. Server itself is never restarted. A consecutive failure
limit and absolute stop deadline prevent an unbounded run.

Technical smoke (separate from formal receipt): first URL shortcut failed
with ImportError in the minimal installed SDK environment and cleanup
succeeded; retained fast-transport-rejected.json. Corrected use of the
existing W1 explicit official streamable_http_client transport completed six
actual samples at 1s spacing, including withdrawal and normal local JWT
rotation, server/cluster stopped. This short test is not a longevity result.

Formal commands (valid only during the preregistered trial window, new
destination and scratch, no production path):

    env -u PYTHONPATH ../vstamp1-artifacts/server-installed/bin/python -I -B evaluation/mcp_wheel_soak/run.py --pg-bin ../pg/bin --scratch "$(realpath evaluation/mcp_wheel_soak/.work)" --out "$(realpath -m evaluation/mcp_wheel_soak/observed-live.json)"

The live receipt remains private owner-mode and contains only aggregate
timings, status, counters and test-process metadata (no bearer token, raw
response, source path, database URL or material). Do not treat a running
receipt as finished, and do not claim extrapolated duration. Report only
actual tested samples and elapsed time after cleanup. The hard cutoff uses
UTC wall clock and monotonic interval scheduling.
