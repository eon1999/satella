from typing import Protocol

from models import Account, Image


class Scraper(Protocol):
    """Common shape every source module (twitter, gelbooru, pixiv, etsy,
    wayback) already follows or should follow.

    pipeline.py calls fetch_artist() per platform and merges the results
    into one Artist. Keeping every scraper on this signature means adding a
    new source doesn't require touching the pipeline.
    """

    def fetch_artist(self, artist_name: str) -> tuple[Account, list[Image]]:
        """Look up `artist_name` on this platform.

        Must not raise on "not found" / network failure — return a partial
        Account (whatever fields are known) and an empty images list instead,
        matching the existing scrapers (see twitter.py, gelbooru.py,
        pixiv.py).
        """
        ...


__all__ = ["Scraper"]