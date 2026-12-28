"""Put the saved orders and checked links together."""
from .config import AS_OF, DB, LABELS
from .store import Store
from .timeline import Timeline
from .verify import added_links, apply_review, matched_links


def load_timeline(store: Store | None = None) -> Timeline:
    links, orders = matched_links(store or Store(DB))
    links = apply_review(links, LABELS / "review.csv") + added_links(LABELS / "added_links.csv", orders)
    return Timeline(orders, links, AS_OF)
