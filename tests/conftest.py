"""The five real ORS orders, with short made-up bodies, used across the tests."""
from datetime import date

import pytest

from fssai_rules.models import Link, Order

ORS_APRIL_2022 = "2022-04-11-11dc94"
ORS_JULY_2022 = "2022-07-18-77fd64"
ORS_FEB_2024 = "2024-02-05-64ccd9"
ORS_WITHDRAWAL = "2025-10-14-2e9159"
ORS_CLARIFICATION = "2025-10-15-159b0f"

FILE_NO = "RCD-15001/6/2021-Regulatory-FSSAI [E-1475]"
WITHDRAWN = "the aforementioned orders and any other order previously issued in this regard stands withdrawn"


def make_order(oid, title, listed, own=None, file_no="", text="", topic="labelling"):
    return Order(id=oid, title=title, listed_date=listed, url=f"https://example.test/{oid}.pdf", topic=topic,
                 text=text, own_date=own, file_no=file_no)


def make_link(source, relation="withdraws", **changes):
    values = dict(source_id=source, relation=relation, target_type="order", target_id=None, target_date=None,
                  target_file_no="", target_subject="", scope="whole", quote="q", effective_date=None,
                  until_date=None, state="needs_review")
    return Link(**{**values, **changes})


@pytest.fixture
def ors_orders():
    return [
        make_order(ORS_APRIL_2022, "Direction dated 08th April 2022 regarding misleading advertisement and marketing of ORS substitute Products",
                   date(2022, 4, 11), date(2022, 4, 8), text="Misleading advertisement of ORS substitute products must stop.", topic="claims"),
        make_order(ORS_JULY_2022, 'Order dated 14th July 2022 regarding usage of the term "ORS" along with brand names',
                   date(2022, 7, 18), date(2022, 7, 14), FILE_NO, "The term ORS may be used along with the brand name with a warning."),
        make_order(ORS_FEB_2024, "Order dated 02nd February 2024 w.r.t Usage of the term ORS along with brand names",
                   date(2024, 2, 5), date(2024, 2, 2), FILE_NO, "Labels using the term ORS with a brand name must carry the warning."),
        make_order(ORS_WITHDRAWAL, "Withdrawal of Orders regarding usage of the term ORS along with brand names",
                   date(2025, 10, 14), date(2025, 10, 14), FILE_NO, f"It has been decided that {WITHDRAWN} with immediate effect."),
        make_order(ORS_CLARIFICATION, "Clarification regarding Order dated 14.10.2025 on withdrawal of permissions for use of the term ORS",
                   date(2025, 10, 15), date(2025, 10, 14), FILE_NO, "Use of the term ORS in the name of any food product is a violation."),
    ]


@pytest.fixture
def ors_links():
    settled = dict(state="verified", quote=WITHDRAWN)
    return [
        make_link(ORS_WITHDRAWAL, target_id=ORS_JULY_2022, **settled),
        make_link(ORS_WITHDRAWAL, target_id=ORS_FEB_2024, **settled),
        make_link(ORS_WITHDRAWAL, quote=WITHDRAWN),  # "any other order": no known target
        make_link(ORS_CLARIFICATION, "clarifies", target_id=ORS_WITHDRAWAL, **settled),
        make_link(ORS_CLARIFICATION, "confirms", target_id=ORS_APRIL_2022, **settled),
    ]


def word_embed(texts, kind):
    """A stand-in for the real model: texts sharing words are close."""
    import re
    import zlib

    import numpy as np

    out = np.zeros((len(texts), 256))
    for row, text in zip(out, texts):
        for word in re.findall(r"\w+", text.lower()):
            row[zlib.crc32(word.encode()) % 256] += 1
        row /= np.linalg.norm(row) or 1
    return out


@pytest.fixture
def all_orders(ors_orders):
    tea = make_order("tea", "Direction on labelling of tea", date(2021, 1, 1), text="Tea packets must show the grade.")
    return ors_orders + [tea]


@pytest.fixture
def index(all_orders):
    from fssai_rules.search import Index

    return Index(all_orders, embed=word_embed)


@pytest.fixture
def tl(all_orders, ors_links):
    from fssai_rules.timeline import Timeline

    return Timeline(all_orders, ors_links, date(2026, 12, 27))
