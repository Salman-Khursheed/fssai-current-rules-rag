import csv

import pytest

from fssai_rules.config import LABELS

ROWS = [(r["source_id"], r["target_id"]) for r in csv.DictReader((LABELS / "added_links.csv").open(encoding="utf-8", newline=""))]


@pytest.mark.parametrize("new,old", [
    ("2026-03-13-e82bee", "2024-07-16-71b860"), ("2026-03-13-e82bee", "2012-05-23-f59280"),
    ("2026-03-27-d2ace7", "2022-05-02-0170e2"), ("2026-03-27-d2ace7", "2020-03-28-b2e493"),
    ("2024-11-29-ad4227", "2019-11-27-14aec5")])
def test_orders_overtaken_without_being_named_are_linked(new, old):
    assert (new, old) in ROWS
