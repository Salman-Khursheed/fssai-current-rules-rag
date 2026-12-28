"""Download order PDFs slowly, once each."""
import csv
import time
import urllib.request
from pathlib import Path

from .config import DATA, DB, LABELS
from .models import Order
from .scope import included_ids, latest_raw, load_catalogue
from .store import Store

PAUSE_SECONDS = 1.5
GIVE_UP_AFTER = 5


class SiteDown(Exception):
    """Several downloads in a row failed, so carrying on would only add load."""


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (student research; slow, one pass)"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def download(orders: list[Order], folder: Path) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    failed, in_a_row = [], 0
    try:
        for order in orders:
            path = folder / f"{order.id}.pdf"
            if path.exists():
                continue
            try:
                body = _get(order.url)
                problem, down = ("", False) if body.startswith(b"%PDF-") else ("not a PDF", True)
            except OSError as error:
                problem, down = str(error), getattr(error, "code", None) != 404
            if problem:
                failed.append((order.id, order.url, problem))
                in_a_row = in_a_row + 1 if down else 0
                if in_a_row >= GIVE_UP_AFTER:
                    raise SiteDown(problem)
            else:
                in_a_row = 0
                path.write_bytes(body)
            time.sleep(PAUSE_SECONDS)
    finally:
        with (folder.parent / "failed.csv").open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([("id", "url", "problem"), *failed])
    return [oid for oid, _, _ in failed]


def sync(store: Store, catalogue: list[Order], scope: Path) -> list[Order]:
    """Make the store hold exactly the orders marked yes, keeping text already read."""
    with scope.open(encoding="utf-8-sig", newline="") as f:
        topics = {row["id"]: row["topic"] for row in csv.DictReader(f)}
    chosen = set(included_ids(scope))
    for old in store.orders():
        if old.id not in chosen:
            store.remove_order(old.id)
    orders = []
    for listed in catalogue:
        if listed.id in chosen:
            order = store.get_order(listed.id) or listed
            order.topic, order.url = topics[order.id], listed.url
            store.save_order(order)
            orders.append(order)
    return orders


if __name__ == "__main__":
    print("failed:", download(sync(Store(DB), load_catalogue(latest_raw()), LABELS / "scope.csv"), DATA / "pdf"))
