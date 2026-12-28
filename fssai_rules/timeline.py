"""Work out what became of an order. Plain rules, no LLM."""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from .config import DB
from .models import Link, Order

NEUTRAL = ("clarifies", "confirms")  # these never change an order's status


@dataclass
class StatusResult:
    status: str
    reasons: list[Link] = field(default_factory=list)


def _in_effect(links: list[Link], dates: dict[str, date | None], as_of: date) -> list[Link]:
    def started(link):
        issued = dates.get(link.source_id)
        return (issued is None or issued <= as_of) and (link.effective_date is None or link.effective_date <= as_of)

    return [l for l in links if started(l)]


def _ends(order_id: str, end: date | None, links: list[Link], seen: frozenset = frozenset()) -> date | None:
    """The last day after any extensions. None means open-ended."""
    seen = seen | {order_id}
    for link in links:
        if end is None:
            return None
        if link.relation == "extends" and link.target_id == order_id and link.source_id not in seen:
            later = _ends(link.source_id, link.until_date, links, seen)
            end = max(end, later) if later else None
    return end


def _endings(order_id: str, verified: list[Link]) -> list[Link]:
    """Links that end the whole order."""
    return [l for l in verified if l.target_id == order_id and l.relation in ("withdraws", "replaces")
            and l.scope == "whole"]


def _lost_its_purpose(order_id: str, verified: list[Link], seen: frozenset = frozenset()) -> list[Link]:
    """What ended the older orders, if this one only extends or explains orders that have all been ended."""
    outgoing = [l for l in verified if l.source_id == order_id and l.target_type == "order" and l.relation != "confirms"]
    if order_id in seen or any(l.relation not in ("extends", "clarifies") for l in outgoing):
        return []
    found = []
    for target in dict.fromkeys(l.target_id for l in outgoing):
        ended = _endings(target, verified) or _lost_its_purpose(target, verified, seen | {order_id})
        if not ended:
            return []
        found += [l for l in ended if l not in found]
    return found


def status(order_id: str, orders: list[Order], links: list[Link], as_of: date) -> StatusResult:
    dates = {o.id: o.best_date for o in orders}
    order = next(o for o in orders if o.id == order_id)
    if order.best_date and order.best_date > as_of:
        return StatusResult("uncertain")
    current = _in_effect([l for l in links if l.target_type == "order" and l.source_id in dates], dates, as_of)
    verified = [l for l in current if l.state == "verified"]
    incoming = [l for l in verified if l.target_id == order_id]
    cancelled = {l.target_id for l in verified if l.relation == "withdraws" and l.scope == "whole"}
    extensions = [l for l in verified if l.relation == "extends" and l.scope == "whole"
                  and l.source_id not in cancelled]

    endings = _endings(order_id, verified)
    if endings:
        sound = [l for l in endings if l.source_id not in cancelled]
        return StatusResult("withdrawn_or_replaced", sound) if sound else StatusResult("uncertain", endings)

    unsettled = [l for l in current if l.state == "needs_review" and l.relation not in NEUTRAL and order_id in l.candidates]
    if unsettled or order.best_date is None:
        return StatusResult("uncertain", unsettled)

    paused = []
    for l in incoming:
        if l.relation == "pauses" and l.source_id not in cancelled:
            end = _ends(l.source_id, l.until_date, extensions)
            if end is None or as_of <= end:
                paused.append(l)
    if paused:
        return StatusResult("paused", paused)

    if order.valid_until:
        end = _ends(order_id, order.valid_until, extensions)
        if end and as_of > end:
            return StatusResult("expired", [l for l in extensions if l.target_id == order_id])

    changes = [l for l in incoming if l.relation in ("amends", "extends", "withdraws", "replaces")]
    sound = [l for l in changes if l.source_id not in cancelled]
    if sound:
        return StatusResult("partly_changed", sound)
    # Only cancelled orders changed it. It stands as before if a later order says so; otherwise nobody has said.
    if changes and not any(l.relation == "confirms" and l.source_id not in cancelled for l in incoming):
        return StatusResult("uncertain", changes)

    lost = _lost_its_purpose(order_id, verified)
    if lost:
        return StatusResult("uncertain", lost)
    return StatusResult("no_later_change_found")


def related(order_id: str, links: list[Link], hops: int = 2, limit: int = 6) -> list[str]:
    """Orders connected to this one, nearest first, with those that change it before the rest."""
    edges = [l for l in links if l.state == "verified" and l.target_type == "order"]
    found, edge_of_search = [], [order_id]
    for _ in range(hops):
        reached = []
        for here in edge_of_search:
            incoming = sorted((l for l in edges if l.target_id == here), key=lambda l: l.relation in NEUTRAL)
            neighbours = [l.source_id for l in incoming] + [l.target_id for l in edges if l.source_id == here]
            reached += [n for n in neighbours if n != order_id and n not in found and n not in reached]
        reached = list(dict.fromkeys(reached))
        found += reached
        edge_of_search = reached
    return found[:limit]


@dataclass
class Timeline:
    """The orders, their links and a date, kept together."""

    orders: list[Order]
    links: list[Link]
    as_of: date

    def __post_init__(self):
        self.by_id = {o.id: o for o in self.orders}

    def status(self, order_id: str) -> StatusResult:
        return status(order_id, self.orders, self.links, self.as_of)

    def related(self, order_id: str, hops: int = 2) -> list[str]:
        dates = {o.id: o.best_date for o in self.orders}
        known = [l for l in self.links if l.source_id in dates and l.target_id in dates
                 and (dates[l.target_id] is None or dates[l.target_id] <= self.as_of)]
        return related(order_id, _in_effect(known, dates, self.as_of), hops)


if __name__ == "__main__":
    from .load import load_timeline
    from .store import Store

    timeline = load_timeline()
    results = {o.id: timeline.status(o.id) for o in Store(DB).orders()}
    print(Counter(r.status for r in results.values()))
    for oid, r in results.items():
        if r.status != "no_later_change_found":
            print(oid, r.status, [l.source_id for l in r.reasons])
