from datetime import date

from fssai_rules.catalogue import parse_catalogue, parse_listed_date, suggest_topic


def test_bad_dates_are_unknown():
    assert parse_listed_date("30-11--0001") is None
    assert parse_listed_date("31-02-2024") is None
    assert parse_listed_date("") is None
    assert parse_listed_date("14-10-2025") == date(2025, 10, 14)


def test_parses_titles_with_either_quote_style():
    js = '''[{no:1,title:'Use of "ORS"',date:"14-10-2025",file:"a b.pdf"},{no:1,title:"Other",date:"01-01-2024",file:"c.pdf"}]'''
    orders = parse_catalogue(js)
    assert [o.title for o in orders] == ['Use of "ORS"', "Other"]
    assert orders[0].url.endswith("/a%20b.pdf")
    assert orders[0].id != orders[1].id


def test_id_uses_date_and_marks_unknown_ones():
    js = '[{title:"A",date:"14-10-2025",file:"a.pdf"},{title:"B",date:"30-11--0001",file:"b.pdf"}]'
    a, b = parse_catalogue(js)
    assert a.id.startswith("2025-10-14-") and len(a.id) == len("2025-10-14-") + 6
    assert b.id.startswith("undated-")
    assert b.listed_date is None


def test_archive_files_use_the_archive_folder():
    js = '[{title:"A",date:"14-10-2025",file:"a.pdf"}]'
    assert parse_catalogue(js, archive=True)[0].url == (
        "https://www.fssai.gov.in/docs/food-law/advisory-archieve/a.pdf"
    )


def test_titles_are_cleaned():
    js = r'''[{title:"use of the term â€œORSâ€\x9d &amp; \"more\"",date:"05-02-2024",file:"a.pdf"}]'''.replace(r"\x9d", "\x9d")
    assert parse_catalogue(js)[0].title == 'use of the term “ORS” & "more"'


def test_an_entry_without_a_file_does_not_take_the_next_ones():
    js = '[{title:"No file",date:"01-01-2024"},{title:"Has file",date:"02-01-2024",file:"c.pdf"}]'
    assert [o.title for o in parse_catalogue(js)] == ["Has file"]


def test_topics():
    assert suggest_topic("Office Order: appointment of CPIO") is None
    assert suggest_topic("Direction regarding labelling of coffee-chicory") == "labelling"
    assert suggest_topic("Direction regarding misleading advertisement of ORS") == "claims"
    assert suggest_topic("Extension of timeline for filing annual return") == "licensing"
    assert suggest_topic("Order related to requirement of Health Certificate") == "imports"
