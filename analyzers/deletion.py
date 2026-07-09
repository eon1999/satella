from collections import defaultdict

from findings import Category, Confidence, Finding
from models import Artist, Image

# NOTE: this covers the same ground as utils/check_deleted.py, which is
# mid-rewrite (grouping-by-hash logic left unfinished, wrapped in a
# docstring). Once that lands, prefer importing its grouping helper instead
# of the local one below.


def _group_by_hash(images: list[Image]) -> dict[str, list[Image]]:
    groups: dict[str, list[Image]] = defaultdict(list)
    for image in images:
        if image.hash_str is None:
            continue
        groups[image.hash_str].append(image)
    return groups


def analyze(artist: Artist) -> list[Finding]:
    """Flag images that exist on an archival source (wayback) but are marked
    deleted or absent on the live platform (twitter) — evidence the artist
    took something down.

    Also flags images explicitly marked is_deleted=True regardless of source.
    """
    findings: list[Finding] = []
    groups = _group_by_hash(artist.images)

    for image_hash, images in groups.items():
        platforms = {image.platform for image in images}
        live_copy = next((img for img in images if img.platform == "twitter"), None)
        archived_copy = next((img for img in images if img.platform == "wayback"), None)

        if archived_copy is not None and live_copy is None:
            findings.append(
                Finding(
                    category=Category.DELETED_AFTER_CONTACT,
                    description=(
                        f"Image (hash {image_hash}) exists in a Wayback Machine "
                        "snapshot but was not found in the current live media tab."
                    ),
                    confidence=Confidence.MODERATE,
                    source_urls=[archived_copy.url],
                    archived_urls=[archived_copy.url],
                    observed_at=archived_copy.upload_date,
                )
            )

        for image in images:
            if image.is_deleted:
                findings.append(
                    Finding(
                        category=Category.DELETED_AFTER_CONTACT,
                        description=f"Image marked deleted on {image.platform}.",
                        confidence=Confidence.WEAK,
                        source_urls=[image.url],
                        observed_at=image.upload_date,
                    )
                )

    return findings


__all__ = ["analyze"]
