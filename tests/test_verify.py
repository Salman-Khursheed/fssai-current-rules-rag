import csv
from datetime import date

import pytest

from fssai_rules.verify import (apply_review, match_target, quote_in_text, repair_date, score_links, write_review)

from .conftest import (ORS_APRIL_2022, ORS_FEB_2024, ORS_JULY_2022, ORS_WITHDRAWAL, WITHDRAWN, make_link, make_order)

REGULATIONS = [{"id": "reg:labelling-2020", "name": "Labelling and Display", "year": "2020"}]


def july_link(**changes):
    values = dict(target_date=date(2022, 7, 14), target_file_no="RCD-15001/6/2021-Regu1atory-FSSA1 [E-14751",
                  target_subject="term ORS along with brand names", quote=WITHDRAWN)
    return make_link(ORS_WITHDRAWAL, **{**values, **changes})


def test_repairs_common_ocr_damage():
    assert repair_date("()7.()1.2020") == date(2020, 1, 7)
    assert repair_date("O7.Ol.2O2O") == date(2020, 1, 7)
    assert repair_date("l4th July, 2022") == date(2022, 7, 14)
    assert repair_date("0804.2022") is None
    assert repair_date("") is None


def test_quote_check():
    assert quote_in_text("stands  withdrawn\nwith effect", "it stands withdrawn with effect from")
    assert quote_in_text("the aforementioned orders stand withdrawn today", "the aforementioncd orders stand withdrawn today")
    assert not quote_in_text("this order cancels everything", "a text about tea labels and coffee")
    assert not quote_in_text("", "anything")


def test_same_file_number_is_separated_by_date(ors_orders):
    link = match_target(july_link(), ors_orders)
    assert (link.target_id, link.state) == (ORS_JULY_2022, "verified")


def test_a_damaged_date_is_repaired_before_matching(ors_orders):
    link = july_link(target_date=None, target_date_raw="()2.02.2024")
    assert match_target(link, ors_orders).target_id == ORS_FEB_2024


def test_listing_date_a_few_days_later_is_enough_with_a_matching_subject(ors_orders):
    ors_orders[1].own_date, ors_orders[1].file_no, ors_orders[1].title = None, "", "Usage of the term ORS with brand names"
    assert match_target(july_link(target_file_no=""), ors_orders).target_id == ORS_JULY_2022


def test_date_alone_is_not_enough():
    text = "The order dated 01.02.2020 is withdrawn."
    orders = [make_order("tea", "Labelling of tea", date(2020, 2, 1)), make_order("nuts", "Import of nuts", date(2020, 2, 1)),
              make_order("new", "Withdrawal", date(2021, 1, 1), text=text)]
    link = match_target(make_link("new", target_date=date(2020, 2, 1), quote=text), orders)
    assert link.state == "needs_review" and link.target_id is None
    assert set(link.candidates) == {"tea", "nuts"}


def test_a_date_with_the_wrong_file_number_is_not_matched(ors_orders):
    link = match_target(july_link(target_file_no="QA/99/Laboratories"), ors_orders)
    assert link.state == "needs_review" and link.candidates == (ORS_JULY_2022,)


def test_made_up_quote_is_rejected(ors_orders):
    assert match_target(july_link(quote="this sentence was never in the order at all"), ors_orders).state == "rejected"


def test_order_cannot_target_itself_or_a_later_order(ors_orders):
    itself = july_link(target_date=date(2025, 10, 14))
    assert match_target(itself, ors_orders).target_id != ORS_WITHDRAWAL
    later = make_link(ORS_APRIL_2022, target_date=date(2022, 7, 14), target_subject="ORS brand names",
                      quote="Misleading advertisement of ORS substitute products must stop.")
    assert match_target(later, ors_orders).state == "needs_review"


def test_any_other_order_wording_goes_to_review_without_guessing(ors_orders):
    link = match_target(july_link(target_date=None, target_file_no=""), ors_orders)
    assert (link.state, link.candidates) == ("needs_review", ())


def test_regulations_and_outside_documents(ors_orders):
    known = july_link(target_type="regulation", target_subject="Food Safety and Standards (Labelling and Display) Regulations, 2020")
    assert match_target(known, ors_orders, REGULATIONS).target_id == "reg:labelling-2020"
    wrong_year = july_link(target_type="regulation", target_date=None, target_subject="Labelling and Display Regulations, 2011")
    assert match_target(wrong_year, ors_orders, REGULATIONS).state == "external"
    assert match_target(july_link(target_type="other"), ors_orders).state == "external"


def test_scores_count_only_verified_links():
    good = make_link("a", target_id="x", state="verified")
    wrong = make_link("a", target_id="y", state="verified")
    unsettled = make_link("b", target_id=None)
    missed = make_link("c", target_id="z", state="verified")
    result = score_links([good, good, wrong, unsettled], [good, missed])
    assert result == {"precision": 0.5, "recall": 0.5, "n_found": 2, "n_gold": 2}


def test_nothing_found_has_no_precision():
    assert score_links([], [make_link("a", target_id="x")])["precision"] is None


def test_review_file_keeps_decisions_and_applies_them(tmp_path, ors_orders):
    path = tmp_path / "review.csv"
    unsettled, blanket = july_link(target_file_no="QA/99", candidates=(ORS_JULY_2022,)), july_link(target_date=None)
    write_review([unsettled, blanket, july_link(state="verified")], ors_orders, path)
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline="")))
    assert len(rows) == 2 and all(r["decision"] == "" for r in rows)
    rows[0]["decision"], rows[1]["decision"] = ORS_JULY_2022, "none"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, rows[0]); out.writeheader(); out.writerows(rows)
    write_review([unsettled, blanket], ors_orders, path)
    settled = apply_review([unsettled, blanket], path)
    assert (settled[0].state, settled[0].target_id) == ("verified", ORS_JULY_2022)
    assert settled[1].state == "rejected"


def test_repeated_entries_are_not_possible_targets(tmp_path):
    from fssai_rules.scope import duplicates

    scope = tmp_path / "scope.csv"
    scope.write_text("id,include,reason\na,yes,\nb,no,duplicate entry\nc,no,staff or portal notice\n", encoding="utf-8")
    assert duplicates(scope) == {"b"}


def test_a_blanket_change_can_be_settled_as_several_orders(tmp_path):
    from dataclasses import replace

    from fssai_rules import verify
    from fssai_rules.models import Link

    link = Link(source_id="s", relation="replaces", target_type="order", target_id="", target_date=None, target_file_no="",
                target_subject="all previous orders", scope="whole", quote="supersedes all previous orders",
                effective_date=None, until_date=None, state="needs_review")
    path = tmp_path / "review.csv"
    path.write_text(f"key,decision\n{verify._key(link)},a; b\n", encoding="utf-8")
    settled = verify.apply_review([link], path)
    assert [(l.target_id, l.state) for l in settled] == [("a", "verified"), ("b", "verified")]


def test_an_added_link_needs_a_sentence_that_is_really_in_the_newer_order(tmp_path):
    from fssai_rules.verify import added_links

    orders = [make_order("new", "Thresholds", date(2026, 3, 13), text="This supersedes all other\nearlier orders on turnover."),
              make_order("old", "Table", date(2012, 2, 5), text="Rs 12 lakh")]
    path = tmp_path / "added_links.csv"
    head = "source_id,relation,target_id,quote\n"
    path.write_text(head + "new,amends,old,This supersedes all other earlier orders on turnover.\n", encoding="utf-8")
    [link] = added_links(path, orders)
    assert (link.source_id, link.relation, link.target_id, link.state) == ("new", "amends", "old", "verified")
    path.write_text(head + "new,amends,old,This cancels everything.\n", encoding="utf-8")
    with pytest.raises(ValueError):
        added_links(path, orders)
    path.write_text(head + "new,amends,typo,This supersedes all other earlier orders on turnover.\n", encoding="utf-8")
    with pytest.raises(ValueError):
        added_links(path, orders)
    assert added_links(tmp_path / "none.csv", orders) == []
