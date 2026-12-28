"""Save the example answers the page shows without a key. Uses the author's own Claude plan."""
from .config import DB
from .llm import ClaudeCode
from .load import load_timeline
from .present import save_demo
from .search import Index
from .store import Store

QUESTIONS = [
    "Can I use the word ORS in the brand name of my fruit drink if I print a warning?",
    "My home snack business sells about Rs 40 lakh a year. Do I need a registration or a licence?",
    "I want to renew my FSSAI licence online. Can I choose five years or only one?",
    "I run a mithai shop. Do I have to put a best-before date on the trays of loose sweets?",
    "I sell ghee online and the label says \"A2\". Has FSSAI told me to take that off?",
    "क्या मैं अपने जूस के ब्रांड नाम में ORS शब्द इस्तेमाल कर सकता हूँ?",
    "నా పండ్ల రసం బ్రాండ్ పేరులో ORS అనే పదం వాడవచ్చా?",
    "Who won the cricket match?",
]

if __name__ == "__main__":
    save_demo(QUESTIONS, Index(Store(DB).orders()), load_timeline(), ClaudeCode())
