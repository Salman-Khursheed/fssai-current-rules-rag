"""Settings shared by every part of the project."""
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LABELS = ROOT / "labels"
DB = DATA / "rules.db"
CACHE = DATA / "llm_cache"

AS_OF = date(2026, 12, 27)  # the day the saved copy of the orders was taken
MODEL = "claude-sonnet-5-6"  # used for every measured result
