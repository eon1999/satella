from findings import Finding
from models import Artist

# TODO: needs Image.embedding populated (currently always None — no
# embedding model wired up yet). Once available: sort images by
# upload_date, compute rolling embedding distance, and flag discontinuities
# where distance spikes and stays high (a real style change) vs. brief
# noise (normal day-to-day variation). Cross-referencing against a known
# artist's Danbooru images (scrapers/danbooru.py already fetches these) is
# a second, corroborating signal for "resembles artist X".


def analyze(artist: Artist) -> list[Finding]:
    raise NotImplementedError("needs Image.embedding populated by a scraper/model first")


__all__ = ["analyze"]
