from collections import defaultdict
from dataclasses import dataclass, field

from findings import Category, Finding
from models import Artist


@dataclass
class Dossier:
    """The full output for one artist: raw data plus every Finding any
    analyzer produced, grouped by category. Satella stops here — a human
    reads this and decides, Satella does not conclude anything itself.
    """

    artist: Artist
    findings: list[Finding] = field(default_factory=list)

    def by_category(self) -> dict[Category, list[Finding]]:
        grouped: dict[Category, list[Finding]] = defaultdict(list)
        for finding in self.findings:
            grouped[finding.category].append(finding)
        return grouped


__all__ = ["Dossier"]
