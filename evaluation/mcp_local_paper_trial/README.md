# Local E-CARGO paper trial (J3)

This is a two-excerpt, offline preparation workflow, not a general ingestion utility or complete evidence base. It reads only the exact two pre-reviewed CC BY 4.0 publisher PDFs and the checked-in E2 metadata (no text bodies). The required SHA-256 edition hashes and article attribution are in [the E2 frozen set](../mcp_licensed_retrieval/frozen/README.md). In particular, the 35-page AGRA version is required: the similar 34-page edition is not authorized by this script and is rejected. The earlier source-rights review does not replace checking that you may share the excerpt with your chosen AI host. No arbitrary book, paper, figure, table or unreviewed passage can be added using this command.

Use Python 3.12, MCP SDK 2.4.1, and pypdf 6.21.4. The latter is an additional dependency for the **preparation/reconstruction host only**; it is not necessary for the normal stdio package. Install from your trusted official package source, or a preverified wheel offline. Run commands from the full repository checkout (not the minimal J2 kit). Obtain the exact PDFs separately, check their source and licence, and keep them private; neither PDFs nor generated packs go into Git. Only the two first-page, reviewed prose excerpts are extracted, using the pinned E2 normalization algorithm, exact metadata checksum, edition digests, excerpt hashes and existing J1 evidence IDs. No corpus text is printed by dry-run.

Linux/macOS:
```sh
export PYTHONPATH="$PWD/backend"
mkdir -m 700 "$HOME/ecargo-private-trial"
python evaluation/mcp_local_paper_trial/prepare.py --agra-pdf /absolute/path/agra.pdf --training-pdf /absolute/path/training.pdf --principal my-local-ai --dry-run
# After you explicitly review and approve sharing these two excerpts with your chosen host:
python evaluation/mcp_local_paper_trial/prepare.py --agra-pdf /absolute/path/agra.pdf --training-pdf /absolute/path/training.pdf --principal my-local-ai --reviewed-external-transfer --output "$HOME/ecargo-private-trial/approved.json"
python -m app.evidence.stdio_pack --pack "$HOME/ecargo-private-trial/approved.json" --principal my-local-ai
```

Windows PowerShell:
```powershell
$env:PYTHONPATH = "$PWD/backend"
New-Item -ItemType Directory -Path "$HOME\ecargo-private-trial"
# Ensure this directory is user-only using Windows filesystem ACLs before proceeding.
python evaluation/mcp_local_paper_trial/prepare.py --agra-pdf "C:\YourFolder\agra.pdf" --training-pdf "C:\YourFolder\training.pdf" --principal my-local-ai --dry-run
# After explicitly reviewing and approving transfer to your chosen host:
python evaluation/mcp_local_paper_trial/prepare.py --agra-pdf "C:\YourFolder\agra.pdf" --training-pdf "C:\YourFolder\training.pdf" --principal my-local-ai --reviewed-external-transfer --output "$HOME\ecargo-private-trial\approved.json"
python -m app.evidence.stdio_pack --pack "$HOME\ecargo-private-trial\approved.json" --principal my-local-ai
```

These commands never overwrite an existing pack. The destination directory must already exist and be private (POSIX 0700; Windows user-managed ACL). A local host uses the stdio command and an explicitly configured absolute Python, pack path, PYTHONPATH and matching principal; don't forward database credentials or a general .env. See [J1 host configuration](../../docs/mcp-local-stdio.md). Direct command launch is an MCP protocol process, not an interactive chat prompt. Test exact DOI search and fetch; this demonstrates publisher citations from a real article but only the two selected excerpts, not comprehensive article Q&A. On Linux the actual tested smoke does not require account login, network, a database or generation:
```sh
python evaluation/mcp_local_paper_trial/run.py --agra-pdf /absolute/path/agra.pdf --training-pdf /absolute/path/training.pdf --receipt /absolute/path/receipt.json
```
The smoke creates a temporary pack, searches both exact DOI, fetches both and verifies text hashes, checks unknown-source no-hit, dry-run without saving/printing text, absent review flag, wrong PDF edition, and refuses overwriting the output. Cleanup deletes the temporary pack; `observed.json` is metadata-only. Actual run was Linux. Windows commands are portable but this particular real-paper smoke was not executed on Windows. The trial does not contact ChatGPT, Claude, Qwen, or other AI providers. If you later connect a real AI client you may transfer the excerpts to that provider; review before using the release flag. Delete the pack to withdraw future access, but previously delivered content cannot be recalled.

A separate Linux run repeated the local PDF preparation and all five real SDK tool calls; its [metadata-only receipt](independent-replay.json) matched the first one exactly.
