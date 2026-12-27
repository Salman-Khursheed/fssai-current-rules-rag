from datetime import date
from types import SimpleNamespace

import pytest

from fssai_rules import extract as ex
from fssai_rules.extract import extract, parse_date, prepare_text, run
from fssai_rules.llm import LimitReached, LLMError
from fssai_rules.models import Order
from fssai_rules.store import Store

ORDER = Order(id="o1", title="Order", listed_date=date(2021, 7, 16), url="u", topic="claims", text="body")


def link_with(**changes):
    link = dict(relation="withdraws", target_type="order", target_date="14th July, 2022", target_file_no="RCD/1",
                target_subject="ORS", scope="whole", quote="stands withdrawn", effective_date="", until_date="")
    return {"own_date": "14.10.2025", "own_file_no": "RCD/2", "subject": "ORS", "valid_until": "",
            "links": [{**link, **changes}]}


@pytest.fixture
def fake_llm(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "CACHE", tmp_path / "cache")
    fake = SimpleNamespace(name="fake", model="m", reply=link_with(), prompts=[], errors=[])

    def call(system, prompt, schema):
        fake.prompts.append(prompt)
        if fake.errors:
            error = fake.errors.pop(0)
            if error:
                raise error
        return fake.reply, {}

    fake.call = call
    fake.returns = lambda reply: setattr(fake, "reply", reply)
    return fake


@pytest.mark.parametrize("raw, expected", [
    ("14th July, 2022", date(2022, 7, 14)), ("07.01.2020", date(2020, 1, 7)), ("3 February, 2022", date(2022, 2, 3)),
    ("02 Jan. 2018", date(2018, 1, 2)), ("2022-07-14", date(2022, 7, 14)), ("1/7/2023", date(2023, 7, 1)),
    ("July 14, 2022", date(2022, 7, 14)), ("09th Sept. 2016", date(2016, 9, 9)),
    ("()7.()1.2020", None), ("0804.2022", None), ("31.02.2020", None), ("July 2022", None), ("", None),
])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_long_orders_keep_late_change_wording():
    text = "Cover letter. " + "x" * 50_000 + "\n\nThis supersedes the order dated 07.01.2020.\n\n"
    out = prepare_text(text)
    assert "supersedes the order dated 07.01.2020" in out
    assert len(out) < 20_000


def test_late_wording_keeps_the_lines_around_it():
    text = "a\n" * 10_000 + "Reference: order dated 01.02.2019\nand the\nsame stands withdrawn\nfrom 05.05.2020\n"
    out = prepare_text(text)
    assert "order dated 01.02.2019" in out and "from 05.05.2020" in out


def test_a_long_annex_full_of_change_words_stays_within_the_limit():
    assert len(prepare_text("The Amendment Regulations amend this.\n" * 5_000)) < 20_000


def test_extract_reads_dates_and_keeps_the_printed_form(fake_llm):
    result = extract(ORDER, fake_llm)
    assert result.own_date == date(2025, 10, 14)
    link = result.links[0]
    assert (link.source_id, link.target_date, link.target_date_raw) == ("o1", date(2022, 7, 14), "14th July, 2022")
    assert link.state == "needs_review" and link.target_id is None


def test_invalid_date_from_llm_becomes_none(fake_llm):
    fake_llm.returns(link_with(target_date="()7.()1.2020"))
    link = extract(ORDER, fake_llm).links[0]
    assert link.target_date is None
    assert link.target_date_raw == "()7.()1.2020"


def orders_in(tmp_path, n):
    store = Store(tmp_path / "t.db")
    for i in range(n):
        store.save_order(Order(id=f"o{i}", title=f"T{i}", listed_date=None, url="u", topic="claims", text=f"body {i}"))
    return store


def test_run_saves_links_and_order_details(tmp_path, fake_llm):
    store = orders_in(tmp_path, 1)
    assert run(store, fake_llm, store.orders()) == []
    assert store.get_order("o0").file_no == "RCD/2"
    assert store.get_order("o0").own_date == date(2025, 10, 14)
    assert len(store.links()) == 1


def test_run_skips_one_bad_reply_but_stops_after_three(tmp_path, fake_llm):
    store = orders_in(tmp_path, 6)
    fake_llm.errors = [LLMError("x"), None]
    assert run(store, fake_llm, store.orders()) == ["o0"]
    fake_llm.errors = [LLMError("x")] * 9
    before = len(fake_llm.prompts)
    with pytest.raises(LLMError):
        run(orders_in(tmp_path / "b", 6), SimpleNamespace(name="other", model="m", call=fake_llm.call), store.orders())
    assert len(fake_llm.prompts) - before == 3


def test_run_stops_at_the_plan_limit_and_keeps_finished_work(tmp_path, fake_llm):
    store = orders_in(tmp_path, 3)
    fake_llm.errors = [None, LimitReached("limit")]
    with pytest.raises(LimitReached):
        run(store, fake_llm, store.orders())
    assert [l.source_id for l in store.links()] == ["o0"]


def test_each_batch_moves_on_to_new_orders(tmp_path, fake_llm):
    store = orders_in(tmp_path, 5)
    for expected in (2, 4, 5):
        try:
            run(store, ex.Batch(fake_llm, 2), store.orders())
        except LimitReached:
            pass
        assert len(store.links()) == expected
    assert len(fake_llm.prompts) == 5
