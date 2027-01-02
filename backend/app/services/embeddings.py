import hashlib
import math
import re
import requests
from flask import current_app

LOCAL_DIM = 128


def _local_hash_embedding(text: str) -> list[float]:
    """Deterministic local token-hash embedding for offline vector similarity."""
    vec = [0.0] * LOCAL_DIM
    tokens = re.findall(r"[a-zA-Z0-9]{3,}", (text or "").lower())
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % LOCAL_DIM
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def compute_embedding(text: str) -> list[float]:
    provider = current_app.config.get("EMBEDDING_PROVIDER", "local")
    api_key = current_app.config.get("EMBEDDING_API_KEY", "")
    model = current_app.config.get("EMBEDDING_MODEL", "text-embedding-3-small")

    if provider == "openai" and api_key:
        try:
            resp = requests.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "input": (text or "")[:8000]},
                timeout=20,
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
        except Exception:
            pass
    elif provider == "gemini" and api_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent?key={api_key}"
            resp = requests.post(
                url,
                json={"content": {"parts": [{"text": (text or "")[:8000]}]}},
                timeout=20,
            )
            resp.raise_for_status()
            return resp.json()["embedding"]["values"]
        except Exception:
            pass

    return _local_hash_embedding(text)


def cosine_sim(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return max(0.0, min(1.0, dot / (na * nb)))
