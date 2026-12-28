import pymupdf
import pytest

from fssai_rules.read_text import needs_ocr, read_pdf

WORDS = "This order on food labelling applies to every food business operator in India. " * 5


def add_text_page(doc, text):
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 750), text, fontsize=14)
    return page


@pytest.fixture
def mixed_pdf(tmp_path):
    scan = pymupdf.open()
    picture = add_text_page(scan, "SECOND PAGE SCANNED. " + WORDS).get_pixmap(dpi=200)
    doc = pymupdf.open()
    add_text_page(doc, "FIRST PAGE TYPED. " + WORDS)
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=picture)
    path = tmp_path / "mixed.pdf"
    doc.save(path)
    return path


def test_needs_ocr():
    assert needs_ocr("")
    assert needs_ocr("\x0c ")
    assert needs_ocr("x " * 99)
    assert not needs_ocr("a" * 300)


def test_mixed_pdf_keeps_pages_in_order(mixed_pdf):
    text, method = read_pdf(mixed_pdf)
    assert method == "mixed"
    assert 0 <= text.index("FIRST PAGE") < text.index("SECOND PAGE")


def test_typed_pdf_is_not_sent_to_ocr(tmp_path):
    doc = pymupdf.open()
    add_text_page(doc, WORDS)
    doc.save(tmp_path / "typed.pdf")
    assert read_pdf(tmp_path / "typed.pdf")[1] == "embedded"


def test_the_clearer_of_two_readings_is_kept():
    from fssai_rules.read_text import clearer

    good = "This order is issued with the approval of the competent authority and shall be in force."
    bad = "l'n'l'ORY-FSSA I( l :-i 842) thc liood Salcty Srandards Act aJ.,. noaa Ncw Dclhi ORDT]R Subiect"
    assert clearer(bad, good) == good and clearer(good, bad) == good
    assert clearer("", good) == good
    hindi = "भारतीय खाद्य सुरक्षा और मानक प्राधिकरण का आदेश"
    assert clearer(hindi, "") == hindi


def test_a_scan_with_a_poor_hidden_text_layer_is_read_again(tmp_path, monkeypatch):
    import pymupdf

    from fssai_rules import read_text

    with pymupdf.open() as pdf:
        page = pdf.new_page()
        pixels = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 80), False)
        pixels.clear_with(255)
        page.insert_image(page.rect, pixmap=pixels)
        page.insert_text((50, 50), "thc liood Salcty Srandards noaa Dclhi " * 2)
        page.insert_text((50, 70), "ORDT]R Subiect compriance wcfcrcncc establishmcnts " * 2)
        pdf.save(tmp_path / "scan.pdf")
    monkeypatch.setattr(read_text, "_ocr", lambda folder: [p.with_suffix(".txt").write_text("The order of the authority is in force.", encoding="utf-8") for p in folder.glob("*.png")])
    assert read_text.read_pdf(tmp_path / "scan.pdf") == ("The order of the authority is in force.", "ocr")
