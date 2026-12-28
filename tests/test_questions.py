import csv
from collections import Counter

import pytest

from fssai_rules.config import LABELS
from fssai_rules.scope import included_ids

ROWS = list(csv.DictReader((LABELS / "questions.csv").open(encoding="utf-8", newline="")))


def test_the_counts_of_each_kind():
    assert Counter((r["type"], r["split"]) for r in ROWS) == {
        ("changed", "build"): 8, ("changed", "final"): 23, ("unchanged", "build"): 6, ("unchanged", "final"): 14,
        ("unanswerable", "build"): 4, ("unanswerable", "final"): 11, ("translated", "build"): 4, ("translated", "final"): 11}
    assert Counter(r["language"] for r in ROWS if r["type"] == "translated") == {"hi": 8, "te": 7}
    assert len({r["id"] for r in ROWS}) == len(ROWS)


def test_orders_exist_and_changed_questions_name_a_dead_one():
    known = set(included_ids(LABELS / "scope.csv"))
    for r in ROWS:
        right, dead = set(r["correct_orders"].split()), set(r["dead_orders"].split())
        assert right | dead <= known, r["id"]
        assert not right & dead, r["id"]
        if r["type"] == "changed":
            assert right and dead, r["id"]
        if r["type"] == "unanswerable":
            assert not right and not dead, r["id"]


def test_a_translation_stays_with_its_original():
    originals = {r["pair_id"]: r for r in ROWS if r["type"] != "translated"}
    for r in ROWS:
        if r["type"] == "translated":
            assert originals[r["pair_id"]]["split"] == r["split"], r["id"]


def test_linked_questions_are_never_split():
    for pair in {r["pair_id"] for r in ROWS}:
        assert len({r["split"] for r in ROWS if r["pair_id"] == pair}) == 1, pair
