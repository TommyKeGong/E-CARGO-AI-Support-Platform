"""Local pinned MiniLM ONNX encoder; no provider, network or remote code at run time.

Input: JSON list of strings. Output: JSON list of equally ordered 384-d vectors.
Also import Encoder for reuse across requests.
"""
from pathlib import Path
import argparse
import hashlib
import json
import resource
import time

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "model"
MODEL_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
DIMENSION = 384
MAX_LENGTH = 128


class Encoder:
    def __init__(self, batch_size=8, threads=2, variant="model.onnx"):
        if not 1 <= batch_size <= 32 or not 1 <= threads <= 4:
            raise ValueError("batch size 1-32 / threads 1-4")
        p = MODEL / "onnx" / variant
        if variant not in ("model.onnx", "model_quint8_avx2.onnx"):
            raise ValueError("unapproved ONNX variant")
        self.variant = variant
        self.batch_size = batch_size
        self.tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=MAX_LENGTH)
        self.tokenizer.enable_padding(
            direction="right", pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>"
        )
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.session = ort.InferenceSession(str(p), sess_options=options, providers=["CPUExecutionProvider"])
        self.inputs = [item.name for item in self.session.get_inputs()]
        if "last_hidden_state" not in [item.name for item in self.session.get_outputs()]:
            raise RuntimeError("Unexpected official embedding ONNX structure")

    def encode(self, values, normalize_embeddings=True, show_progress_bar=False):
        if not isinstance(values, (tuple, list)) or not all(isinstance(x, str) for x in values):
            raise TypeError("Pass list of strings; one output vector per input")
        if not values:
            return np.empty((0, DIMENSION), np.float32)
        parts = []
        for start in range(0, len(values), self.batch_size):
            # SentenceTransformers strips whitespace before tokenization.
            batch = self.tokenizer.encode_batch([v.strip() for v in values[start:start+self.batch_size]])
            feeds = {
                "input_ids": np.asarray([v.ids for v in batch], dtype=np.int64),
                "attention_mask": np.asarray([v.attention_mask for v in batch], dtype=np.int64),
                "token_type_ids": np.asarray([v.type_ids for v in batch], dtype=np.int64),
            }
            hidden = self.session.run(["last_hidden_state"], {name: feeds[name] for name in self.inputs})[0]
            mask = feeds["attention_mask"].astype(np.float32)[..., None]
            vectors = (hidden*mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
            if normalize_embeddings:
                vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1.e-12)
            if vectors.shape != (len(batch), DIMENSION) or not np.isfinite(vectors).all():
                raise RuntimeError("Invalid embedding shape/values")
            parts.append(vectors)
        return np.concatenate(parts, axis=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--variant", default="model.onnx")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()
    start = time.monotonic()
    texts = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(texts, list):
        raise ValueError("JSON input must be a list of strings")
    encoder = Encoder(args.batch_size, args.threads, args.variant)
    loaded = time.monotonic()
    vectors = encoder.encode(texts)
    elapsed = time.monotonic() - loaded
    args.output.write_text(json.dumps(vectors.tolist(), separators=(",", ":"))+"\n", encoding="utf-8")
    meta = {
        "model_id": MODEL_ID, "revision": REVISION, "variant": args.variant,
        "input_file_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
        "vector_file_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        "license": "apache-2.0", "dimension": DIMENSION, "max_sequence_length": MAX_LENGTH,
        "pooling": "attention-mask mean + L2 normalization", "runtime": ort.__version__,
        "provider": "CPUExecutionProvider", "local_only": True, "batch_size": args.batch_size,
        "threads": args.threads, "n": len(texts), "init_s": loaded-start, "encode_s": elapsed,
        "max_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
        "norm_range": [float(np.min(np.linalg.norm(vectors, axis=1))),
                       float(np.max(np.linalg.norm(vectors, axis=1)))] if len(texts) else [],
    }
    if args.receipt:
        args.receipt.write_text(json.dumps(meta, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
