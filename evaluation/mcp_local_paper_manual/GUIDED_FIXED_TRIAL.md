# Guided fixed Windows MCP trial

A separate guided entrypoint for the already-installed, exact M26 fixed
Windows portable candidate (source b8c847c, manifest SHA-256
ec8ba507ebcb9b1f09d50055d31660b43f0883c3a4575f341d72448f5bb86c36).

## First-time use

1. Double-click the separately generated local Start-Fictional-MCP.cmd.
   Choose 1 to set up/resume, 2 to withdraw, or Q to quit.
2. The guide independently verifies all pinned bundle files and the
   dedicated Windows Python 3.12 / MCP 2.4.1 / pypdf 7.2.0 environment.
   It creates a new local fictional folder only if none exists, then
   shows which of five synthetic examples can be authorized.
3. Type APPROVE FICTIONAL only if you want to grant exactly the three
   fictional examples Maple, Spruce and Willow to a compatible local
   host. Enter or EOF cancels; existing grants remain unchanged. A
   new kit has zero grants and no config until this explicit approval.
4. The guide prints and saves a copyable Codex TOML snippet. No client
   settings are edited; you decide whether to register it. The separate
   host key is ecargo_fictional_reviewed_pypdf72 with the bound
   extraction profile. Optionally type RUN SMOKE for a local official
   SDK search/fetch/no-hit check, or Enter to skip. This is not an AI
   generation test and does not call any model.
5. Rerun the same launcher to inspect/resume. If an identical config
   already exists it is not overwritten. A different config or unknown
   directory is refused. Choose 2 and type WITHDRAW ALL to clear the
   current fictional grants, or Enter to cancel. Previously delivered
   data cannot be recalled from a host; the already exported snippet
   is retained, but live empty grants prevent future retrieval.

The launcher is an additional convenience file only. It does not replace
the original portable archive, venv, user settings, or historical
launchers. It is generated locally from Start-Fictional-MCP.cmd.in
with the exact installed candidate Python and extracted bundle paths.
Do not use this template unfilled. Its Python source contains no local
account data, secret or real paper. Guide child environment deliberately
passes only required OS runtime variables and the fixed extraction
profile; it does not pass arbitrary model credentials.

For a custom local setup using the same pinned candidate, run the guide
with the dedicated venv Python, absolute separate bundle, fixture and
optional output paths:

    python.exe -E -s -B guided_fixed_trial.py --bundle "C:/verified bundle" --kit "C:/new fixture" --config-output "C:/fixture config.toml" --action menu

The fixture parent and config parent must exist. Choose distinct local
paths with no aliases, remote shares or symlinks. Do not point it at a
real document or repository; it accepts only the fixed fictional kit.
No API key, Docker, Qwen, model or remote ChatGPT endpoint is involved.
A compatible AI host may separately require its own account and cost.
A real-source review and authorized remote endpoint are separate tasks.
