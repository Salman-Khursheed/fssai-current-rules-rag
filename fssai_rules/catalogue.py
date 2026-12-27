"""Read FSSAI's order list out of its website's script files.

The scripts are treated as text. They are never run.
"""
import hashlib
import html
import re
from datetime import date, datetime
from urllib.parse import quote

from .models import Order

SITE = "https://www.fssai.gov.in/docs/food-law/"
_STRING = r'''(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'|`((?:[^`\\]|\\.)*)`)'''

# Staff notices, laboratories and tenders: nothing a food business acts on.
_ADMIN = re.compile(
    r"laborator|\blabs?\b|authori[sz]ed officer|designated officer|points? of entry|\bPoEs?\b|vacan|transfer"
    r"|posting|appointment|analyst|committee|panel|tender|\bGeM\b|holiday|recruit|nominat|\bEOI\b|deputation"
    r"|training|examination|staff|reconstitut|equipment|meeting|office order|CPIO",
    re.I,
)
_TOPICS = (
    ("claims", r"claim|advertis|mislead|\bRDA\b|dietary allow"),
    ("labelling", r"label|display|logo|\bORS\b|date mark|best before"),
    ("imports", r"import|\bNOC\b|health certificate|customs|consignment"),
    ("licensing", r"licen|registration|FoSCoS|FLRS|annual return|renewal"),
)


def parse_listed_date(s: str) -> date | None:
    if not re.fullmatch(r"\d{2}-\d{2}-\d{4}", s or ""):
        return None
    try:
        return datetime.strptime(s, "%d-%m-%Y").date()
    except ValueError:
        return None


def _byte(ch: str) -> bytes:
    try:
        return ch.encode("cp1252")
    except UnicodeEncodeError:
        return ch.encode("latin-1")


def _repair(match: re.Match) -> str:
    """Undo UTF-8 text that was once read as Windows-1252."""
    try:
        return b"".join(_byte(c) for c in match.group()).decode("utf-8")
    except UnicodeError:
        return match.group()


def clean(s: str) -> str:
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\[nrt]", " ", s)
    s = re.sub(r"\\(.)", r"\1", s)
    s = html.unescape(s)
    s = re.sub(r"â[^\x00-\x7f]{2}|[ÂÃ][^\x00-\x7f]", _repair, s)
    return re.sub(r"\s+", " ", s).strip()


def _field(name: str, body: str) -> str:
    m = re.search(rf"\b{name}:\s*{_STRING}", body)
    return next((g for g in m.groups() if g is not None), "") if m else ""


def parse_catalogue(js: str, archive: bool = False) -> list[Order]:
    folder = "advisory-archieve" if archive else "advisory"  # FSSAI's own spelling
    starts = [m.start() for m in re.finditer(rf"\btitle:\s*{_STRING}", js)]
    orders = {}
    for start, end in zip(starts, starts[1:] + [len(js)]):
        entry = js[start:end]
        file = re.sub(r"\\(.)", r"\1", _field("file", entry))
        if not file or file in orders:
            continue
        listed = parse_listed_date(_field("date", entry))
        title = clean(_field("title", entry))
        digest = hashlib.sha1(file.encode()).hexdigest()[:6]
        orders[file] = Order(
            id=f"{listed.isoformat() if listed else 'undated'}-{digest}",
            title=title,
            listed_date=listed,
            url=f"{SITE}{folder}/{quote(file)}",
            topic=suggest_topic(title) or "",
        )
    return list(orders.values())


def suggest_topic(title: str) -> str | None:
    if _ADMIN.search(title):
        return None
    return next((topic for topic, words in _TOPICS if re.search(words, title, re.I)), None)
