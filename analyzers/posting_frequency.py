from collections import Counter

from findings import Category, Confidence, Finding
from models import Artist

# A rough heuristic, not a verdict: humans who post polished, fully-rendered
# pieces at an unusually high daily rate (with no rough/WIP posts in
# between) is one of the softer signals from the example dossier.
POSTS_PER_DAY_FLAG_THRESHOLD = 1.0


def analyze(artist: Artist) -> list[Finding]:
    dated_images = [img for img in artist.images if img.upload_date is not None]
    if len(dated_images) < 5:
        return []

    by_day = Counter(img.upload_date.date() for img in dated_images)
    active_days = len(by_day)
    total_posts = len(dated_images)
    posts_per_active_day = total_posts / active_days if active_days else 0

    if posts_per_active_day < POSTS_PER_DAY_FLAG_THRESHOLD:
        return []

    return [
        Finding(
            category=Category.POSTING_FREQUENCY,
            description=(
                f"{total_posts} posts across {active_days} distinct days "
                f"(~{posts_per_active_day:.1f}/active day). Worth checking "
                "whether WIPs/sketches are posted at the same rate as "
                "finished pieces."
            ),
            confidence=Confidence.WEAK,
        )
    ]


__all__ = ["analyze"]
