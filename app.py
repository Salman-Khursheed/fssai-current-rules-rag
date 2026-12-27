"""The demo page. Saved answers need nothing. Live answers need GROQ_API_KEY and the local order database."""
import json
import os
import re
from datetime import date
from urllib.parse import quote

import streamlit as st

from fssai_rules.config import AS_OF
from fssai_rules.present import DEMO, can_answer_live, describe

STATUS = {
    "withdrawn_or_replaced": "Withdrawn or replaced",
    "partly_changed": "Partly changed",
    "paused": "Paused",
    "expired": "Expired",
    "no_later_change_found": "No later change found",
    "uncertain": "Uncertain",
}


def plain(text: str) -> str:
    """Show text from the orders exactly as it is, not as formatting."""
    return re.sub(r"([\\`*_{}\[\]()#+!|<>~$:])", r"\\\1", text)


def day(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d %b %Y}" if iso else "date unknown"


def when(order: dict) -> str:
    """Say so when only the date FSSAI listed the order is known."""
    return ("Listed " if order["listing_date_only"] else "") + day(order["date"])


def link(order: dict, label: str) -> str:
    return f"[{label}]({quote(order['url'], safe=':/%')})"


def show(result: dict) -> None:
    text = result["answer"].replace("$", r"\$")
    for order in result["orders"]:
        text = re.sub(rf"\[?{re.escape(order['id'])}\]?", lambda _: f"({link(order, when(order))})", text)
    if not result["answered"]:
        st.warning("The orders do not settle this question.")
    st.markdown(text)
    if not result["orders"]:
        return
    st.subheader("What happened to each order")
    for order in result["orders"]:
        with st.container(border=True):
            st.markdown(f"**{when(order)} · {STATUS[order['status']]}**")
            st.markdown(f"{plain(order['title'])} ({link(order, 'read the order')})")
            for reason in order["reasons"]:
                st.markdown(f"> {plain(reason['quote'])}\n\n{link(reason, 'Order of ' + day(reason['date']))}")


@st.cache_resource
def live_parts():
    from fssai_rules.config import DB
    from fssai_rules.llm import Groq
    from fssai_rules.load import load_timeline
    from fssai_rules.search import Index
    from fssai_rules.store import Store

    return Index(Store(DB).orders()), load_timeline(), Groq()


st.set_page_config(page_title="FSSAI current rules")
st.title("Which FSSAI rule applies now?")
st.caption(f"Information only, not legal advice. Orders as of {AS_OF}. Check the linked order before acting.")

saved = {r["question"]: r for r in json.loads(DEMO.read_text(encoding="utf-8"))}
choice = st.selectbox("Example questions", list(saved))
typed = ""
if os.environ.get("GROQ_API_KEY") and can_answer_live():
    st.caption("Live answers use gpt-oss-120b; the measured results used Claude Sonnet.")
    typed = st.text_area("Or ask your own", max_chars=500)

if typed.strip():
    from fssai_rules.llm import LimitReached, LLMError

    try:
        with st.spinner("Reading the orders"):
            show(describe(typed, *live_parts()))
    except LimitReached:
        st.warning("The free daily limit is used up. Please try an example question.")
    except LLMError:
        st.warning("No usable answer came back. Please try again.")
else:
    show(saved[choice])
