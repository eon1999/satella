from datetime import datetime, timedelta

from findings import Category, Confidence, Finding
from models import Artist

# A weak signal on its own -- plenty of legitimate artists have new
# accounts. Only worth surfacing, not worth over-weighting.
ACCOUNT_AGE_FLAG_DAYS = 365


def analyze(artist: Artist) -> list[Finding]:
    twitter_account = next(
        (a for a in artist.accounts if a.platform == "twitter"), None
    )
    if twitter_account is None or twitter_account.created_at is None:
        return []

    age = datetime.now() - twitter_account.created_at
    if age >= timedelta(days=ACCOUNT_AGE_FLAG_DAYS):
        return []

    return [
        Finding(
            category=Category.ACCOUNT_RED_FLAG,
            description=(
                f"Twitter/X account @{artist.twitter_handle} was created "
                f"{twitter_account.created_at:%B %Y}, "
                f"~{age.days} days ago. Worth checking for a prior/suspended "
                "account under a different handle."
            ),
            confidence=Confidence.WEAK,
            source_urls=[twitter_account.profile_url],
            observed_at=twitter_account.created_at,
        )
    ]


__all__ = ["analyze"]
