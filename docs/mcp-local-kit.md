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
dependencies. Windows-specific pywin32 311 is pinned for the Windows dependency closure; a separate Windows install is reported below. The
constraints do not pin wheel hashes; they are a dependency-version constraint,
not a supply-chain signature. Pinned versions may not have binaries on every OS
or architecture, and the installation intentionally refuses source builds.
A clean install needs official PyPI explicitly authorized or a local wheel
directory matched to the platform. No CI publishes or triggers remotely; use the
portable manual script.

[Linux acceptance](../evaluation/mcp_local_kit/observed-linux.json): two identical 52,936-byte source archives from commit `2a643d90a21445b0e581ef269de04569a0b0cd66` (SHA-256 `d35151335082d1a5e0de6b1568a8536bf44f22e5ca3c7a607289d9abe59171dc`), two independent CPython 3.12.16 temporary virtual environments, each 11 actual SDK calls and two raw JSON-RPC messages. These exercised only deliberately invented data. The broader J1 test separately used two licensed real excerpts. The parent branch later may include additional changes; verify the exact kit commit in its manifest. Instructions for an operating system do not establish that
operating system has been tested. See the kit README and licensing notice for
permission and source-only redistribution constraints.

[Windows acceptance](../evaluation/mcp_local_kit/observed-windows.json) used the exact same source archive and manifest as Linux, a fresh Windows CPython 3.12.14 virtual environment and explicit official PyPI binary installation. It passed 11 SDK calls and two raw JSON-RPC messages, including live withdrawal and scope checks on the invented sample. This verifies native Windows stdio, not commercial client registration, a remote site, Windows filesystem ACL policy or macOS.


**Current v2 source package:** [Linux receipt](../evaluation/mcp_local_kit/observed-linux-v2.json).
From commit `a1ab8419c7e01830669e91cd74e4294fce7a26e3`, two builds matched:
63,116 bytes, SHA-256 `6a4afddf8fca13d9856475a642787532b998ca412e913d521433b9ec2cedde58`.
The 14-file payload now includes the bounded identifier resolver. Two clean Linux
offline installations each completed 13 actual SDK calls plus two raw JSON-RPC
messages. [Windows v2 confirmation](../evaluation/mcp_local_kit/observed-windows-v2.json) separately ran 13 SDK calls plus two raw messages on native Windows Python 3.12.14, using the exact same archive and manifest. A standard
[local Python wheel](mcp-local-wheel.md) is a separate install option.
