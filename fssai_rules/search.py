"""Find the parts of orders that match a question, by words and by meaning."""
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Plus

from .config import DATA
from .models import Order

SIZE, OVERLAP = 1200, 200
RRF = 60
EMBED_MODEL = "intfloat/multilingual-e5-small"
EMBED_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"  # the exact copy used for the results
# Split on spaces and punctuation. \w would break Hindi and Telugu words at their vowel signs.
_WORD = re.compile(r"[^\s!-/:-@\[-`{-~।“”‘’–—]+")


@dataclass
class Chunk:
    order_id: str
    text: str


def chunks(order: Order) -> list[Chunk]:
    """Overlapping pieces, each starting with the title. An order with no text gives its title alone."""
    parts, start = [], 0
    while True:
        parts.append(Chunk(order.id, f"{order.title}\n{order.text[start:start + SIZE]}"))
        if start + SIZE >= len(order.text):
            return parts
        start += SIZE - OVERLAP


def fuse(rankings: list[list[int]]) -> list[int]:
    """Reciprocal rank fusion: items high in several lists come first."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for place, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0) + 1 / (RRF + place)
    return sorted(scores, key=scores.get, reverse=True)


_model = None


def e5_embed(texts: list[str], kind: str) -> np.ndarray:
    """kind is "query" or "passage"; the model was trained with these prefixes."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(EMBED_MODEL, revision=EMBED_REVISION)
    return _model.encode([f"{kind}: {t}" for t in texts], normalize_embeddings=True)


def saved(embed, path: Path):
    """Wrap embed so each passage is only worked out once. Questions are never saved."""

    def wrapped(texts: list[str], kind: str) -> np.ndarray:
        if kind != "passage":
            return embed(texts, kind)
        known = {}
        if path.exists():
            with np.load(path) as f:
                known = dict(zip(f["keys"].tolist(), f["vectors"]))
        keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
        new = {k: t for k, t in zip(keys, texts) if k not in known}
        if new:
            known.update(zip(new, embed(list(new.values()), kind)))
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(path, keys=np.array(list(known)), vectors=np.array(list(known.values())))
        return np.array([known[k] for k in keys])

    return wrapped


default_embed = saved(e5_embed, DATA / f"vectors-{EMBED_REVISION[:8]}.npz")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class Index:
    def __init__(self, orders: list[Order], embed=default_embed):
        self.chunks = [c for o in orders for c in chunks(o)]
        self._embed = embed
        corpus = [_words(c.text) for c in self.chunks]
        self._words = [set(words) for words in corpus]
        self._bm25 = BM25Plus(corpus) if any(corpus) else None
        self._vectors = np.asarray(embed([c.text for c in self.chunks], "passage")) if self.chunks else None

    def search(self, query: str, k: int = 8, also: str = "") -> list[Chunk]:
        """also: other words for the same question, searched beside it."""
        if not self.chunks or k <= 0:
            return []
        queries = {query.strip().casefold(): query.strip()}
        queries.setdefault(also.strip().casefold(), also.strip())
        rankings = [r for text in queries.values() if text for r in self._rank(text)]
        return [self.chunks[i] for i in fuse(rankings)[:k]]

    def _rank(self, text: str) -> list[list[int]]:
        by_words = []
        if self._bm25 is not None:
            words = _words(text)
            terms = set(words)
            word_scores = self._bm25.get_scores(words)
            sharing = [i for i, words in enumerate(self._words) if terms & words]
            by_words = sorted(sharing, key=lambda i: -word_scores[i])
        meaning_scores = self._vectors @ np.asarray(self._embed([text], "query"))[0]
        return [by_words, np.argsort(-meaning_scores, kind="stable").tolist()]
