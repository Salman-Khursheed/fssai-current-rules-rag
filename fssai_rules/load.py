"""Put the saved orders and checked links together."""
from .config import AS_OF, DB, LABELS
from .store import Store
from .timeline import Timeline
from .verify import apply_review, matched_links


def load_timeline(store: Store | None = None) -> Timeline:
    links, orders = matched_links(store or Store(DB))
    return Timeline(orders, apply_review(links, LABELS / "review.csv"), AS_OF)
