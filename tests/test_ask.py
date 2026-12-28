from fssai_rules.ask import as_text

RESULT = dict(question="Can I?", answered=True, answer="No [new].", as_of="2026-12-27", orders=[
    dict(id="old", title="Old rule", date="2022-07-14", url="https://x/old.pdf", listing_date_only=False,
         status="withdrawn_or_replaced", reasons=[dict(relation="withdraws", quote="stands withdrawn", url="u", date="2025-10-14")]),
    dict(id="new", title="New rule", date="", url="https://x/new.pdf", listing_date_only=False,
         status="no_later_change_found", reasons=[])])


def test_shows_the_answer_each_status_and_the_proof():
    text = as_text(RESULT)
    assert "No [new]." in text and "not legal advice" in text and "2026-12-27" in text
    assert "old | 2022-07-14 | withdrawn or replaced" in text
    assert '2025-10-14 withdraws it: "stands withdrawn"' in text
    assert "new | date unknown | no later change found" in text and "https://x/new.pdf" in text


def test_says_so_when_the_orders_do_not_settle_it():
    text = as_text(dict(RESULT, answered=False, answer="Nothing on cricket.", orders=[]))
    assert text.startswith("The orders do not settle this question.") and "Nothing on cricket." in text
