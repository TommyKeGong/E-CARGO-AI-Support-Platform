# Local English retrieval evaluation encoder

This private test tool executes the official float32 ONNX export of [sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42), Apache-2.0, revision e8f8c211226b894fcb81acc59f3b34ba3efd5f42. Same upstream model and revision as the platform's `LOCAL_MODEL_ID`/`LOCAL_MODEL_REVISION`; **do not claim exact PyTorch equivalence** without comparison. Identify this experimental profile separately (e.g. suffix ONNX-fp32). No quantization in the verified profile, network access during inference, remote model code, pickle loading, model API, or generation.

The pinned model's SentenceTransformers configuration defines max_seq_length=128 and mean-token pooling. The tokenizer JSON includes its official special token processor. Inputs are whitespace-trimmed; masked mean pooling and L2-normalization occur locally. Longer inputs retain only their first 128 tokenizer tokens (including specials); consider this limit when discussing evidence recall.

## Reproduce
Install pinned dependencies in an independent Python 3.12 venv:
```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```
Download files listed in `model-file-manifest.json` from the fixed official revision URL, preserving relative paths beneath `model/`. LFS records retain the official SHA-256; all downloaded metadata/config files have official Git object checks. `verify.py` checks every file and declared size. Do not import unverified model assets from other sources.

Given a JSON list of strings (one per passage or question, in order):
```bash
.venv/bin/python encode.py input.json vectors.json --receipt receipt.json
```
The output is a JSON nested list, each row representing the corresponding input's 384-dimensional, finite normalized embedding. Import via `from encode import Encoder` and reuse a single Encoder() object for repeated batches. The test directory is standalone and does not need the MCP app installed.

## Verified smoke
Using 160 fictional generic texts (not benchmark questions or relevance data), official CPUExecutionProvider, 2 threads and batches of 8, session startup 2.29s, encoding 9.78s, peak RSS 1161.29 MiB. Model assets occupy approximately 458 MiB and the dedicated venv 262 MiB. All 160 rows had 384 finite dimensions and norms within 0.99999994–1.0. Generic related pair cosine 0.7347, unrelated pair -0.0200. No evidence of retrieval quality or numerical parity with production follows from this sanity check. See encoder-receipt.json.
