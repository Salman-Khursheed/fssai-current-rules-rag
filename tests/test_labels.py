import csv
from collections import Counter
from datetime import date

import pytest

from fssai_rules.labels import choose_sample, finish, gold_links, next_to_label, read_rows, targets_for

from .conftest import make_order

TOPICS = ("claims", "labelling", "imports", "licensing")


def many(per_topic=30):
    return [make_order(f"{t}-{i:02}", f"{t} {i}", date(2020, 1, 1 + i % 28), topic=t, text="text") for t in TOPICS for i in range(per_topic)]


def test_sample_is_balanced_repeatable_and_leaves_out_what_it_is_told():
    orders = many()
    chosen = choose_sample(orders, exclude={"claims-00"})
    assert len(chosen) == 60 and Counter(i.split("-")[0] for i in chosen) == dict.fromkeys(TOPICS, 15)
    assert "claims-00" not in chosen
    assert choose_sample(list(reversed(orders)), exclude={"claims-00"}) == chosen


def test_a_small_topic_is_topped_up_from_the_others():
    orders = [o for o in many() if o.topic != "claims" or o.id < "claims-05"]
    counts = Counter(i.split("-")[0] for i in choose_sample(orders, exclude=set()))
    assert counts["claims"] == 5 and sum(counts.values()) == 60


def test_orders_without_text_are_not_chosen():
    orders = many()
    orders[0].text = ""
    assert orders[0].id not in choose_sample(orders, exclude=set(), size=119)


def test_finishing_an_order_moves_on(tmp_path):
    path = tmp_path / "gold.csv"
    assert next_to_label(["a", "b"], path) == "a"
    finish(path, "a", [])
    assert read_rows(path)[0]["relation"] == "none"
    assert next_to_label(["a", "b"], path) == "b"
    finish(path, "b", [dict(relation="withdraws", target_id="x", target_type="order", scope="whole", quote="हटाया")])
    assert next_to_label(["a", "b"], path) is None
    assert read_rows(path)[1]["quote"] == "हटाया"


def test_an_order_cannot_be_finished_twice(tmp_path):
    finish(tmp_path / "g.csv", "a", [])
    with pytest.raises(ValueError):
        finish(tmp_path / "g.csv", "a", [])


@pytest.mark.parametrize("bad", [dict(relation="cancels"), dict(scope="half"), dict(quote=" "), dict(target_type="book")])
def test_bad_labels_are_refused(tmp_path, bad):
    row = {**dict(relation="withdraws", target_id="x", target_type="order", scope="whole", quote="q"), **bad}
    with pytest.raises(ValueError):
        finish(tmp_path / "g.csv", "a", [row])
    assert not (tmp_path / "g.csv").exists()


def test_scoring_uses_only_labels_with_a_known_target(tmp_path):
    path = tmp_path / "g.csv"
    row = dict(relation="withdraws", target_type="order", scope="whole", quote="q")
    finish(path, "a", [{**row, "target_id": "x"}, {**row, "target_id": ""}])
    finish(path, "b", [])
    assert [(l.source_id, l.relation, l.target_id) for l in gold_links(path)] == [("a", "withdraws", "x")]


def test_targets_are_not_the_order_itself_or_later_ones():
    orders = [make_order("old", "Old", date(2019, 1, 1)), make_order("me", "Me", date(2020, 1, 1)),
              make_order("later", "Later", date(2021, 1, 1)), make_order("undated", "U", None)]
    assert [o.id for o in targets_for(orders[1], orders)] == ["old", "undated"]
