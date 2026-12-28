"""Ask one question from the command line, on the author's own Claude plan: python -m fssai_rules.ask "your question" """
import sys

from .config import DB
from .llm import ClaudeCode, LimitReached, LLMError
from .load import load_timeline
from .present import describe
from .search import Index
from .store import Store


def as_text(result: dict) -> str:
    lines = [] if result["answered"] else ["The orders do not settle this question."]
    lines += [result["answer"], ""]
    for order in result["orders"]:
        lines += [f"{order['id']} | {order['date'] or 'date unknown'} | {order['status'].replace('_', ' ')}",
                  f"  {order['title']}", f"  {order['url']}"]
        lines += [f"  {r['date'] or 'date unknown'} {r['relation']} it: \"{r['quote']}\"" for r in order["reasons"]]
    return "\n".join([*lines, "", f"Orders as of {result['as_of']}. Information only, not legal advice."])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    question = " ".join(sys.argv[1:])
    if not question.strip():
        raise SystemExit('Type a question in quotes, for example: python -m fssai_rules.ask "Can I sell loose sweets without a date?"')
    if not DB.exists():
        raise SystemExit("The order database is missing. See \"Run it\" in README.md.")
    try:
        print(as_text(describe(question, Index(Store(DB).orders()), load_timeline(), ClaudeCode())))
    except LimitReached as reason:
        raise SystemExit(f"The plan's limit is used up. Try again later. ({reason})")
    except LLMError as reason:
        raise SystemExit(f"No usable answer came back: {reason}")
