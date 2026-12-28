from datetime import date

import pytest

from fssai_rules.timeline import related, status

from .conftest import (ORS_APRIL_2022, ORS_CLARIFICATION, ORS_FEB_2024, ORS_JULY_2022, ORS_WITHDRAWAL, make_link, make_order)

TODAY = date(2026, 12, 27)


def pair(relation, state="verified", **changes):
    """Order `new` (1 Mar 2023) changing order `old` (1 Jan 2020)."""
    orders = [make_order("old", "Old", date(2020, 1, 1)), make_order("new", "New", date(2023, 3, 1))]
    return orders, [make_link("new", relation, target_id="old", state=state, **changes)]


def test_ors(ors_orders, ors_links):
    s = lambda i, d=TODAY: status(i, ors_orders, ors_links, d).status
    assert s(ORS_APRIL_2022) == "no_later_change_found"
    assert s(ORS_JULY_2022) == "withdrawn_or_replaced"
    assert s(ORS_FEB_2024) == "withdrawn_or_replaced"
    assert s(ORS_WITHDRAWAL) == "no_later_change_found"
    assert s(ORS_JULY_2022, date(2025, 10, 13)) == "no_later_change_found"


def test_the_reason_is_the_link_that_proves_it(ors_orders, ors_links):
    assert [l.source_id for l in status(ORS_JULY_2022, ors_orders, ors_links, TODAY).reasons] == [ORS_WITHDRAWAL]


@pytest.mark.parametrize("relation, scope, expected", [
    ("withdraws", "whole", "withdrawn_or_replaced"), ("replaces", "whole", "withdrawn_or_replaced"),
    ("withdraws", "part", "partly_changed"), ("replaces", "part", "partly_changed"), ("amends", "whole", "partly_changed"),
    ("clarifies", "whole", "no_later_change_found"), ("confirms", "whole", "no_later_change_found"),
])
def test_relations(relation, scope, expected):
    assert status("old", *pair(relation, scope=scope), TODAY).status == expected


def test_a_change_counts_from_its_effective_date():
    orders, links = pair("replaces", effective_date=date(2023, 7, 1))
    assert status("old", orders, links, date(2023, 6, 30)).status == "no_later_change_found"
    assert status("old", orders, links, date(2023, 7, 1)).status == "withdrawn_or_replaced"


def test_pause_ends():
    paused = pair("pauses", until_date=date(2023, 6, 30))
    assert status("old", *paused, date(2023, 6, 30)).status == "paused"
    assert status("old", *paused, date(2023, 7, 1)).status == "no_later_change_found"
    assert status("old", *pair("pauses"), TODAY).status == "paused"


def test_a_pause_can_be_extended_by_a_later_order():
    orders, links = pair("pauses", until_date=date(2023, 6, 30))
    orders.append(make_order("later", "Later", date(2023, 6, 1)))
    links.append(make_link("later", "extends", target_id="new", state="verified", until_date=date(2023, 12, 31)))
    assert status("old", orders, links, date(2023, 9, 1)).status == "paused"
    assert status("old", orders, links, date(2024, 1, 1)).status == "no_later_change_found"


def test_expiry_and_extension():
    orders, links = pair("extends", until_date=date(2024, 12, 31))
    orders[0].valid_until = date(2023, 12, 31)
    assert status("old", orders, [], date(2023, 12, 31)).status == "no_later_change_found"
    assert status("old", orders, [], date(2024, 1, 1)).status == "expired"
    assert status("old", orders, links, date(2024, 1, 1)).status == "partly_changed"
    assert status("old", orders, links, date(2025, 1, 1)).status == "expired"


def test_an_open_ended_extension_does_not_expire():
    orders, links = pair("extends")
    orders[0].valid_until = date(2023, 12, 31)
    assert status("old", orders, links, TODAY).status == "partly_changed"


def test_withdrawal_that_was_itself_withdrawn_is_uncertain():
    orders, links = pair("withdraws")
    orders.append(make_order("third", "Third", date(2024, 1, 1)))
    links.append(make_link("third", target_id="new", state="verified"))
    assert status("old", orders, links, TODAY).status == "uncertain"
    assert status("old", orders, links, date(2023, 6, 1)).status == "withdrawn_or_replaced"


def test_a_second_sound_withdrawal_settles_it():
    orders, links = pair("withdraws")
    orders += [make_order("third", "Third", date(2024, 1, 1)), make_order("fourth", "Fourth", date(2024, 2, 1))]
    links += [make_link("third", target_id="new", state="verified"), make_link("fourth", target_id="old", state="verified")]
    assert status("old", orders, links, TODAY).status == "withdrawn_or_replaced"


def test_loop_is_uncertain_and_returns():
    orders = [make_order("a", "A", date(2023, 1, 1)), make_order("b", "B", date(2023, 1, 1))]
    links = [make_link("a", target_id="b", state="verified"), make_link("b", target_id="a", state="verified")]
    assert status("a", orders, links, TODAY).status == "uncertain"


def test_a_chain_of_replacements_leaves_every_old_version_dead():
    orders = [make_order(x, x, date(2020 + i, 1, 1)) for i, x in enumerate("abc")]
    links = [make_link("b", "replaces", target_id="a", state="verified"), make_link("c", "replaces", target_id="b", state="verified")]
    assert [status(x, orders, links, TODAY).status for x in "abc"] == ["withdrawn_or_replaced"] * 2 + ["no_later_change_found"]


def test_unsettled_links_make_possible_targets_uncertain():
    orders, _ = pair("withdraws")
    maybe = make_link("new", state="needs_review", candidates=("old", "other"))
    assert status("old", orders, [maybe], TODAY).status == "uncertain"
    harmless = make_link("new", "clarifies", state="needs_review", candidates=("old",))
    assert status("old", orders, [harmless], TODAY).status == "no_later_change_found"


def test_order_without_a_date_is_uncertain():
    assert status("x", [make_order("x", "X", None)], [], TODAY).status == "uncertain"


def test_related_orders_put_changes_first_and_respect_the_limit(ors_links):
    found = related(ORS_JULY_2022, ors_links)
    assert found[0] == ORS_WITHDRAWAL
    assert set(found) == {ORS_WITHDRAWAL, ORS_FEB_2024, ORS_CLARIFICATION}
    assert ORS_JULY_2022 not in found
    assert related(ORS_JULY_2022, ors_links, hops=1) == [ORS_WITHDRAWAL]
    assert len(related(ORS_JULY_2022, ors_links, limit=2)) == 2


def test_an_order_whose_deadline_was_moved_counts_as_changed():
    orders, links = pair("extends", until_date=date(2024, 12, 31))
    found = status("old", orders, links, TODAY)
    assert found.status == "partly_changed" and found.reasons == links


def test_a_change_made_by_a_cancelled_order_no_longer_counts():
    orders = [make_order("old", "Old", date(2022, 4, 8)), make_order("change", "Change", date(2022, 7, 14)),
              make_order("end", "End", date(2025, 10, 14))]
    links = [make_link("change", relation="amends", target_id="old", state="verified"),
             make_link("end", relation="withdraws", target_id="change", state="verified")]
    assert status("old", orders, links, TODAY).status == "uncertain"
    confirmed = links + [make_link("end", relation="confirms", target_id="old", state="verified")]
    assert status("old", orders, confirmed, TODAY).status == "no_later_change_found"
    other = links + [make_link("end", relation="amends", target_id="old", state="verified")]
    result = status("old", orders, other, TODAY)
    assert result.status == "partly_changed" and [l.source_id for l in result.reasons] == ["end"]


@pytest.mark.parametrize("relation", ["extends", "clarifies"])
def test_an_order_that_only_serves_a_dead_one_is_uncertain(relation):
    orders = [make_order("old", "Old", date(2020, 2, 1)), make_order("helper", "Helper", date(2020, 7, 1)),
              make_order("end", "End", date(2023, 11, 8))]
    helps = make_link("helper", relation, target_id="old", state="verified")
    ends = make_link("end", "withdraws", target_id="old", state="verified")
    result = status("helper", orders, [helps, ends], TODAY)
    assert result.status == "uncertain" and [l.source_id for l in result.reasons] == ["end"]
    assert status("helper", orders, [helps, ends], date(2021, 1, 1)).status == "no_later_change_found"
    itself = make_link("helper", "withdraws", target_id="old", state="verified")
    assert status("helper", orders, [helps, itself], TODAY).status == "no_later_change_found"
    orders.append(make_order("alive", "Alive", date(2020, 1, 1)))
    other = make_link("helper", "clarifies", target_id="alive", state="verified")
    assert status("helper", orders, [helps, ends, other], TODAY).status == "no_later_change_found"


def test_an_order_that_only_serves_an_uncertain_one_is_uncertain_too():
    orders = [make_order("old", "Old", date(2020, 2, 1)), make_order("helper", "Helper", date(2020, 7, 1)),
              make_order("new", "New", date(2020, 9, 25)), make_order("end", "End", date(2023, 11, 8))]
    links = [make_link("helper", "extends", target_id="old", state="verified"),
             make_link("new", "replaces", target_id="old", state="verified"),
             make_link("end", "withdraws", target_id="new", state="verified")]
    assert status("old", orders, links, TODAY).status == "uncertain"
    result = status("helper", orders, links, TODAY)
    assert result.status == "uncertain" and [l.source_id for l in result.reasons] == ["new"]


def test_an_extension_of_an_extension_follows_the_first_order():
    orders = [make_order(i, i, date(2020, n, 1)) for n, i in enumerate(("old", "first", "second", "end"), 1)]
    links = [make_link("first", "extends", target_id="old", state="verified"),
             make_link("second", "extends", target_id="first", state="verified"),
             make_link("end", "withdraws", target_id="old", state="verified")]
    result = status("second", orders, links, TODAY)
    assert result.status == "uncertain" and [l.source_id for l in result.reasons] == ["end"]


def test_orders_that_explain_each_other_do_not_loop():
    orders = [make_order("a", "A", date(2020, 1, 1)), make_order("b", "B", date(2020, 2, 1))]
    links = [make_link("a", "clarifies", target_id="b", state="verified"), make_link("b", "clarifies", target_id="a", state="verified")]
    assert status("a", orders, links, TODAY).status == "no_later_change_found"
