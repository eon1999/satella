from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Category(str, Enum):
    """Mirrors the section headers used in manually-written dossiers."""

    ACCOUNT_RED_FLAG = "account_red_flag"
    TIMELAPSE_INCONSISTENCY = "timelapse_inconsistency"
    EVIDENCE_REFUSAL = "evidence_refusal"
    AI_ERROR = "ai_error"
    IGNORED_DESIGN_ELEMENT = "ignored_design_element"
    STYLE_CHANGE = "style_change"
    DELETED_AFTER_CONTACT = "deleted_after_contact"
    POSTING_FREQUENCY = "posting_frequency"
    REPEATED_MISTAKE = "repeated_mistake"
    AVATAR_HISTORY = "avatar_history"
    SUBJECT_RESPONSE = "subject_response"


class Confidence(str, Enum):
    """How strong this one observation is, on its own. Not a verdict."""

    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"


@dataclass
class Finding:
    """A single piece of evidence, always traceable back to a source.

    Analyzers produce Findings from an Artist's scraped data. Findings are
    grouped by category and handed to a human — Satella itself never
    concludes "AI artist" or "not AI artist".
    """

    category: Category
    description: str
    confidence: Confidence
    source_urls: list[str] = field(default_factory=list)
    archived_urls: list[str] = field(default_factory=list)
    media_paths: list[str] = field(default_factory=list)
    observed_at: datetime | None = None


__all__ = ["Category", "Confidence", "Finding"]
