from datetime import date

from fssai_rules.search import Index, chunks, fuse

from .conftest import ORS_JULY_2022, make_order, word_embed


def ids(found):
    return [c.order_id for c in found]


def test_exact_term_is_found(index):
    assert ORS_JULY_2022 in ids(index.search("ORS brand name"))
    assert ids(index.search("tea grade"))[0] == "tea"


def test_chunks_overlap_cover_everything_and_start_with_the_title():
    text = "".join(chr(97 + i % 26) for i in range(3000))
    parts = chunks(make_order("x", "Title", date(2020, 1, 1), text=text))
    bodies = [p.text.split("\n", 1)[1] for p in parts]
    assert all(p.text.startswith("Title\n") for p in parts)
    assert bodies[0] == text[:1200] and bodies[1] == text[1000:2200] and bodies[-1].endswith(text[-1])


def test_an_order_without_text_can_still_be_found_by_title():
    assert ids(Index([make_order("x", "Import of truffles", None)], embed=word_embed).search("truffles")) == ["x"]


def test_fuse_prefers_what_both_lists_like():
    assert fuse([[1, 2, 3], [2, 4, 1]])[:2] == [2, 1]


def test_number_of_results(index):
    assert len(index.search("ORS", k=2)) == 2


def test_hindi_words_are_searchable():
    orders = [make_order("a", "चाय का लेबल", None, text="चाय"), make_order("b", "Nuts", None, text="nuts")]
    assert ids(Index(orders, embed=word_embed).search("चाय"))[0] == "a"
