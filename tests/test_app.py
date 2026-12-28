from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def page(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()


def everything(page):
    return "\n".join(str(e.value) for kind in ("title", "caption", "markdown", "info", "warning") for e in getattr(page, kind))


def test_loads_without_a_key_and_says_what_it_is(page):
    assert not page.exception
    assert "Information only, not legal advice" in everything(page)
    assert "2026-12-27" in everything(page)


def test_without_a_key_only_saved_questions_are_offered(page):
    assert len(page.selectbox) == 1 and len(page.text_area) == 0


def test_shows_the_answer_the_status_and_the_proof(page):
    text = everything(page)
    assert "stands withdrawn" in text
    assert "https://www.fssai.gov.in/" in text
    assert "Withdrawn or replaced" in text


def test_every_saved_question_can_be_shown(page):
    for option in page.selectbox[0].options:
        page.selectbox[0].select(option).run()
        assert not page.exception


def test_the_page_never_uses_the_claude_plan():
    assert "ClaudeCode" not in (ROOT / "app.py").read_text(encoding="utf-8")


def test_links_already_encoded_are_not_encoded_again(page):
    assert "%20" in everything(page) and "%25" not in everything(page)


def test_a_listing_date_is_not_shown_as_the_orders_own_date(page):
    page.selectbox[0].select(next(q for q in page.selectbox[0].options if "renew" in q)).run()
    assert "Listed 09 Nov 2023" in everything(page) and "Listed 13 Mar 2026" not in everything(page)
