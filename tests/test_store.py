from datetime import date

from fssai_rules.models import Link, Order
from fssai_rules.store import Store


def make_link(**changes):
    values = dict(
        source_id="x", relation="withdraws", target_type="order", target_id="y",
        target_date=date(2022, 7, 14), target_file_no="RCD/1", target_subject="ORS",
        scope="whole", quote="stand withdrawn", effective_date=None, until_date=None,
        state="verified", target_date_raw="14.07.2022", candidates=("y", "z"),
    )
    return Link(**{**values, **changes})


def test_order_round_trip_keeps_unknown_date(tmp_path):
    s = Store(tmp_path / "t.db")
    s.save_order(Order(id="x", title="आदेश", listed_date=None, url="u", topic="claims"))
    assert s.get_order("x").listed_date is None
    assert s.get_order("x").title == "आदेश"


def test_saving_an_order_again_updates_it(tmp_path):
    s = Store(tmp_path / "t.db")
    s.save_order(Order(id="x", title="a", listed_date=date(2024, 1, 2), url="u", topic="claims"))
    s.save_order(Order(id="x", title="a", listed_date=date(2024, 1, 2), url="u", topic="claims", text="body"))
    assert [o.text for o in s.orders()] == ["body"]
    assert s.orders()[0].listed_date == date(2024, 1, 2)


def test_unknown_order_is_none(tmp_path):
    assert Store(tmp_path / "t.db").get_order("missing") is None


def test_link_round_trip(tmp_path):
    s = Store(tmp_path / "t.db")
    s.replace_links("x", [make_link()])
    assert s.links() == [make_link()]


def test_replace_links_does_not_duplicate_or_touch_other_orders(tmp_path):
    s = Store(tmp_path / "t.db")
    s.replace_links("other", [make_link(source_id="other")])
    s.replace_links("x", [make_link()])
    s.replace_links("x", [make_link()])
    assert sorted(l.source_id for l in s.links()) == ["other", "x"]
