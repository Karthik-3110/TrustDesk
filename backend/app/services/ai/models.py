"""Local inference only. Downloads are an explicit operator step."""

import os
import re
from functools import lru_cache
from hashlib import sha256
from threading import RLock

from app.core.config import settings  # noqa: F401

EMBED = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
RERANK = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
REV = os.getenv("EMBEDDING_REVISION", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41")
RREV = os.getenv("RERANKER_REVISION", "233902d25c440f23af6f7d6e94d2946bac0bee0a")
MODEL = EMBED + "@" + REV
SIZE = int(os.getenv("RAG_CHUNK_SIZE", "220"))
OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "40"))
POLICY = f"v1/{SIZE}/{OVERLAP}"
lock = RLock()


@lru_cache(maxsize=4)
def load(rank=False, download=False):
    from sentence_transformers import CrossEncoder, SentenceTransformer

    cls, name, rev = (
        (CrossEncoder, RERANK, RREV) if rank else (SentenceTransformer, EMBED, REV)
    )
    model = cls(
        name,
        revision=rev,
        local_files_only=not download,
        device=os.getenv("AI_DEVICE") or None,
    )
    if not rank and (
        model.get_embedding_dimension() != 384
        or int(os.getenv("EMBEDDING_DIMENSION", "384")) != 384
    ):
        raise ValueError("Expected 384-dimensional embeddings")
    return model


def embed(texts):
    with lock:
        model = load()
        if any(
            len(model.tokenizer.encode(x, truncation=False)) > model.max_seq_length
            for x in texts
        ):
            raise ValueError("Embedding token budget exceeded")
        return model.encode(
            texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False
        )


def rerank(question, texts):
    from torch.nn import Identity

    with lock:
        return load(True).predict(
            [(question, t) for t in texts],
            activation_fn=Identity(),
            batch_size=16,
            show_progress_bar=False,
        )


def digest(value):
    return sha256(value.encode()).hexdigest()


def chunks(pages):
    with lock:
        model = load()
        tok = model.tokenizer
        limit = min(SIZE, model.max_seq_length - tok.num_special_tokens_to_add(False))
        if not 0 <= OVERLAP < limit:
            raise ValueError("Invalid overlap")
        for page, raw in pages:
            text = "\n".join(
                " ".join(line.split()) for line in raw.replace("\x00", " ").splitlines()
            ).strip()
            if not text:
                continue
            offsets = tok(
                text,
                add_special_tokens=False,
                return_offsets_mapping=True,
                verbose=False,
                truncation=False,
            )["offset_mapping"]
            boundaries = {m.end() for m in re.finditer(r"(?:[.!?](?=\s)|\n+)", text)}
            headings = [
                (m.start(), m.group().strip())
                for m in re.finditer(
                    r"(?m)^(?:[A-Z][A-Z &-]{3,80}|[^\n]{2,75}:|#{1,5} .{1,75})$", text
                )
            ]
            start = 0
            while start < len(offsets):
                end = min(start + limit, len(offsets))
                if end < len(offsets):
                    for i in range(end, start + max(OVERLAP, limit // 2), -1):
                        if any(
                            j in boundaries
                            for j in range(offsets[i - 1][1], offsets[i][0] + 1)
                        ):
                            end = i
                            break
                a = offsets[start][0]
                while end > start:
                    value = text[a : offsets[end - 1][1]].strip()
                    count = len(
                        tok.encode(value, add_special_tokens=False, truncation=False)
                    )
                    if count <= limit:
                        break
                    end -= 1
                if end <= start or not count:
                    raise ValueError("Unrepresentable text")
                heading = next((s for pos, s in reversed(headings) if pos <= a), None)
                yield {
                    "content": value,
                    "page": page,
                    "heading": heading,
                    "tokens": count,
                    "fingerprint": digest(value),
                }
                if end == len(offsets):
                    break
                start = max(start + 1, end - OVERLAP)
