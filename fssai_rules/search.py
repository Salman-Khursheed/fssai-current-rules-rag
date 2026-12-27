"""Find the parts of orders that match a question, by words and by meaning."""
import re
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Plus

from .models import Order

SIZE, OVERLAP = 1200, 200
RRF = 60
EMBED_MODEL = "intfloat/multilingual-e5-small"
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

        _model = SentenceTransformer(EMBED_MODEL)
    return _model.encode([f"{kind}: {t}" for t in texts], normalize_embeddings=True)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class Index:
    def __init__(self, orders: list[Order], embed=e5_embed):
        self.chunks = [c for o in orders for c in chunks(o)]
        self._embed = embed
        self._words = [_words(c.text) for c in self.chunks]
        self._bm25 = BM25Plus(self._words)
        self._vectors = np.asarray(embed([c.text for c in self.chunks], "passage"))

    def search(self, query: str, k: int = 8) -> list[Chunk]:
        words = _words(query)
        word_scores = self._bm25.get_scores(words)
        sharing = [i for i, w in enumerate(self._words) if set(words) & set(w)]
        by_words = sorted(sharing, key=lambda i: -word_scores[i])
        meaning_scores = self._vectors @ np.asarray(self._embed([query], "query"))[0]
        by_meaning = np.argsort(-meaning_scores, kind="stable").tolist()
        return [self.chunks[i] for i in fuse([by_words, by_meaning])[:k]]
