"""Turn an answer into plain data for the page, and save examples that need no key and no PDFs."""
import json
from pathlib import Path

from .answer import answer, search_words, shown_orders
from .config import DB, ROOT
from .timeline import Timeline

DEMO = ROOT / "demo" / "answers.json"


def describe(question: str, index, timeline: Timeline, provider) -> dict:
    """System C's answer, with the related orders, their status and the sentences that prove it."""
    result = answer("C", question, index, timeline, provider)
    if not question.strip():
        return dict(question=question, answered=False, answer=result.answer, as_of=str(timeline.as_of), orders=[])
    relevant = {*result.citations, *result.current, *result.not_current}
    orders = []
    for order_id in shown_orders("C", question, index, timeline, search_words(question, provider)):
        if order_id not in relevant:
            continue
        order, state = timeline.by_id[order_id], timeline.status(order_id)
        reasons = []
        for link in state.reasons:
            source = timeline.by_id[link.source_id]
            reasons.append(dict(relation=link.relation, quote=" ".join(link.quote.split()), url=source.url,
                                date=str(source.best_date or "")))
        orders.append(dict(id=order_id, title=order.title, date=str(order.best_date or ""), url=order.url,
                           listing_date_only=bool(order.listed_date and not order.own_date), status=state.status, reasons=reasons))
    orders.sort(key=lambda o: o["date"])
    return dict(question=question, answered=result.answered, answer=result.answer, as_of=str(timeline.as_of), orders=orders)


def save_demo(questions: list[str], index, timeline: Timeline, provider, path: Path = DEMO) -> None:
    saved = [describe(q, index, timeline, provider) for q in questions]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def can_answer_live() -> bool:
    return DB.exists()
