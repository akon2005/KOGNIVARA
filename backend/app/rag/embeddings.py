import hashlib
import logging
import os
import re
from typing import List

import numpy as np

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class DeterministicHashEmbedder:
    """
    Deterministic 384-d L2-normalized character/word n-gram projection embedder.
    Used as an automatic offline fallback when SentenceTransformer model weights
    cannot be loaded locally.
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def _embed_one(self, text: str) -> List[float]:
        vec = np.zeros(self.dim, dtype=np.float32)
        cleaned = text.lower()
        words = re.findall(r"[a-z0-9]{2,}", cleaned)
        features: list[tuple[str, float]] = []

        for w in words:
            features.append((f"w:{w}", 1.5))
        for i in range(len(words) - 1):
            features.append((f"bi:{words[i]}_{words[i+1]}", 1.2))
        compact = re.sub(r"\s+", " ", cleaned)
        for i in range(max(0, len(compact) - 3)):
            features.append((f"c4:{compact[i:i+4]}", 0.35))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            h = int.from_bytes(digest, "little")
            idx = h % self.dim
            sign = 1.0 if ((h >> 17) & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 1e-12:
            vec /= norm
        return vec.tolist()

    def encode(self, texts: List[str]) -> List[List[float]]:
        return [self._embed_one(t) for t in texts]


class EmbeddingService:
    def __init__(self) -> None:
        settings = get_settings()
        self.dim = settings.EMBEDDING_DIM
        self.model_name = settings.EMBEDDING_MODEL
        self._st_model = None
        self._fallback = DeterministicHashEmbedder(dim=self.dim)
        self.backend_name = "uninitialized"
        self._init_attempted = False

    def _ensure_model(self) -> None:
        if self._init_attempted:
            return
        self._init_attempted = True

        if os.getenv("KOGNIVARA_OFFLINE_EMBEDDINGS", "0") == "1":
            self.backend_name = "deterministic_hash_projection"
            return

        try:
            from sentence_transformers import SentenceTransformer

            # Prefer cached local model first so startup never stalls on network
            try:
                self._st_model = SentenceTransformer(self.model_name, local_files_only=True)
                self.backend_name = f"sentence_transformers:{self.model_name}"
                logger.info("Loaded cached SentenceTransformer model: %s", self.model_name)
                return
            except Exception:
                self._st_model = SentenceTransformer(self.model_name)
                self.backend_name = f"sentence_transformers:{self.model_name}"
                logger.info("Loaded SentenceTransformer model: %s", self.model_name)
                return
        except Exception as exc:
            logger.warning(
                "Falling back to deterministic offline embeddings (%s): %s",
                self.model_name,
                exc,
            )
            self._st_model = None
            self.backend_name = "deterministic_hash_projection"

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        self._ensure_model()
        if self._st_model is not None:
            vectors = self._st_model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return [v.tolist() for v in vectors]
        return self._fallback.encode(texts)

    def embed_query(self, query: str) -> List[float]:
        return self.embed_texts([query])[0]


_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service
