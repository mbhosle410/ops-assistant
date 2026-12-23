"""Turn text into vectors.

HashingEmbedder runs offline with no model download. It hashes words and
word pairs into a fixed-size vector (the "hashing trick"), so texts that
share words end up close together. It matches on words, not meaning, but it
is fast, free and deterministic, which makes it good for tests and demos.

OpenAIEmbedder calls a real embedding model and asks for the same number of
dimensions, so the database column doesn't change.
"""

import hashlib
import math
import re
from typing import Protocol

from .config import Settings, get_settings
from .models import EMBEDDING_DIM

WORD = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    "a an and are as at be by do does for from how i if in is it of on or so that the this to "
    "was what when where which who why will with you your my we our".split()
)


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


def tokenize(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if w not in STOPWORDS]


class HashingEmbedder:
    def __init__(self, dim: int = EMBEDDING_DIM):
        self.dim = dim

    def _bucket(self, feature: str) -> tuple[int, float]:
        digest = hashlib.md5(feature.encode()).digest()
        index = int.from_bytes(digest[:4], "little") % self.dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        return index, sign

    def embed_one(self, text: str) -> list[float]:
        words = tokenize(text)
        features = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
        vector = [0.0] * self.dim
        for feature in features:
            index, sign = self._bucket(feature)
            vector[index] += sign
        # Scale to length 1 so cosine distance compares direction, not text length.
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_one(t) for t in texts]


class OpenAIEmbedder:
    def __init__(self, settings: Settings):
        from openai import OpenAI  # optional dependency

        self.client = OpenAI(api_key=settings.openai_api_key, base_url=settings.llm_base_url or None)
        self.model = settings.embedding_model
        self.dim = settings.embedding_dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self.client.embeddings.create(model=self.model, input=texts, dimensions=self.dim)
        return [item.embedding for item in response.data]


def get_embedder(settings: Settings | None = None) -> Embedder:
    settings = settings or get_settings()
    if settings.embedding_dim != EMBEDDING_DIM:
        raise ValueError(f"EMBEDDING_DIM must be {EMBEDDING_DIM} to match the database column")
    if settings.embedding_provider == "openai":
        return OpenAIEmbedder(settings)
    return HashingEmbedder(settings.embedding_dim)
