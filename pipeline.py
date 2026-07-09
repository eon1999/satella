# main stitcher
#
# Handle in -> every scraper's fetch_artist() run -> results merged into one
# Artist -> every analyzer's analyze() run over that Artist -> Dossier out.
# main.py/app.py are the only things that call run().

import logging
import uuid
from typing import List

from analyzers import account_age, deletion, posting_frequency
from dossier import Dossier
from findings import Finding
from models import Artist
from scrapers import etsy, gelbooru, pixiv, twitter, wayback, handle_resolver

logger = logging.getLogger(__name__)

# Analyzers that are wired in and safe to run. style_change/timelapse are
# left out until their prerequisite data (embeddings, timelapse downloads)
# exists -- see analyzers/style_change.py and scrapers/twitter.fetch_timelapse_media.
ANALYZERS: list = [account_age, deletion, posting_frequency]


def _run_scrapers(
    twitter_handle: str,
    gelbooru_tag: str | None = None,
    pixiv_id: str | None = None,
    pixiv_username: str | None = None,
    etsy_shop: str | None = None,
) -> Artist:
    """Call every scraper for this handle and merge results into one Artist.

    First resolves the Twitter handle to platform-specific identifiers via
    handle_resolver.resolve(). Explicit platform identifiers can be provided
    to override/skip resolver discovery. Each scraper is then called with the
    resolved handle (falling back to the original Twitter handle if not found).

    Each scraper module already fails soft (partial Account, empty images)
    on lookup failure, so a source being unavailable for this artist doesn't
    stop the others from running.

    Args:
        twitter_handle: The Twitter/X username (without @) to scrape
        gelbooru_tag: Optional Gelbooru artist tag (if different from Twitter handle)
        pixiv_id: Optional Pixiv numeric user ID
        pixiv_username: Optional Pixiv username/handle
        etsy_shop: Optional Etsy shop name

    Returns:
        Artist object containing consolidated accounts and images from all scrapers
    """
    # Resolve the Twitter handle to platform-specific identifiers
    try:
        resolved = handle_resolver.resolve(
            twitter_handle=twitter_handle,
            gelbooru_tag=gelbooru_tag,
            pixiv_id=pixiv_id,
            pixiv_username=pixiv_username,
            etsy_shop=etsy_shop,
        )
    except Exception:
        logger.exception("pipeline: handle_resolver.resolve failed for @%s", twitter_handle)
        resolved = None

    if resolved:
        logger.info(
            "pipeline: resolved @%s -> pixiv_id=%s, pixiv_username=%s, gelbooru_tag=%s, etsy_shop=%s",
            twitter_handle,
            resolved.pixiv_id,
            resolved.pixiv_username,
            resolved.gelbooru_tag,
            resolved.etsy_shop,
        )
    else:
        logger.warning("pipeline: resolver failed, using fallback handles for @%s", twitter_handle)

    accounts = []
    images = []

    # Define scraper order and the handle to use for each
    if resolved:
        scraper_config = [
            (twitter, resolved.twitter_handle, "twitter"),
            (wayback, resolved.twitter_handle, "wayback"),
            (gelbooru, resolved.gelbooru_tag or twitter_handle, "gelbooru"),
            (pixiv, resolved.pixiv_id or resolved.pixiv_username or twitter_handle, "pixiv"),
            (etsy, resolved.etsy_shop or twitter_handle, "etsy"),
        ]
    else:
        scraper_config = [
            (twitter, twitter_handle, "twitter"),
            (wayback, twitter_handle, "wayback"),
            (gelbooru, twitter_handle, "gelbooru"),
            (pixiv, twitter_handle, "pixiv"),
            (etsy, twitter_handle, "etsy"),
        ]

    for scraper, handle, scraper_name in scraper_config:
        try:
            account, artist_images = scraper.fetch_artist(handle)
        except Exception:
            logger.exception("pipeline: %s.fetch_artist raised for handle %s", scraper_name, handle)
            continue
        logger.info(
            "pipeline: %s -> account=%s, %d image(s)",
            scraper_name, account.profile_url, len(artist_images),
        )
        accounts.append(account)
        images.extend(artist_images)

    return Artist(
        id=str(uuid.uuid4()),
        twitter_handle=twitter_handle,
        gelbooru_tag=resolved.gelbooru_tag if resolved else gelbooru_tag,
        pixiv_id=resolved.pixiv_id if resolved else pixiv_id,
        pixiv_username=resolved.pixiv_username if resolved else pixiv_username,
        etsy_shop=resolved.etsy_shop if resolved else etsy_shop,
        accounts=accounts,
        images=images,
    )


def _run_analyzers(artist: Artist) -> list[Finding]:
    """Run all enabled analyzers on the given artist and collect findings.

    Analyzers that raise NotImplementedError are skipped (for unfinished features).
    Other exceptions are logged and the analyzer is skipped to prevent one
    failing analyzer from stopping the entire pipeline.

    Args:
        artist: The Artist object to analyze

    Returns:
        List of Finding objects produced by all analyzers
    """
    findings: list[Finding] = []
    for analyzer in ANALYZERS:
        analyzer_name = analyzer.__name__
        try:
            analyzer_findings = analyzer.analyze(artist)
        except NotImplementedError:
            logger.debug("pipeline: %s not implemented yet, skipping", analyzer_name)
            continue
        except Exception:
            logger.exception("pipeline: %s.analyze raised", analyzer_name)
            continue
        logger.info("pipeline: %s -> %d finding(s)", analyzer_name, len(analyzer_findings))
        findings.extend(analyzer_findings)
    return findings


def run(
    twitter_handle: str,
    gelbooru_tag: str | None = None,
    pixiv_id: str | None = None,
    pixiv_username: str | None = None,
    etsy_shop: str | None = None,
) -> Dossier:
    """Execute the full pipeline for a given Twitter handle.

    This is the main entry point that orchestrates the entire process:
    1. Run all scrapers to collect artist accounts and images
    2. Run all analyzers on the collected data to generate findings
    3. Return a Dossier containing the artist and their findings

    Args:
        twitter_handle: The Twitter/X username (without @) to process
        gelbooru_tag: Optional Gelbooru artist tag (may differ from Twitter handle)
        pixiv_id: Optional Pixiv numeric user ID
        pixiv_username: Optional Pixiv username/handle
        etsy_shop: Optional Etsy shop name

    Returns:
        Dossier object containing the artist profile and analysis findings
    """
    logger.info("pipeline: starting run for @%s", twitter_handle)
    artist = _run_scrapers(
        twitter_handle=twitter_handle,
        gelbooru_tag=gelbooru_tag,
        pixiv_id=pixiv_id,
        pixiv_username=pixiv_username,
        etsy_shop=etsy_shop,
    )
    findings = _run_analyzers(artist)
    logger.info(
        "pipeline: finished @%s -- %d account(s), %d image(s), %d finding(s)",
        twitter_handle, len(artist.accounts), len(artist.images), len(findings),
    )
    return Dossier(artist=artist, findings=findings)


__all__ = ["run"]
