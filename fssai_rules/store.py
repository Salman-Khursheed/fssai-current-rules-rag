"""Save orders and links in one SQLite file."""
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .models import Link, Order

ORDER_DATES = ("listed_date", "own_date", "valid_until")
LINK_DATES = ("target_date", "effective_date", "until_date")


def _dump(record) -> str:
    return json.dumps(asdict(record), ensure_ascii=False, default=date.isoformat)


def _load(cls, body: str, date_fields):
    values = json.loads(body)
    for name in date_fields:
        values[name] = date.fromisoformat(values[name]) if values[name] else None
    if "candidates" in values:
        values["candidates"] = tuple(values["candidates"])
    return cls(**values)


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS links (source_id TEXT NOT NULL, body TEXT NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.path)

    def save_order(self, order: Order) -> None:
        with closing(self._connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO orders VALUES (?, ?)", (order.id, _dump(order)))

    def get_order(self, order_id: str) -> Order | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT body FROM orders WHERE id = ?", (order_id,)).fetchone()
        return _load(Order, row[0], ORDER_DATES) if row else None

    def orders(self) -> list[Order]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT body FROM orders ORDER BY id").fetchall()
        return [_load(Order, body, ORDER_DATES) for (body,) in rows]

    def remove_order(self, order_id: str) -> None:
        """Forget an order and the links read from it."""
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM orders WHERE id = ?", (order_id,))
            db.execute("DELETE FROM links WHERE source_id = ?", (order_id,))

    def replace_links(self, source_id: str, links: list[Link]) -> None:
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM links WHERE source_id = ?", (source_id,))
            db.executemany("INSERT INTO links VALUES (?, ?)", [(source_id, _dump(l)) for l in links])

    def links(self) -> list[Link]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT body FROM links ORDER BY rowid").fetchall()
        return [_load(Link, body, LINK_DATES) for (body,) in rows]
