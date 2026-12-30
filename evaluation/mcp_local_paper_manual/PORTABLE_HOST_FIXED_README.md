# E-CARGO reviewed fictional MCP host: pypdf 7.2.0 security candidate

This source bundle is deliberately limited to five generated fictional
PDFs, three eligible for explicit host transfer. It contains no real
research papers, PDF files, user settings, credentials, model weights or
third-party binary dependencies. Its bundled audited E-CARGO core wheel
is pure Python source code plus package metadata, fixed to the independently
verified prior commit d2b119bb1884370b2359f0b859f37ff9f139ad2b. No installer
runs automatically. The user can choose their own local-stdio-compatible
AI host and account; E-CARGO does not run a model. This is not a remote
ChatGPT web/iOS endpoint.

This distinct Windows AMD64 Python 3.12 candidate uses the exact pypdf
7.2.0 fix for GHSA-vxwm-8m4v-3m2w. It does not upgrade old installations.
New extraction-profile review, fresh grants and dedicated venv are required.
No genuine paper may be admitted from this kit. Existing archive, launcher,
remote runtime, and protected site remain separate. Wheels carry their
upstream notices; bundled core code remains under its existing metadata.

## Windows setup
1. Verify the archive's SHA-256 against the separate receipt before extraction.
   Extract into a new local directory, not on top of another project.
   Use the separately recorded MANIFEST.json SHA-256 below; do not compute a
   new trust anchor from an unknown file. No code can establish trust in
   itself; download this bundle only from the verified owner.
2. From the extracted folder, use Python 3.12. Keep the virtual environment
   and generated evidence fixture **outside** the code bundle. The following
   commands assume matching, independently approved offline Windows wheels
   for the dependencies. If missing, obtain the exact pinned wheels from an
   approved package index separately; this package does not silently access
   the internet or install anything.

       $ManifestSHA = 'REPLACE_WITH_SEPARATE_RECEIPT_SHA256'
       py -3.12 -B verify_portable_host_kit.py --manifest-sha256 $ManifestSHA
       py -3.12 -m venv (Join-Path $env:TEMP 'ecargo-reviewed-host-pypdf72-venv')
       $Py = Join-Path $env:TEMP 'ecargo-reviewed-host-pypdf72-venv/Scripts/python.exe'
       $Wheels = 'C:/path/to/approved/offline/wheels'
       $WheelManifestSHA = 'REPLACE_WITH_SEPARATE_RECEIPT_WHEELHOUSE_MANIFEST_SHA256'
       & $Py -B portable_wheelhouse.py verify --wheels $Wheels --manifest wheelhouse-manifest.json --manifest-sha256 $WheelManifestSHA --requirements wheelhouse-requirements.txt
       & $Py -m pip --isolated install --no-index --require-hashes --only-binary=:all: --find-links $Wheels --find-links core -r requirements.txt
       $env:ECARGO_LOCAL_EXTRACTION_PROFILE = 'pypdf-7.2.0-nfkc-v1'
       & $Py -m pip check

   Use a newly created dedicated candidate environment; do not overwrite
   an old environment, ZIP, launcher or wheelhouse. Close this shell after
   testing; the extraction profile is process-local. Obtain the exact fixed
   wheels from the candidate receipt/verified wheelhouse; keep old wheels separate. The source bundle does not contain the SDK or
   pypdf dependency wheels. No administrator access, Docker, Qwen or model
   API credential is required. Re-run verification before configuration.
3. Create a separately named unused local fixture path. There are no grants
   at creation. Generate the documents locally, then inspect their metadata:

       $Kit = Join-Path $env:TEMP 'ecargo-fictional-host-pypdf72-evidence'
       & $Py -E -s -B reviewed_host_stdio.py create --kit $Kit
       $Review = & $Py -E -s -B reviewed_host_stdio.py inspect --kit $Kit | ConvertFrom-Json
       $Review | ConvertTo-Json -Depth 5

   Confirm only the three deliberately fictional transfer-eligible entries
   Maple, Willow and Spruce. They can be processed by your chosen AI host.
   The local-only manifest/grants or real materials cannot be supplied to
   this entry; no authorization for genuine academic sources is inferred.

       $Confirm = $Review.manifest_confirmation
       $Ids = @($Review.candidates | Where-Object {$_.eligible -eq $true} | ForEach-Object {$_.id})
       $OpArgs = @('plan','--kit',$Kit,'--manifest-confirmation',$Confirm,'--fictional-host-transfer','--action','set')
       foreach($Id in $Ids){ $OpArgs += @('--id',$Id) }
       $Plan = & $Py -E -s -B reviewed_host_stdio.py @OpArgs | ConvertFrom-Json
       $Plan | ConvertTo-Json -Depth 5

   If you accept that exact plan, apply:

       $OpArgs[0] = 'apply'
       & $Py -E -s -B reviewed_host_stdio.py @OpArgs --confirm-plan $Plan.plan_confirmation

4. Generate the literal local host configuration; this only prints text.
   It does not install, register or amend any host setting. Use the correct
   configuration format for your chosen client. Copy only to a host that
   supports launching a local stdio process. Do not attach API keys or
   database environment variables to the MCP child.

       & $Py -E -s -B print_portable_host_config.py --format codex --kit $Kit --manifest-sha256 $ManifestSHA --manifest-confirmation $Confirm

   For a compatible generic JSON configuration use --format json instead.
   Windows paths including spaces are serialized as literal arguments,
   not shell commands. Expected server key ecargo_fictional_reviewed_pypdf72;
   expected tools search/fetch. The generated config explicitly passes only
   ECARGO_LOCAL_EXTRACTION_PROFILE=pypdf-7.2.0-nfkc-v1 to the child; do not
   remove it or substitute legacy grants. The process denies a mismatched profile. AI generation and charges belong to the
   user's AI host, not E-CARGO. Ask the host to search exact fictional DOI
   10.5555/fictional-host-maple, 10.5555/fictional-host-willow,
   10.5555/fictional-host-spruce, fetch each returned ID and report its
   text/page. An absent fictional DOI should produce no match.

5. Withdraw a grant: explicit plan and apply as above with --action withdraw
   and one current --id, using a newly reviewed plan. Same process rereads
   live grants on each next tool operation. To clear all grants, use
   --action set --clear without --id. Already delivered data cannot be
   recalled from the AI host or its model provider.

Do not place virtualenv, data, config snippets or other files inside the
verified bundle root; the integrity check expects exactly its immutable
files. The service checks the generated fictional evidence each call;
the config exporter checks the code bundle before emitting the snippet.
Neither is a signature or continuous integrity monitor after setup.
This specific lock is Windows AMD64 CPython 3.12. Linux uses its separate
candidate lock. No cross-platform installation claim is made. A remote MCP connection requires independent
protected HTTPS, real authorized identity/consent, and reviewed real
source rights. This bundle does not configure a remote service.
