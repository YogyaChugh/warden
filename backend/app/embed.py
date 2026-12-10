"""Local embeddings: free, offline, no key. Saved to disk, so each text is only computed once."""
import asyncio
import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.config import settings

CACHE = Path(__file__).resolve().parents[1] / ".cache" / "embed"


@lru_cache
def _model():  # noqa: ANN202
    from fastembed import TextEmbedding

    return TextEmbedding(settings().embedding_model, threads=1)


@lru_cache(maxsize=4096)
def _one(text: str) -> tuple[float, ...]:
    text = text[:1200] or " "
    key = hashlib.sha256(f"{settings().embedding_model}|{text}".encode()).hexdigest()
    path = CACHE / f"{key}.npy"
    if path.exists():
        return tuple(np.load(path).tolist())
    v = np.asarray(next(iter(_model().embed([text]))), dtype=float)
    v /= np.linalg.norm(v)
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{id(v)}.tmp.npy")
    np.save(tmp, v)
    tmp.rename(path)
    return tuple(v.tolist())


async def embed(text: str) -> tuple[float, ...]:
    return await asyncio.to_thread(_one, text)


def cosine(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return float(np.dot(a, b))
