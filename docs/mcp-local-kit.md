# J2: Versioned source-only local MCP portable kit

The source-only builder uses a strict reviewed-path allowlist, exact committed Git
blobs, and a full 40-hex SHA (no branches, directory archive, working tree reads for
payload, or untracked content). It requires the executing builder to match its
own blob at that commit. The package includes only the J1 stdio launcher,
supporting small lexical Evidence service and MCP adapter, synthetic sample,
installation instructions and integrity/clean smoke scripts. No PDF, SQL,
backend ML project, original paper, private source, dataset, evidence pack beyond
the synthetic fixture, credentials, dependency binaries, or Git configuration,
history or identity is included. The archive manifest identifies the source
commit and every included file's SHA-256 and byte count. Fixed entry ordering,
timestamp, stored (uncompressed) bytes and Unix regular-file mode guarantee
identical ZIP bytes for the same snapshot and builder implementation.

Build twice from the same reviewed commit into two new empty directories:
```sh
python3.12 -B scripts/build_mcp_local_kit.py --commit <full-sha> --output-dir <dir-a>
python3.12 -B scripts/build_mcp_local_kit.py --commit <full-sha> --output-dir <dir-b>
```
Compare emitted archive SHA-256 values. The package contains a separate
verify.py (strict extracted-file manifest check) and ci_smoke.py (platform-
portable manual clean installation in a temporary directory; no system site
packages or admin). The smoke uses Python 3.12 only and official MCP SDK 2.4.1
with a transitive version constraint list sourced from installed Linux SDK
dependencies. Windows-specific pywin32 311 must be verified on Windows. The
constraints do not pin wheel hashes; they are a dependency-version constraint,
not a supply-chain signature. Pinned versions may not have binaries on every OS
or architecture, and the installation intentionally refuses source builds.
A clean install needs official PyPI explicitly authorized or a local wheel
directory matched to the platform. No CI publishes or triggers remotely; use the
portable manual script.

Actual test status is supplied separately by the owner/runner after the committed
snapshot is built. Instructions for an operating system do not establish that
operating system has been tested. See the kit README and licensing notice for
permission and source-only redistribution constraints.
