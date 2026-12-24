# V3N: independent offline score replay on Windows and Linux

This is a recomputation of **preserved scored retrievals**, not a new retrieval,
paper re-extraction, expert adjudication, host conversation or model run.
Use the archive's `v3-frozen-replay/REPLAY.txt` instructions and original
source bytes. Do not replace the pinned historical adapter with a later MCP
release. No network, credentials, database, model or PDF is needed.

The independently extracted original-byte archive on Windows reproduced all
four CSV files byte for byte and the same JSON metrics. Linux independently
reproduced the original raw bytes of all five artifacts. Both exited 0.

| File | Agreed SHA-256 |
|---|---|
| pairs.csv | 827daee4eb96c7a0f17e94271e356fffbfa840567d028af7b81f9cec1d6b265b |
| per-query.csv | adc153c685cda853b152ebcda6b3ecc548cfe49b794d168ac21d2fdfa84a7144 |
| sensitivity.csv | 7241941f976eda34b310e8a0cd7c5c4c30740c790ea76a07a552ff7d9b94d0a0 |
| summary.csv | 4f18f23b89c29a1576cd2c0d5dc4e01b8dcb357e28bb5cfdd19179f70c1c8f60 |
| metrics.json (LF) | 95cbdc913ab7bd790f1b7227d18821dd191d1a3fb09c9b8d8bc0b105df0cf0cc |

The original scorer uses a text write for JSON. Windows raw JSON was 370,886
bytes, SHA-256 `617406708488bf967dbbacb6530facfd4208fbd6fb668261654ba8dd9aa51c47`;
Linux used 359,039 bytes. The parsed JSON objects are identical, and replacing
only the Windows CRLF line endings with LF reproduces the exact Linux digest.
The four CSVs were not normalized. No canonical input, label or original output
was edited to make these checks pass. The substantive result is unchanged:
zero complete evidence packs on the ten fully supported natural questions for
either arm, under both independent reference interpretations.
