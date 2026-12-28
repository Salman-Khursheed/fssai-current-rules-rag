from types import SimpleNamespace

import pytest

from fssai_rules import answer as module
from fssai_rules.answer import SYSTEM, answer, build_context, shown_orders
from fssai_rules.search import Index

from .conftest import ORS_APRIL_2022, ORS_CLARIFICATION, ORS_FEB_2024, ORS_JULY_2022, ORS_WITHDRAWAL, WITHDRAWN, word_embed


@pytest.fixture
def small_index_without_withdrawal(ors_orders):
    return Index([o for o in ors_orders if o.id in (ORS_JULY_2022, ORS_FEB_2024)], embed=word_embed)


@pytest.fixture
def fake_llm(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "CACHE", tmp_path)
    base = dict(answered=True, answer="No.", current=[], not_current=[], citations=[ORS_CLARIFICATION], words="")
    fake = SimpleNamespace(name="fake", model="m", calls=0, reply=base, seen=None)

    def call(system, prompt, schema):
        fake.calls += 1
        fake.seen = (system, prompt)
        return fake.reply, {}

    fake.call = call
    fake.returns = lambda **changes: setattr(fake, "reply", {**base, **changes})
    return fake


def test_timeline_adds_the_withdrawal(small_index_without_withdrawal, tl):
    context = build_context("C", "ORS brand name", small_index_without_withdrawal, tl)
    assert ORS_WITHDRAWAL in context and "withdrawn_or_replaced" in context and WITHDRAWN in context
    assert ORS_WITHDRAWAL not in build_context("B", "ORS brand name", small_index_without_withdrawal, tl)


def test_a_and_b_do_not_see_status(index, tl):
    for system in "AB":
        context = build_context(system, "ORS", index, tl)
        assert "withdrawn_or_replaced" not in context and "status" not in context.lower()


def test_a_keeps_only_the_three_newest_orders(index, tl):
    assert shown_orders("A", "ORS brand name", index, tl) == [ORS_CLARIFICATION, ORS_WITHDRAWAL, ORS_FEB_2024]


def test_b_sees_dates(index, tl):
    context = build_context("B", "ORS brand name", index, tl)
    assert "2022-07-14" in context and "2025-10-14" in context


def test_c_adds_at_most_six_related_orders(index, tl):
    assert len(shown_orders("C", "tea grade", index, tl)) <= len({c.order_id for c in index.search("tea grade")}) + 6


def test_unknown_system_is_refused(index, tl):
    with pytest.raises(ValueError):
        build_context("D", "ORS", index, tl)


def test_unseen_citation_is_removed_and_answer_declined(fake_llm, index, tl):
    fake_llm.returns(citations=["not-shown"])
    result = answer("C", "ORS?", index, tl, fake_llm)
    assert result.answered is False and result.citations == [] and result.answer != "No."


def test_unseen_ids_are_removed_but_a_supported_answer_stays(fake_llm, index, tl):
    fake_llm.returns(citations=["not-shown", ORS_WITHDRAWAL], current=["made-up", ORS_APRIL_2022], not_current=[ORS_JULY_2022, "x"])
    result = answer("C", "ORS?", index, tl, fake_llm)
    assert result.answered and result.citations == [ORS_WITHDRAWAL]
    assert result.current == [ORS_APRIL_2022] and result.not_current == [ORS_JULY_2022]


def test_empty_question_makes_no_call(fake_llm, index, tl):
    assert answer("C", "  ", index, tl, fake_llm).answered is False
    assert fake_llm.calls == 0


def test_every_system_gets_the_same_instructions(fake_llm, index, tl):
    for system in "ABC":
        answer(system, "ORS?", index, tl, fake_llm)
        assert fake_llm.seen[0] == SYSTEM
    assert "timeline" not in SYSTEM.lower() and "status" not in SYSTEM.lower()


def test_every_system_sees_the_start_of_an_order_and_later_matches(ors_orders):
    import copy

    from fssai_rules.timeline import Timeline

    order = copy.copy(ors_orders[0])
    order.text = "Turnover limits. " + "filler " * 300 + "The limit is 1.5 crore. " + "filler " * 700 + "zebra rule. " + "filler " * 300
    index = Index([order], embed=word_embed)
    timeline = Timeline([order], [], ors_orders[0].best_date)
    for system in "ABC":
        context = build_context(system, "zebra", index, timeline)
        assert "Turnover limits" in context and "1.5 crore" in context and "zebra rule" in context
        assert context.count("Turnover limits") == 1


def test_every_system_searches_with_the_same_extra_words(fake_llm, index, tl):
    fake_llm.returns(words="tea grade")
    for system in "ABC":
        answer(system, "ORS?", index, tl, fake_llm)
        assert "Order id: tea" in fake_llm.seen[1] or system == "A"
    assert fake_llm.calls == 4  # one search call, reused by all three, then one answer each


def test_the_page_lists_an_order_found_only_by_the_extra_words(fake_llm, ors_orders, tl, monkeypatch):
    from fssai_rules.present import describe

    monkeypatch.setattr(Index, "search", lambda self, query, k=8, also="": [c for c in self.chunks if c.order_id == ORS_APRIL_2022] if also else [])
    fake_llm.returns(words="label", citations=[ORS_APRIL_2022])
    index = Index(ors_orders, embed=word_embed)
    assert ORS_APRIL_2022 in [o["id"] for o in describe("sachet?", index, tl, fake_llm)["orders"]]
