from typing import Protocol

from findings import Finding
from models import Artist


class Analyzer(Protocol):
    """Common shape for every signal-detector.

    Each analyzer looks at one Artist (all platforms merged) and returns
    zero or more Findings. pipeline.py runs every registered analyzer and
    concatenates their output into the Dossier — it never weighs or
    combines them into a verdict.
    """

    def analyze(self, artist: Artist) -> list[Finding]: ...


__all__ = ["Analyzer"]
