# Connect your AI: isolated Research Copilot onboarding candidate

The main product direction is users' own AI accessing permission-scoped
E-CARGO evidence, without running our own LLM. The existing site continues
to be Research Copilot. A **separate static frontend setup guide** offers
the quickest local fictional trial and explains what must happen before
a hosted AI can connect. It does not connect, collect input, process an
account, start a model, download a corpus, or offer an unverified endpoint.

The page is opt-in only in the new `mcp-preview` Vite mode and exact
`VITE_MCP_ONBOARDING_PREVIEW=true`. Neither the existing production nor
Cloudflare build enables it, even if the flag is accidentally supplied.
The existing Advisor Cloudflare mode and feature flag are untouched.
The page uses the same E-CARGO mark, light/dark theme preference, neutral
Research Copilot visual language and responsive layout. The entry opens
the guide in a new tab, so unsent text and chat state in the Copilot tab
are left alone by design. Actual interactive verification is separate
from source/build tests.

## Explicit local preview only

In the frontend checkout with its existing exact `package-lock.json` installed:

    # PowerShell; do not change deployment scripts
    $env:VITE_MCP_ONBOARDING_PREVIEW="true"
    npm run dev -- --mode mcp-preview --host 127.0.0.1

Open the Vite local URL, then the preview-only sidebar entry
**Connect your AI**, or directly open `/connect-your-ai`. The normal app
may check its backend; the onboarding route is a static page that makes
no API request. Do not configure a cloud/public exposure. The guide leads
to public project documentation, not an unattended installation or raw
artifact download. When finished, stop the local Vite process and unset
the preview variable; do not publish using this mode.

The first card accurately distinguishes the genuine Windows Codex CLI
fictional host call and separate official SDK portable-kit verification.
It asks the user to obtain the existing reviewed kit from the owner and
review its sample-source grant, not to paste a model API key into our
service. Host account usage/policies still apply. The second card says
the remote host is **not available** and lists the three required gates:
actual eligible host, protected HTTPS/sign-in, and authorized source/client
rights. We do not display an unverified URL or a connect control.

## Build / acceptance observed on Linux

Using the unchanged lockfile: 418 resolved public registry entries
with integrity hashes, `npm ci --ignore-scripts --no-audit --no-fund`
installed 313 packages. Some pre-existing packages printed deprecation
warnings; no security audit was run. No package or deployment settings
were changed. ESLint and TypeScript/Vite passed. The complete existing
plus new frontend unit test run passed 53/53 (four new tests).

Built and independently inspected:
- explicit MCP preview mode with flag: the onboarding chunk and navigation exist;
- MCP preview mode without flag: neither exists;
- default production and Cloudflare with MCP flag set: neither exists;
- Cloudflare with both Advisor and MCP flags set: prior Advisor demo/workspace
  chunks still present, MCP chunks and onboarding text absent.

Example commands from frontend (Bash syntax; no deploy command):

    npm run lint
    node --test tests/*.test.mjs
    VITE_MCP_ONBOARDING_PREVIEW=true npm run build -- --mode mcp-preview
    VITE_MCP_ONBOARDING_PREVIEW=true npm run build
    VITE_MCP_ONBOARDING_PREVIEW=true VITE_SYNTHETIC_ADVISOR_DEMO=true npm run build -- --mode cloudflare

Only the explicitly built preview is intended to show the new page.
An optional browser test script exercises the actual built UI in a
loopback-only process with a fictional health response, blocks non-local
requests, and captures desktop/mobile screenshots (requires a working
installed Chromium and Python Playwright). The initial cloud browser
attempt could not launch: the system chromium wrapper's actual binary
was missing, and the approved isolated Playwright-pinned official headless
browser download returned HTTP 403. Download retries were stopped.
Do not bypass that restriction. Browser acceptance is not a prerequisite
to viewing source; if it cannot run, do not claim screenshot/interactive
validation or publish. See the separate observed receipt for whether a
native browser verification subsequently succeeded.

No model, paper, credential, Cloudflare worker flag, API, database,
user website, remote URL, or installed launcher was changed. The next
release gate is still real host/issuer/HTTPS and explicit real source rights.
