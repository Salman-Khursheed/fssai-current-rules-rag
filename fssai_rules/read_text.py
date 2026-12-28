"""Turn an order's PDF into text, using Windows OCR for scanned pages."""
import re
import subprocess
import tempfile
from pathlib import Path

import pymupdf

from .config import DATA, DB
from .store import Store

MIN_CHARS = 100
OCR_SCRIPT = Path(__file__).with_name("ocr.ps1")


def needs_ocr(page_text: str) -> bool:
    return len("".join(page_text.split())) < MIN_CHARS


_COMMON = set("the of and to in for is be on this order food safety act by with under as are shall".split())


def clearer(a: str, b: str) -> str:
    """The reading with more ordinary words, or the longer one if neither has any."""
    def rank(text):
        words = re.findall(r"[^\W\d_]+", text.lower())
        return sum(w in _COMMON for w in words) / max(1, len(words)), len("".join(text.split()))

    return max(a, b, key=rank)


def _is_scan(page) -> bool:
    """A picture covers most of the page, so any text on it came from someone else's OCR."""
    return any(abs(pymupdf.Rect(i["bbox"]) & page.rect) > 0.8 * abs(page.rect) for i in page.get_image_info())


def _ocr(folder: Path) -> None:
    """Write a .txt beside every .png in the folder."""
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(OCR_SCRIPT), str(folder)],
        check=True, capture_output=True, text=True,
    )


def read_pdf(path: Path) -> tuple[str, str]:
    with pymupdf.open(path) as doc, tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        pages = [page.get_text() for page in doc]
        scanned = [i for i, text in enumerate(pages) if needs_ocr(text) or _is_scan(doc[i])]
        for i in scanned:
            doc[i].get_pixmap(dpi=200).save(folder / f"{i:04}.png")
        if scanned:
            _ocr(folder)
        for i in scanned:
            seen = (folder / f"{i:04}.txt").read_text(encoding="utf-8")
            pages[i] = clearer(pages[i], seen)
    method = "embedded" if not scanned else "ocr" if len(scanned) == len(pages) else "mixed"
    return "\n\n".join(pages), method


if __name__ == "__main__":
    store = Store(DB)
    for order in store.orders():
        path = DATA / "pdf" / f"{order.id}.pdf"
        if path.exists() and not order.text:
            order.text, order.text_method = read_pdf(path)
            store.save_order(order)
            print(order.id, order.text_method, len(order.text), flush=True)
