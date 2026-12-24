"""Pinned, CPU-only excerpt encoder; dependency/model loading is explicit and local."""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path

from .excerpt_embeddings import EncoderProfile

MODEL_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2:onnx-fp32"
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
PROFILE = EncoderProfile(MODEL_ID, MODEL_REVISION, 384)
MAX_TOKENS = 128

# Fixed upstream revision's official SHA-256 values; no operator-controlled manifest.
_ASSETS = {
    "onnx/model.onnx": (
        470301610,
        "10f7a088420252b26caf819236ca2c9d2987afd0fc06fec7553b542a5655a05a",
    ),
    "tokenizer.json": (9081518, "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"),
    "1_Pooling/config.json": (
        190,
        "4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23",
    ),
    "sentence_bert_config.json": (
        53,
        "70f4448f31320443fe3557cacea5abf2dcc4915dda8c80646bec9f3bb0aa5a1f",
    ),
}


def verify_assets(root: Path) -> None:
    for name, (size, digest) in _ASSETS.items():
        path = root / name
        try:
            if path.stat().st_size != size or not path.is_file():
                raise ValueError("Pinned model asset mismatch")
            with path.open("rb") as data:
                if hashlib.file_digest(data, "sha256").hexdigest() != digest:
                    raise ValueError("Pinned model asset mismatch")
        except OSError:
            raise ValueError("Pinned model asset unavailable") from None


class LocalONNXEncoder:
    """Own a single tokenizer/session. No external clients or model download code."""

    def __init__(self, root: Path):
        verify_assets(root)
        # Optional dependencies; import only on explicit construction.
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self._np = np
        self._tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self._tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self._tokenizer.enable_padding(
            direction="right",
            pad_id=self._tokenizer.token_to_id("<pad>"),
            pad_token="<pad>",
        )
        settings = ort.SessionOptions()
        settings.intra_op_num_threads = 2
        settings.inter_op_num_threads = 1
        settings.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        settings.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self._session = ort.InferenceSession(
            str(root / "onnx/model.onnx"),
            sess_options=settings,
            providers=["CPUExecutionProvider"],
        )
        self._inputs = tuple(i.name for i in self._session.get_inputs())
        if (
            not self._inputs
            or not set(self._inputs) <= {"input_ids", "attention_mask", "token_type_ids"}
            or "last_hidden_state" not in {o.name for o in self._session.get_outputs()}
        ):
            raise ValueError("Unexpected pinned model structure")
        self._lock = threading.Lock()
        # Validate output profile at startup; do not wait for a user's first question.
        self.encode_query("Local encoder readiness check.")

    def encode_query(self, query: str) -> tuple[float, ...]:
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 3600 or len(query) > 3600:
            raise ValueError("Invalid excerpt text")
        np = self._np
        with self._lock:
            encoded = self._tokenizer.encode(query.strip())
            feeds = {
                "input_ids": np.asarray([encoded.ids], dtype=np.int64),
                "attention_mask": np.asarray([encoded.attention_mask], dtype=np.int64),
                "token_type_ids": np.asarray([encoded.type_ids], dtype=np.int64),
            }
            hidden = self._session.run(["last_hidden_state"], {n: feeds[n] for n in self._inputs})[
                0
            ]
            mask = feeds["attention_mask"].astype(np.float32)[..., None]
            mean = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
            mean /= np.maximum(np.linalg.norm(mean, axis=1, keepdims=True), 1.0e-12)
            if mean.shape != (1, PROFILE.dimension):
                raise ValueError("Unexpected embedding dimension")
            return PROFILE.vector(mean[0])
