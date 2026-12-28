"""Choose the orders to label by hand, and save those labels."""
import csv
import random
from datetime import date
from pathlib import Path

from .models import RELATIONS, SCOPES, TARGET_TYPES, Link, Order

COLUMNS = ["source_id", "relation", "target_id", "target_type", "scope", "quote"]
SEED = 2027


def choose_sample(orders: list[Order], exclude: set[str], size: int = 60) -> list[str]:
    """Take topics in turn, so each gets the same number until it runs out."""
    pick = random.Random(SEED)
    piles: dict[str, list[str]] = {}
    for order in sorted(orders, key=lambda o: o.id):
        if order.text and order.id not in exclude:
            piles.setdefault(order.topic, []).append(order.id)
    for topic in sorted(piles):
        pick.shuffle(piles[topic])
    chosen = []
    while len(chosen) < size and any(piles.values()):
        for topic in sorted(piles):
            if piles[topic] and len(chosen) < size:
                chosen.append(piles[topic].pop())
    pick.shuffle(chosen)
    return chosen


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def next_to_label(sample: list[str], path: Path) -> str | None:
    done = {r["source_id"] for r in read_rows(path)}
    return next((i for i in sample if i not in done), None)


def finish(path: Path, source_id: str, links: list[dict]) -> None:
    """Save every link for one order. No links is saved as one row with relation "none"."""
    rows = read_rows(path)
    if any(r["source_id"] == source_id for r in rows):
        raise ValueError(f"{source_id} is already labelled")
    for link in links:
        if (link["relation"] not in RELATIONS or link["scope"] not in SCOPES or link["target_type"] not in TARGET_TYPES
                or not link["quote"].strip()):
            raise ValueError("each link needs a relation, a target type, whole or part, and the sentence that proves it")
    rows += [dict(link, source_id=source_id) for link in links] or [dict.fromkeys(COLUMNS, "") | dict(source_id=source_id, relation="none")]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, COLUMNS)
        out.writeheader()
        out.writerows(rows)


def gold_links(path: Path) -> list[Link]:
    """Labels that name a known order or regulation. Others cannot be matched, so they are not scored."""
    return [Link(source_id=r["source_id"], relation=r["relation"], target_type=r["target_type"], target_id=r["target_id"],
                 target_date=None, target_file_no="", target_subject="", scope=r["scope"], quote=r["quote"],
                 effective_date=None, until_date=None, state="verified")
            for r in read_rows(path) if r["target_id"]]


def targets_for(order: Order, orders: list[Order]) -> list[Order]:
    """Orders this one could change, newest first, with undated ones last."""
    limit = order.listed_date or date.max
    possible = [o for o in orders if o.id != order.id and (o.listed_date is None or o.listed_date <= limit)]
    return sorted(possible, key=lambda o: o.listed_date or date.min, reverse=True)


if __name__ == "__main__":
    from .config import DB, LABELS
    from .store import Store

    path = LABELS / "gold_sample.csv"
    if path.exists():
        raise SystemExit(f"{path} already exists; the sample must not change once labelling starts")
    pilot = {r["id"] for r in read_rows(LABELS / "pilot.csv")}
    chosen = choose_sample(Store(DB).orders(), exclude=pilot)
    path.write_text("id\n" + "\n".join(chosen) + "\n", encoding="utf-8", newline="\n")
    print(len(chosen), "orders to label")
