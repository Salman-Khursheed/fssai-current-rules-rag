"""A private page for labelling orders by hand. It never shows what the LLM found."""
import pymupdf
import streamlit as st

from fssai_rules.config import DATA, DB, LABELS
from fssai_rules.labels import finish, next_to_label, read_rows, targets_for
from fssai_rules.models import RELATIONS, SCOPES
from fssai_rules.scope import duplicates, latest_raw, load_catalogue
from fssai_rules.store import Store
from fssai_rules.verify import load_regulations

GOLD = LABELS / "gold_links.csv"
MEANING = {
    "withdraws": "cancels it", "replaces": "puts a new version in its place", "amends": "changes part of it",
    "extends": "gives more time or a later date", "pauses": "suspends it for now",
    "clarifies": "explains it without changing it", "confirms": "says it still applies",
}


@st.cache_data
def catalogue():
    repeats = duplicates(LABELS / "scope.csv")
    return [o for o in load_catalogue(latest_raw()) if o.id not in repeats]


@st.cache_data
def page_count(path: str) -> int:
    with pymupdf.open(path) as pdf:
        return len(pdf)


@st.cache_data
def picture(path: str, number: int) -> bytes:
    with pymupdf.open(path) as pdf:
        return pdf[number].get_pixmap(dpi=110).tobytes("png")


st.set_page_config(page_title="Label orders", layout="wide")
sample = [r["id"] for r in read_rows(LABELS / "gold_sample.csv")]
current = next_to_label(sample, GOLD)
done = len({r["source_id"] for r in read_rows(GOLD)})
st.progress(done / len(sample), f"{done} of {len(sample)} orders labelled")
if current is None:
    st.success("All orders are labelled.")
    st.stop()

order = Store(DB).get_order(current)
links = st.session_state.setdefault(f"links-{current}", [])
left, right = st.columns([3, 2])

with left:
    pdf = str(DATA / "pdf" / f"{current}.pdf")
    pages = page_count(pdf)
    first = st.number_input(f"Show from page (of {pages})", 1, pages, key=f"page-{current}")
    for number in range(first - 1, min(pages, first + 2)):
        st.image(picture(pdf, number), width="stretch")

    with st.expander("Text to copy from (read by OCR, so expect spelling damage)"):
        st.text(order.text)

with right:
    st.markdown(f"#### {order.title}")
    st.caption(f"Listed {order.listed_date or 'on an unknown date'} · {current}")
    st.write("Does **this order itself** do something to an earlier document? Add each one, then finish.")
    # Not an st.form: a form keeps unsent entries to itself, so Finish could not see them.
    entry = f"{current}-{st.session_state.setdefault('entries', 0)}"
    with st.container(border=True):
        relation = st.selectbox("What it does", RELATIONS, index=None, key=f"relation-{entry}",
                                format_func=lambda r: f"{r}: {MEANING[r]}")
        options = {"Another document, not in this list": ("other", ""), "An FSSAI order I can't find here": ("order", "")}
        options |= {f"Regulation: {r['name']} {r['year']}": ("regulation", r["id"]) for r in load_regulations()}
        options |= {f"{o.listed_date or 'undated'} · {o.title} · {o.id[-6:]}": ("order", o.id)
                    for o in targets_for(order, catalogue())}
        chosen = st.selectbox("Which document (type to search)", list(options), index=None, key=f"target-{entry}")
        scope = st.radio("How much of it", SCOPES, horizontal=True, key=f"scope-{entry}")
        quote = st.text_area("The sentence that proves it", key=f"quote-{entry}").strip()
        if st.button("Add this link"):
            if relation and chosen and quote:
                target = options[chosen]
                links.append(dict(relation=relation, target_type=target[0], target_id=target[1], scope=scope, quote=quote))
                st.session_state["entries"] += 1
                st.rerun()
            st.error("Choose what it does and which document, and give the sentence.")
    for number, link in enumerate(links):
        st.info(f"{link['relation']} ({link['scope']}): {link['target_id'] or link['target_type']}\n\n{link['quote']}")
        if st.button("Remove", key=f"remove-{current}-{number}"):
            links.pop(number)
            st.rerun()
    nothing = not links and st.checkbox("I read this order and it changes no earlier document", key=f"nothing-{current}")
    if st.button(f"Finish with {len(links)} link(s)" if links else "Finish: this order changes nothing", type="primary"):
        if relation or chosen or quote:
            st.error('You have started a link. Click "Add this link" first, or clear the boxes.')
        elif not links and not nothing:
            st.error("Tick the box above to confirm that this order changes nothing.")
        else:
            finish(GOLD, current, links)
            st.rerun()
