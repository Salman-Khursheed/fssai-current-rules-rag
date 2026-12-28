"""Choose which orders go into the project. The CSV is edited by hand."""
import csv
import re
from pathlib import Path

from .catalogue import parse_catalogue
from .config import DATA, LABELS
from .models import Order

COLUMNS = ["id", "title", "date", "topic", "include", "reason", "url"]

_CHANGES = re.compile(r"withdraw|supersed|amend|extension|extend|revis|abeyance|clarif|modif|operationali[sz]|discontinu", re.I)
_LEAVE_OUT = (
    ("monthly report or survey", r"^report |survey"),
    ("asks for comments, not a rule", r"stakeholders?.? comments?|seeking comments|consultation paper|proposed notification"),
    ("frequently asked questions", r"\bFAQs?\b"),
    ("staff or portal notice", r"downtime|link officer|nodal officer|escalation|single sign on|present status"
     r"|public notice|special drive|system failure|corona virus|raft logo|digitization of enforcement|FoSTaC portal"),
)


def load_catalogue(raw: Path, fixes: Path = LABELS / "url_fixes.csv") -> list[Order]:
    """The whole list. FSSAI's own links lose "&" from file names, so some are corrected by hand."""
    current = parse_catalogue((raw / "advisories.js").read_text(encoding="utf-8"))
    archive = parse_catalogue((raw / "archive.js").read_text(encoding="utf-8"), archive=True)
    known = {o.id for o in current}
    orders = current + [o for o in archive if o.id not in known]
    if fixes.exists():
        with fixes.open(encoding="utf-8", newline="") as f:
            better = {row["id"]: row["url"] for row in csv.DictReader(f)}
        for order in orders:
            order.url = better.get(order.id, order.url)
    return orders


def suggest(order: Order, seen: set) -> tuple[str, str]:
    key = (order.listed_date, re.sub(r"\W+", "", order.title.lower()))
    if key in seen:
        return "no", "duplicate entry"
    seen.add(key)
    if _CHANGES.search(order.title) and not re.search(_LEAVE_OUT[1][1], order.title, re.I):
        return "yes", ""
    for reason, words in _LEAVE_OUT:
        if re.search(words, order.title, re.I):
            return "no", reason
    if order.topic == "licensing" and order.listed_date and order.listed_date.year < 2015:
        return "no", "early licensing set-up notice"
    return "yes", ""


def write_scope(orders: list[Order], path: Path) -> None:
    if path.exists():
        return
    seen: set = set()
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        out = csv.DictWriter(f, COLUMNS)
        out.writeheader()
        for o in sorted((o for o in orders if o.topic), key=lambda o: (o.topic, o.id)):
            include, reason = suggest(o, seen)
            out.writerow(dict(id=o.id, title=o.title, date=o.listed_date or "", topic=o.topic,
                              include=include, reason=reason, url=o.url))


def included_ids(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [r["id"] for r in csv.DictReader(f) if r["include"].strip().lower() == "yes"]


def duplicates(path: Path) -> set[str]:
    """Orders FSSAI listed twice. They must not count as separate targets."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {r["id"] for r in csv.DictReader(f) if r["reason"] == "duplicate entry"}


def latest_raw() -> Path:
    return max(p for p in (DATA / "raw").iterdir() if p.is_dir())


if __name__ == "__main__":
    orders = load_catalogue(latest_raw())
    write_scope(orders, LABELS / "scope.csv")
    print(len(orders), "orders in the catalogue;", len(included_ids(LABELS / "scope.csv")), "chosen")
