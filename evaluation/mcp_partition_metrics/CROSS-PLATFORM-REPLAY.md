# V2 delivered-archive replay, no new retrieval or model calls

The same authorized no-corpus ZIP (SHA-256 `10bbefaf8183d2892756243aa5b57575bc9888c4eb05870b4fbc509ce1c314b9`) was opened into a fresh private directory on Linux and independently on Windows. Each ran the standard-library scoring entrypoint from the [formal report](FORMAL-REPORT.md) on the archive's exact verified inputs, four historical wire captures and timing file. No PDF, database, Qwen, network, installed model or site session was needed. No new evidence search or human evaluation took place.

| Output | Platform comparison |
| --- | --- |
| summary.csv, paired-summary.csv, per-question.csv, pairs.csv | The four computed RFC 4180 CSV files matched **byte-for-byte** between the archived Linux and independent Windows results. |
| metrics.json | Linux regenerated the archived 189,830-byte file exactly. Windows wrote 196,378 bytes with native CRLF newlines. The parsed JSON was identical, and replacing only CRLF with LF in the Windows output reproduced the original SHA-256 exactly: `18f8275c19b90699b388e4cc87c16dac0657809d80b602d0cfbe9814e2acbc28`. This one file was **not** byte-identical before normalization. |

The original hashes and input byte checks were not changed. Normalization here describes an *output portability observation*, not relaxed certificate, source-edition, passage or ranking validation.
