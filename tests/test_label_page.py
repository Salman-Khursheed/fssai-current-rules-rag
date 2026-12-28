"""The labelling page must never turn a half-entered link into "changes nothing"."""
import pytest
from streamlit.testing.v1 import AppTest

import fssai_rules.config as config
from fssai_rules.config import DATA, DB, LABELS

pytestmark = pytest.mark.skipif(not DB.exists() or not (DATA / "pdf").exists(), reason="needs the local orders")


@pytest.fixture
def page(tmp_path, monkeypatch):
    for name in ("gold_sample.csv", "regulations.csv", "scope.csv", "url_fixes.csv"):
        (tmp_path / name).write_bytes((LABELS / name).read_bytes())
    monkeypatch.setattr(config, "LABELS", tmp_path)
    app = AppTest.from_file("../label_page.py", default_timeout=90).run()
    assert not app.exception
    return app, tmp_path / "gold_links.csv"


def button(app, start):
    return next(b for b in app.button if b.label.startswith(start))


def test_a_half_entered_link_blocks_finishing(page):
    app, saved = page
    app.selectbox[0].select_index(0)
    app.text_area[0].input("typed but never added")
    button(app, "Finish").click().run()
    assert not saved.exists()
    assert "Add this link" in app.error[0].value


def test_changing_nothing_must_be_confirmed(page):
    app, saved = page
    button(app, "Finish").click().run()
    assert not saved.exists() and app.error
    app.checkbox[0].check()
    button(app, "Finish").click().run()
    assert ",none," in saved.read_text(encoding="utf-8-sig")


def test_an_added_link_is_saved_and_the_form_is_cleared(page):
    app, saved = page
    app.selectbox[0].select_index(0)
    app.selectbox[1].select_index(8)
    app.text_area[0].input("the sentence")
    button(app, "Add this link").click().run()
    assert app.text_area[0].value == "" and app.selectbox[0].value is None
    button(app, "Finish").click().run()
    assert "withdraws" in saved.read_text(encoding="utf-8-sig")
