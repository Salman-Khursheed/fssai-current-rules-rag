import csv

from fssai_rules.catalogue import parse_catalogue
from fssai_rules.scope import included_ids, load_catalogue, suggest, write_scope

ONE = '[{title:"Labelling of tea",date:"14-10-2025",file:"a.pdf"}]'
BOTH = '[{title:"Labelling of tea",date:"14-10-2025",file:"a.pdf"},{title:"Import of nuts",date:"01-02-2020",file:"b.pdf"}]'


def raw(tmp_path):
    (tmp_path / "advisories.js").write_text(ONE, encoding="utf-8")
    (tmp_path / "archive.js").write_text(BOTH, encoding="utf-8")
    return tmp_path


def test_an_order_in_both_lists_is_kept_once_from_the_current_list(tmp_path):
    orders = load_catalogue(raw(tmp_path))
    assert [o.title for o in orders] == ["Labelling of tea", "Import of nuts"]
    assert "/advisory/" in orders[0].url


def titled(title, day="01-02-2020", file="a.pdf"):
    return parse_catalogue(f'[{{title:"{title}",date:"{day}",file:"{file}"}}]')[0]


def test_suggestions_give_a_reason_for_leaving_out():
    assert suggest(titled("Direction on labelling of tea"), set()) == ("yes", "")
    assert suggest(titled("Report on List of imported food consignments rejected"), set())[0] == "no"
    assert suggest(titled("Notice for inviting stakeholders comments on import fee"), set())[0] == "no"


def test_a_repeated_title_on_the_same_day_is_a_duplicate():
    seen = set()
    suggest(titled("Import of nuts", file="a.pdf"), seen)
    assert suggest(titled("Import of nuts", file="b.pdf"), seen) == ("no", "duplicate entry")


def test_orders_that_change_others_are_never_left_out_by_word_rules():
    assert suggest(titled("Withdrawal of FAQs on licensing"), set())[0] == "yes"


def test_scope_file_round_trip_and_never_overwrites_hand_edits(tmp_path):
    path = tmp_path / "scope.csv"
    orders = load_catalogue(raw(tmp_path))
    write_scope(orders, path)
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    assert list(rows[0]) == ["id", "title", "date", "topic", "include", "reason", "url"]
    path.write_text(path.read_text(encoding="utf-8-sig").replace(",yes,", ",no,", 1), encoding="utf-8-sig")
    write_scope(orders, path)
    assert len(included_ids(path)) == 1


def test_a_corrected_link_replaces_the_sites_broken_one(tmp_path):
    folder = raw(tmp_path)
    first = load_catalogue(folder)[0]
    fixes = tmp_path / "fixes.csv"
    fixes.write_text(f"id,url\n{first.id},https://example.test/good.pdf\n", encoding="utf-8")
    fixed = load_catalogue(folder, fixes)
    assert fixed[0].id == first.id and fixed[0].url == "https://example.test/good.pdf"
    assert [o.url for o in fixed[1:]] == [o.url for o in load_catalogue(folder)[1:]]
