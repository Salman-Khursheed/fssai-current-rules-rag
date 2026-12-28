"""Put the saved orders and checked links together."""
import sys

from .config import AS_OF, DB, LABELS
from .store import Store
from .timeline import Timeline
from .verify import added_links, apply_review, matched_links


def warn_unsettled(links) -> None:
    waiting = sum(l.state == "needs_review" for l in links)
    if waiting:
        print(f"{waiting} link(s) could not be matched and make their possible targets uncertain. "
              "Run `python -m fssai_rules.verify` and fill in labels/review.csv.", file=sys.stderr)


def load_timeline(store: Store | None = None) -> Timeline:
    links, orders = matched_links(store or Store(DB))
    links = apply_review(links, LABELS / "review.csv", orders) + added_links(LABELS / "added_links.csv", orders)
    warn_unsettled(links)
    return Timeline(orders, links, AS_OF)
