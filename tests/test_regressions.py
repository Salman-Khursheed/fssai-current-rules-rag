from datetime import date

import pandas as pd
import pytest

from fssai_rules.answer import answer
from fssai_rules.evaluate import score
from fssai_rules.search import Index
from fssai_rules.timeline import Timeline
from fssai_rules.verify import _key, added_links, apply_review, match_target, quote_in_text

from .conftest import ORS_WITHDRAWAL, make_link, make_order, word_embed
from .test_answer import fake_llm
from .test_evaluate import QUESTIONS, graded


def test_withdrawn_extension_no_longer_moves_the_deadline():
    old = make_order("old", "Old", date(2020, 1, 1))
    old.valid_until = date(2020, 12, 31)
    extension = make_order("extension", "Extension", date(2020, 12, 1))
    withdrawal = make_order("withdrawal", "Withdrawal", date(2021, 2, 1))
    links = [
        make_link("extension", "extends", target_id="old", until_date=date(2021, 12, 31), state="verified"),
        make_link("withdrawal", target_id="extension", state="verified"),
    ]
    timeline = Timeline([old, extension, withdrawal], links, date(2021, 3, 1))
    assert timeline.status("old").status == "expired"


def test_future_order_cannot_change_historical_status_or_expand_retrieval():
    old = make_order("old", "Old", date(2020, 1, 1))
    future = make_order("future", "Future", date(2021, 1, 1))
    link = make_link("future", target_id="old", state="verified", effective_date=date(2020, 2, 1))
    timeline = Timeline([old, future], [link], date(2020, 6, 1))
    assert timeline.status("old").status == "no_later_change_found"
    assert timeline.related("old") == []


def test_quote_requires_the_full_passage():
    assert not quote_in_text("The order stands withdrawn with immediate effect.", "withdrawn")
    assert not quote_in_text("withdrawn", "unwithdrawn")


def test_added_relationship_cannot_target_its_source(tmp_path):
    order = make_order("old", "Old", date(2020, 1, 1), text="This order stands withdrawn.")
    path = tmp_path / "added.csv"
    path.write_text("source_id,relation,target_id,quote\nold,withdraws,old,This order stands withdrawn.\n")
    with pytest.raises(ValueError, match="old -> old"):
        added_links(path, [order])


def test_review_rejects_a_target_issued_after_the_source(tmp_path):
    source = make_order("source", "Source", date(2020, 1, 1))
    future = make_order("future", "Future", date(2021, 1, 1))
    link = make_link("source")
    path = tmp_path / "review.csv"
    path.write_text(f"key,decision\n{_key(link)},future\n")
    with pytest.raises(ValueError, match="source -> future"):
        apply_review([link], path, [source, future])


def test_matching_does_not_treat_a_title_reference_as_the_own_date():
    when = date(2020, 1, 1)
    old = make_order("old", "Tea order", when, own=when, file_no="TEA/12")
    newer = make_order("newer", "Update to order dated 01.01.2020", date(2021, 1, 1),
                       own=date(2021, 1, 1), file_no="TEA/12")
    source = make_order("source", "Withdrawal", date(2022, 1, 1), text="The tea order stands withdrawn.")
    link = make_link("source", target_date=when, target_file_no="TEA/12", quote=source.text)
    result = match_target(link, [old, newer, source])
    assert (result.state, result.target_id) == ("verified", "old")


def test_empty_index_needs_no_embedding():
    def unexpected(*args):
        pytest.fail("empty index should not embed")

    assert Index([], embed=unexpected).search("tea") == []


def test_empty_index_needs_no_provider(fake_llm, tl):
    assert not answer("C", "tea", Index([], embed=word_embed), tl, fake_llm).answered
    assert fake_llm.calls == 0


def test_duplicate_search_expansion_is_ranked_once(monkeypatch, index):
    calls = []
    monkeypatch.setattr(index, "_rank", lambda query: calls.append(query) or [[0]])
    index.search(" ORS ", also="ors")
    assert calls == ["ORS"]


def test_inline_citation_must_be_in_the_verified_list(fake_llm, index, tl):
    fake_llm.returns(answer="The rule applies [2099-01-01-abcdef].", citations=[ORS_WITHDRAWAL])
    assert not answer("C", "ORS?", index, tl, fake_llm).answered


def test_duplicate_grade_rows_are_rejected():
    sheet, key = graded()
    with pytest.raises(ValueError, match="duplicate"):
        score(pd.concat([sheet, sheet.iloc[:1]]), key, QUESTIONS)


def test_incomplete_system_coverage_is_rejected():
    sheet, key = graded()
    with pytest.raises(ValueError, match="question/system"):
        score(sheet.iloc[1:], key.iloc[1:], QUESTIONS)


def test_two_orders_of_the_same_day_are_left_for_review():
    """Similar file numbers, one date printed in the order and the other only in its title."""
    procedure = make_order("procedure", "Procedure dated 02nd May 2022 to review audit reports", date(2022, 5, 3),
                           own=date(2022, 5, 2), file_no="RCD-18/l/2021-Regulatory-FSSAl")
    unread = make_order("unread", "Order dated 02nd May 2022 related to Risk-Based Inspection System", date(2022, 5, 2))
    source = make_order("source", "Addition of food products", date(2024, 11, 29), text="The inspection policy is amended.")
    link = make_link("source", "amends", target_date=date(2022, 5, 2), target_file_no="RCD-02001/9/2021-Regulatory-FSSAI",
                     target_subject="Risk Based Inspection policy", quote=source.text)
    result = match_target(link, [procedure, unread, source])
    assert result.state == "needs_review"
    assert set(result.candidates) == {"procedure", "unread"}


def test_title_date_counts_when_the_printed_date_is_a_few_days_away():
    old = make_order("old", "Extension of timeline dated 27th December 2018 for frozen dessert", date(2018, 12, 27),
                     own=date(2018, 12, 21), file_no="REG/SP-M&MP/FSSAl-2018")
    source = make_order("source", "Extension", date(2019, 6, 29), text="The timeline for frozen dessert is extended further.")
    link = make_link("source", "extends", target_date=date(2018, 12, 27), target_file_no="REG/SP-M&MP/FSSAl-2018",
                     quote=source.text)
    result = match_target(link, [old, source])
    assert (result.state, result.target_id) == ("verified", "old")
