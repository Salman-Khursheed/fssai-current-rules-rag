"""The records passed between the parts of the project."""
from dataclasses import dataclass, field
from datetime import date

RELATIONS = ("withdraws", "replaces", "amends", "extends", "pauses", "clarifies", "confirms")
TARGET_TYPES = ("order", "regulation", "other")
SCOPES = ("whole", "part")
STATES = ("verified", "needs_review", "external", "rejected")


@dataclass
class Order:
    id: str
    title: str
    listed_date: date | None
    url: str
    topic: str
    text: str = ""
    text_method: str = ""
    own_date: date | None = None
    file_no: str = ""
    valid_until: date | None = None

    @property
    def best_date(self) -> date | None:
        """The date printed on the order, unless that is after it was listed."""
        if self.own_date and self.listed_date:
            return min(self.own_date, self.listed_date)
        return self.own_date or self.listed_date


@dataclass
class Link:
    """One order (source) changing another document (target)."""

    source_id: str
    relation: str
    target_type: str
    target_id: str | None
    target_date: date | None
    target_file_no: str
    target_subject: str
    scope: str
    quote: str
    effective_date: date | None
    until_date: date | None
    state: str
    target_date_raw: str = ""  # as printed, so OCR damage can be repaired later
    candidates: tuple[str, ...] = ()  # possible targets when the match is unsettled


@dataclass
class Extraction:
    own_date: date | None
    own_file_no: str
    subject: str
    valid_until: date | None
    links: list[Link] = field(default_factory=list)


@dataclass
class Answer:
    answered: bool
    answer: str
    current: list[str] = field(default_factory=list)
    not_current: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
