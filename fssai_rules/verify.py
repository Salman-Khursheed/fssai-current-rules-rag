"""Check each link the LLM reported, and work out which order it points to."""
import csv
import hashlib
import re
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from rapidfuzz import fuzz

from .config import DB, LABELS
from .extract import parse_date
from .models import RELATIONS, SCOPES, TARGET_TYPES, Link, Order
from .scope import duplicates, latest_raw, load_catalogue
from .store import Store

QUOTE_MATCH = 92
FILE_MATCH = 85
SUBJECT_MATCH = 0.30
LISTED_WITHIN = timedelta(days=7)
REVIEW_COLUMNS = ["key", "source_id", "relation", "quote", "target_date", "target_file_no", "target_subject",
                  "possible_targets", "decision"]

_DATES = re.compile(r"\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{4}|\d{1,2}\s*(?:st|nd|rd|th)?[\s,.]+[A-Za-z]{3,9}[\s,.]+\d{4}")
_COMMON = set("""a an and are as at by for from in into is it of on or that the their this to under with regarding related
    dated date order orders direction directions letter clarification notice advisory food foods safety standards
    regulation regulations act section fssai fss reg wrt respect""".split())


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in_text(quote: str, text: str) -> bool:
    quote, text = _squash(quote), _squash(text)
    if not quote or not text:
        return False
    pattern = (r"\b" if quote[0].isalnum() else "") + re.escape(quote) + (r"\b" if quote[-1].isalnum() else "")
    if re.search(pattern, text):
        return True
    # Partial ratio locates the passage. Score the entire quote against that passage.
    if len(quote) < 20:
        return False
    match = fuzz.partial_ratio_alignment(quote, text, score_cutoff=QUOTE_MATCH)
    return match is not None and fuzz.ratio(quote, text[match.dest_start:match.dest_end]) >= QUOTE_MATCH


def repair_date(raw: str) -> date | None:
    """Undo letter-for-digit scanning damage. Missing separators stay unreadable."""
    if found := parse_date(raw):
        return found
    fixed = raw.replace("()", "0")
    fixed = re.sub(r"(?<![A-Za-z])[lIOo\d][lIOo\d.\s/-]*(?=[a-z]|$)",
                   lambda m: re.sub("[lI]", "1", re.sub("[Oo]", "0", m.group())), fixed)
    return parse_date(fixed)


def _file_key(file_no: str) -> str:
    s = re.sub(r"\[[^\]]*\]?", "", file_no).lower()
    return re.sub(r"[^a-z0-9]", "", s.replace("()", "0")).translate(str.maketrans("lio", "110"))


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.lower())) - _COMMON


def _on_date(when: date, orders: list[Order]) -> tuple[list[Order], ...]:
    # A title may name an older order's date, so it counts only if the printed date is unknown or close to it.
    exact = [o for o in orders if o.own_date == when or (
        when in map(parse_date, _DATES.findall(o.title))
        and (o.own_date is None or abs(o.own_date - when) <= LISTED_WITHIN))]
    undated = [o for o in orders if o.own_date is None]
    listed = [o for o in undated if o.listed_date and timedelta(0) <= o.listed_date - when <= LISTED_WITHIN]
    return exact, listed


def _same_document(link: Link, order: Order) -> bool:
    ours, theirs = _file_key(link.target_file_no), _file_key(order.file_no)
    if ours and theirs:
        return fuzz.ratio(ours, theirs) >= FILE_MATCH
    subject = _words(link.target_subject)
    return bool(subject) and len(subject & _words(order.title)) / len(subject) >= SUBJECT_MATCH


def _match_regulation(link: Link, regulations: list[dict]) -> Link:
    described = f"{link.target_subject} {link.target_date_raw}"
    found = [r for r in regulations if re.search(rf"\b{re.escape(r['year'])}\b", described)
             and re.search(rf"\b{re.escape(r['name'])}\b", described.replace("&", "and"), re.I)]
    if len(found) == 1:
        return replace(link, target_id=found[0]["id"], state="verified")
    return replace(link, state="external")


def _can_target(source: Order, target: Order) -> bool:
    return source.id != target.id and (
        source.best_date is None or target.best_date is None or target.best_date <= source.best_date
    )


def match_target(link: Link, orders: list[Order], regulations: list[dict] = ()) -> Link:
    link = replace(link, target_id=None, candidates=())
    source = next((o for o in orders if o.id == link.source_id), None)
    if (source is None or link.relation not in RELATIONS or link.target_type not in TARGET_TYPES
            or link.scope not in SCOPES or not quote_in_text(link.quote, source.text)):
        return replace(link, state="rejected")
    if link.target_type == "regulation":
        return _match_regulation(link, regulations)
    if link.target_type == "other":
        return replace(link, state="external")
    when = link.target_date or repair_date(link.target_date_raw)
    if not when or (source.best_date and when > source.best_date):
        return replace(link, state="needs_review")
    eligible = [o for o in orders if _can_target(source, o)]
    dated = _on_date(when, eligible)
    # A date match matters only alongside a matching file number or subject.
    for tier in dated:
        same = [o for o in tier if _same_document(link, o)]
        if len(same) == 1:
            return replace(link, target_id=same[0].id, target_date=when, state="verified")
        if same:
            return replace(link, target_date=when, state="needs_review", candidates=tuple(o.id for o in same))
    conflicts = [o for o in eligible if o.own_date and o.own_date != when and o.listed_date
                 and timedelta(0) <= o.listed_date - when <= LISTED_WITHIN and _same_document(link, o)]
    candidates = conflicts or next((tier for tier in dated if tier), [])
    return replace(link, target_date=when, state="needs_review", candidates=tuple(o.id for o in candidates))


def score_links(found: list[Link], gold: list[Link]) -> dict:
    ours = {(l.source_id, l.relation, l.target_id) for l in found if l.state == "verified"}
    true = {(l.source_id, l.relation, l.target_id) for l in gold}
    right = len(ours & true)
    return {"precision": right / len(ours) if ours else None, "recall": right / len(true) if true else None,
            "n_found": len(ours), "n_gold": len(true)}


def _key(link: Link) -> str:
    parts = (link.source_id, link.relation, link.target_date_raw or str(link.target_date), link.target_file_no,
             link.target_subject, _squash(link.quote))
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:10]


def _decisions(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {r["key"]: r["decision"].strip() for r in csv.DictReader(f)}


def write_review(links: list[Link], orders: list[Order], path: Path) -> None:
    """List unsettled links for a person to decide, keeping decisions already made.

    decision is an order id, several separated by ";", or "none" if there is no such order in the catalogue.
    """
    titles, made = {o.id: o.title for o in orders}, _decisions(path)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.DictWriter(f, REVIEW_COLUMNS)
        out.writeheader()
        for l in links:
            if l.state == "needs_review":
                options = "\n".join(f"{c}: {titles.get(c, '')}" for c in l.candidates)
                out.writerow(dict(key=_key(l), source_id=l.source_id, relation=l.relation, quote=l.quote,
                                  target_date=l.target_date_raw or l.target_date or "", target_file_no=l.target_file_no,
                                  target_subject=l.target_subject, possible_targets=options,
                                  decision=made.get(_key(l), "")))


def apply_review(links: list[Link], path: Path, orders: list[Order] | None = None) -> list[Link]:
    made, settled = _decisions(path), []
    known = {o.id: o for o in orders} if orders is not None else None
    for l in links:
        choice = made.get(_key(l), "") if l.state == "needs_review" else ""
        if choice.lower() == "none":
            settled.append(replace(l, state="rejected", candidates=()))
        elif choice:
            targets = dict.fromkeys(i.strip() for i in choice.split(";"))
            for target in targets:
                if (not target or target == l.source_id or l.target_type != "order"
                        or (known is not None and (l.source_id not in known or target not in known
                                                   or not _can_target(known[l.source_id], known[target])))):
                    raise ValueError(f"invalid order in {path.name}: {l.source_id} -> {target}")
                settled.append(replace(l, state="verified", target_id=target, candidates=()))
        else:
            settled.append(l)
    return settled


def added_links(path: Path, orders: list[Order]) -> list[Link]:
    """Links for orders that end older rules without naming them. Each needs a sentence found in the newer order."""
    if not path.exists():
        return []
    known, links = {o.id: o for o in orders}, []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            source, target = known.get(r["source_id"]), known.get(r["target_id"])
            if not source or not target:
                raise ValueError(f"unknown order in {path.name}: {r['source_id']} -> {r['target_id']}")
            if r["relation"] not in RELATIONS or not _can_target(source, target):
                raise ValueError(f"invalid relationship in {path.name}: {source.id} -> {target.id} ({r['relation']})")
            if not quote_in_text(r["quote"], source.text):
                raise ValueError(f"the quote is not in {source.id}")
            links.append(Link(source.id, r["relation"], "order", target.id, target.best_date, "", target.title, "",
                              r["quote"], source.best_date, None, "verified"))
    return links


def load_regulations() -> list[dict]:
    with (LABELS / "regulations.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def matched_links(store: Store) -> tuple[list[Link], list[Order]]:
    """Every stored link, checked against the whole catalogue and not just the chosen orders."""
    chosen = store.orders()
    known = {o.id for o in chosen} | duplicates(LABELS / "scope.csv")
    everything = chosen + [o for o in load_catalogue(latest_raw()) if o.id not in known]
    regulations = load_regulations()
    return [match_target(l, everything, regulations) for l in store.links()], everything


if __name__ == "__main__":
    links, orders = matched_links(Store(DB))
    write_review(links, orders, LABELS / "review.csv")
    for l in links:
        print(l.state, l.source_id, l.relation, l.target_id or l.target_date_raw or "-", list(l.candidates))
