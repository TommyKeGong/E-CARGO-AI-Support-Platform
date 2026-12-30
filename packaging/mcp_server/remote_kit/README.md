# Protected remote MCP pilot operator kit (Linux, fictional trial only)

This pure-Python runtime is a source-derived protected **two-excerpt**
pilot, with no built-in issuer, model, real corpus, secrets, deployed URL,
admin writes, automatic startup, service registration or tunnel. It
preserves the previous local console commands, but use only the explicit
remote pilot command for this trial. It is not a public ChatGPT connector,
a complete scholarly corpus, or a production release.

## 1. Verify and install in a new isolated environment

Check the supplied archive SHA-256 against the independent release receipt
before extraction. Extract to a new private directory; verify every member
against the independent manifest SHA-256:

```sh
python3.12 -B verify_kit.py --manifest-sha <exact-receipt-manifest-SHA256>
```

The lock is for **Linux x86_64 CPython 3.12**, installer-free/manual and
runtime-only. No third-party binaries or model weights are bundled. The
inventory records exact upstream filenames, release JSON metadata URLs,
sizes and hashes verified during the independent audit. Acquire the
compatible third-party wheels from the official index only if authorized,
or use an already reviewed offline wheelhouse:

```sh
grep -v '^ecargo-evidence-server==' requirements.txt > /tmp/ecargo-remote-pypi-only.txt
python3.12 -m pip --isolated download --index-url https://pypi.org/simple \
  --only-binary=:all: --no-deps --require-hashes \
  -r /tmp/ecargo-remote-pypi-only.txt --dest /tmp/ecargo-remote-wheels
python3.12 -m venv /tmp/ecargo-remote-new-venv
/tmp/ecargo-remote-new-venv/bin/python -m pip --isolated install \
  --no-index --no-cache-dir --only-binary=:all: --require-hashes \
  --find-links /tmp/ecargo-remote-wheels --find-links . -r requirements.txt
/tmp/ecargo-remote-new-venv/bin/python -m pip check
/tmp/ecargo-remote-new-venv/bin/ecargo-evidence-remote-pilot --help
```

Do not install over the running website or a previous protected MCP
environment. Use only the base package, not the optional legacy dense extra.

## 2. Required operator decisions and private configuration

The included JSON and environment examples use reserved fictional DNS,
blank secrets, two fictional syntactic IDs, and an initially empty reader
map. They are not a live or automatically granted configuration.

Before startup, verify the intended eligible external host/client, its
registered OAuth callback and exact recipient, actual issuer metadata
and token introspection semantics, the separately approved hostname and
TLS gateway, and exact two approved fictional evidence IDs. Provision a
new isolated candidate database with dedicated SELECT-only nonowner
reader, separately reviewed recipient binding and explicit per-item
external transfer grants. Do not reuse the legacy website DB, owner
credential, personal RAG, or any public corpus indiscriminately.

Use a new owner-private POSIX directory (0700); copy the example config
to a private file (0600), adjust each value through review, generate or
obtain operator-approved certs, and populate the one current mapped
reader only after authorization. The private key must be mode 0600;
each referenced private file must be inside this directory and distinct.
Do not include these files in a repository or distribute them.
The remote CLI rejects legacy profiles and any unapproved count, but a
syntactically valid config or placeholder is not approval.

Provide the dedicated reader DSN and dedicated introspection resource
secret through the private operator secret mechanism. The template shows
variable names only; never write actual credentials in a shared file,
shell history, source, URL, or report. Do not source the example as a
deployment command.

## 3. Config review, foreground start and health

Run explicit opt-in config-only review. It checks configuration and
private certificate/map files but does **not** make issuer/DB requests,
start a listener, or approve evidence.

```sh
/tmp/ecargo-remote-new-venv/bin/ecargo-evidence-remote-pilot \
  --enable-remote-pilot --config /private/new-remote/config.json \
  --validate-config-only
```

Only after the independent controls are verified, start the exact same
foreground command without the final validation flag. It binds
127.0.0.1 on the chosen unprivileged port with TLS minimum 1.2 and no
proxy-header trust. Never configure an anonymous public bypass, public
listener, or modify the existing research site. The gateway must preserve
the canonical Host/path and validate the private origin TLS certificate.

The remote pilot deliberately hides /healthz. From the same private
operator host, using the reviewed private origin CA and exact configured
port/Host, check the protected-resource metadata and an anonymous
challenge. The placeholders below must be substituted only using the
verified private configuration; no `-k`, redirect or credentials in URL.

```sh
curl --cacert /private/reviewed-origin-ca.pem \
  -H 'Host: mcp.example.invalid' \
  https://127.0.0.1:28769/.well-known/oauth-protected-resource/mcp
curl -i --cacert /private/reviewed-origin-ca.pem \
  -H 'Host: mcp.example.invalid' \
  -H 'Accept: application/json, text/event-stream' \
  -H 'Content-Type: application/json' \
  --data '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' \
  https://127.0.0.1:28769/mcp
```

The first must report the exact canonical protected resource and expected
issuer (200); the second must be a nonredirecting 401 challenge with the
canonical resource metadata URL. Metadata alone is not application/DB or
host-login readiness. A verified eligible host must complete its own
authorized flow and actually call search/fetch on the two fictional
items. Check an unapproved item and its protected receipt are denied.

## 4. Withdrawal and stop

For immediate all-reader quarantine, atomically replace the private
reader-map file with a reviewed empty map (the included empty example).
Future bearer requests must fail; check a previously authorized token
and receipt before making any claims. Individually revoke a reader,
recipient binding, per-item transfer or personal grant through the
separate operator authorization/release process, then verify affected
search, fetch or receipt denial and unaffected authorization. No MCP
write tools exist. The runtime keeps an exact two-ID configuration
bound; changing its IDs requires a separate explicit review and restart,
not silently widening the list. The SQL grants remain fresh on each
request; delivered information cannot be recalled.

Ctrl-C in the private foreground terminal, or SIGTERM to the exact
known independent candidate PID (never a generic kill-all), is the normal
stop procedure; confirm its listener has stopped. Keep the previously
verified environments and evidence receipts, do not alter the live site
and do not delete unique research. Real gateway and issuer management
are independent operator tasks; no actual remote host, account, public
gateway, commercial authorization or scholarly-corpus transfer is
qualified by these local tests.
