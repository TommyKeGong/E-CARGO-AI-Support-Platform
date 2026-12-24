"""One pinned Apache-2.0 model, local ONNX CPU only."""

from __future__ import annotations

import hashlib
from pathlib import Path

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
ASSETS = {
    "onnx/model.onnx": (
        91011230,
        "5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a",
    ),
    "tokenizer.json": (
        711396,
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
    "config.json": (
        794,
        "380e02c93f431831be65d99a4e7e5f67c133985bf2e77d9d4eba46847190bacc",
    ),
    "tokenizer_config.json": (
        1330,
        "a5c2e5a7b1a29a0702cd28c08a399b5ecc110c263009d17f7e3b415f25905fd8",
    ),
    "special_tokens_map.json": (
        132,
        "3c3507f36dff57bce437223db3b3081d1e2b52ec3e56ee55438193ecb2c94dd6",
    ),
}


def verify(root: Path):
    for name, (size, digest) in ASSETS.items():
        path = root / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size != size:
            raise ValueError("Required model asset missing or invalid")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Pinned model asset differs")


class LocalCrossEncoder:
    def __init__(self, root: Path):
        verify(root)
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        if self.tokenizer.token_to_id("[PAD]") != 0:
            raise ValueError("Wrong tokenizer pad ID")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.session = ort.InferenceSession(
            str(root / "onnx/model.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.inputs = {x.name for x in self.session.get_inputs()}
        if (
            self.inputs != {"input_ids", "attention_mask", "token_type_ids"}
            or {x.name for x in self.session.get_outputs()} != {"logits"}
            or self.session.get_providers() != ["CPUExecutionProvider"]
        ):
            raise ValueError("Unexpected ONNX structure")
        self.pairs = self.batches = 0
        self.identity = {
            "model": MODEL,
            "revision": REVISION,
            "assets": ASSETS,
            "cpu_threads": 2,
            "batch": 4,
            "max_pair_tokens": 512,
        }

    def predict(self, pairs):
        if not 1 <= len(pairs) <= 20:
            raise ValueError("Invalid cross-encoder batch")
        result = []
        np = self.np
        for start in range(0, len(pairs), 4):
            enc = self.tokenizer.encode_batch(
                pairs[start : start + 4], add_special_tokens=True
            )
            length = max(len(e.ids) for e in enc)
            if length > 512:
                raise ValueError("Pair exceeds pinned context")
            for e in enc:
                e.pad(
                    length,
                    direction="right",
                    pad_id=0,
                    pad_type_id=0,
                    pad_token="[PAD]",
                )
            feeds = {
                "input_ids": np.asarray([e.ids for e in enc], dtype=np.int64),
                "attention_mask": np.asarray(
                    [e.attention_mask for e in enc], dtype=np.int64
                ),
                "token_type_ids": np.asarray([e.type_ids for e in enc], dtype=np.int64),
            }
            values = self.session.run(["logits"], feeds)[0]
            if values.shape != (len(enc), 1) or not np.isfinite(values).all():
                raise ValueError("Unexpected cross-encoder logits")
            result.extend(float(x) for x in values[:, 0])
            self.pairs += len(enc)
            self.batches += 1
        return result
