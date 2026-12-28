import csv
from urllib.error import HTTPError

import pytest

from fssai_rules import fetch
from fssai_rules.models import Order


def order(oid):
    return Order(id=oid, title="t", listed_date=None, url=f"https://example.test/{oid}.pdf", topic="claims")


@pytest.fixture
def site(monkeypatch):
    pages, asked = {}, []

    def get(url):
        asked.append(url)
        result = pages[url]
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(fetch, "_get", get)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    return pages, asked


def test_saves_pdfs_rejects_web_pages_and_logs_failures(site, tmp_path):
    pages, _ = site
    pages.update({order("ok").url: b"%PDF-1.4 x", order("html").url: b"<html>", order("gone").url: OSError("404")})
    assert fetch.download([order("ok"), order("html"), order("gone")], tmp_path / "pdf") == ["html", "gone"]
    assert [p.name for p in (tmp_path / "pdf").iterdir()] == ["ok.pdf"]
    rows = list(csv.DictReader((tmp_path / "failed.csv").open(encoding="utf-8")))
    assert [r["id"] for r in rows] == ["html", "gone"]


def test_files_already_saved_are_not_asked_for_again(site, tmp_path):
    pages, asked = site
    pages[order("ok").url] = b"%PDF-1.4 x"
    fetch.download([order("ok")], tmp_path / "pdf")
    fetch.download([order("ok")], tmp_path / "pdf")
    assert len(asked) == 1


def test_stops_when_the_site_is_down(site, tmp_path):
    pages, asked = site
    orders = [order(str(i)) for i in range(20)]
    pages.update({o.url: OSError("502") for o in orders})
    with pytest.raises(fetch.SiteDown):
        fetch.download(orders, tmp_path / "pdf")
    assert len(asked) == 5


def test_missing_files_do_not_count_as_the_site_being_down(site, tmp_path):
    pages, asked = site
    orders = [order(str(i)) for i in range(8)]
    pages.update({o.url: HTTPError(o.url, 404, "Not Found", None, None) for o in orders})
    assert len(fetch.download(orders, tmp_path / "pdf")) == 8


def test_the_store_follows_the_scope_file(tmp_path):
    from fssai_rules.fetch import sync
    from fssai_rules.models import Order
    from fssai_rules.store import Store

    def order(i, **kw):
        return Order(id=i, title=i, listed_date=None, url="u", **{"topic": "", **kw})

    from .conftest import make_link

    store = Store(tmp_path / "t.db")
    store.save_order(order("kept", text="already read", topic="claims"))
    store.save_order(order("dropped", text="x"))
    store.replace_links("dropped", [make_link("dropped")])
    scope = tmp_path / "scope.csv"
    scope.write_text("id,topic,include\nkept,imports,yes\nadded,claims,yes\ndropped,claims,no\n", encoding="utf-8")
    chosen = sync(store, [order("kept"), order("added"), order("dropped"), order("other")], scope)
    assert [o.id for o in chosen] == ["kept", "added"]
    assert {o.id: (o.topic, o.text) for o in store.orders()} == {"kept": ("imports", "already read"), "added": ("claims", "")}
    assert store.links() == []


def test_a_corrected_link_reaches_an_order_already_stored(tmp_path):
    from fssai_rules.fetch import sync
    from fssai_rules.models import Order
    from fssai_rules.store import Store

    store = Store(tmp_path / "t.db")
    store.save_order(Order(id="a", title="A", listed_date=None, url="broken", topic="", text="read"))
    scope = tmp_path / "scope.csv"
    scope.write_text("id,topic,include\na,claims,yes\n", encoding="utf-8")
    sync(store, [Order(id="a", title="A", listed_date=None, url="good", topic="")], scope)
    assert (store.get_order("a").url, store.get_order("a").text) == ("good", "read")
