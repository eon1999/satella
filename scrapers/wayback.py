import logging
import re
from datetime import datetime
from io import BytesIO
from typing import List, Optional, Set, Tuple

import imagehash
import requests
from PIL import Image as PILImage

from models import Account, Image

logger = logging.getLogger(__name__)

CDX_API = "https://web.archive.org/cdx/search/cdx"
AVAILABILITY_API = "https://archive.org/wayback/available"

# CDX queries with collapse=digest ask archive.org to do server-side
# deduplication across every matching snapshot, which is a known source of
# slow/hanging responses on busier URLs -- a real run timed out at 30s even
# over https with the TLS handshake completing fine (i.e. archive.org was
# reachable, just slow to compute the response). Deduping client-side
# instead and giving the request more time is more reliable than trying to
# guess a "safe" timeout for a query whose server-side cost we don't control.
REQUEST_TIMEOUT = 60

# archive.org has been seen throttling/slow-walking requests with no
# identifying User-Agent -- send a descriptive one rather than the default
# python-requests string.
HEADERS = {"User-Agent": "SatellaResearchBot/0.1 (contact: dangv4co@gmail.com)"}

# Snapshots are pages (HTML), not individual images -- we fetch a bounded
# number of archived media-tab pages and pull image URLs out of the markup,
# rather than trying to CDX-query for images directly (twimg.com media URLs
# don't carry the handle, so there's no direct way to query for "this
# artist's archived images").
MAX_SNAPSHOTS_TO_INSPECT = 3
MAX_IMAGES_PER_SNAPSHOT = 20
TWIMG_IMAGE_PATTERN = re.compile(r'https?://pbs\.twimg\.com/media/[^"\'\s\\]+')


def _parse_cdx_timestamp(timestamp: str) -> datetime | None:
    """Parse a CDX timestamp string into a datetime object.

    Args:
        timestamp: Timestamp string in YYYYMMDDHHMMSS format from CDX API

    Returns:
        Parsed datetime object or None if parsing fails
    """
    try:
        return datetime.strptime(timestamp, "%Y%m%d%H%M%S")
    except ValueError:
        return None


def _hash_image(image_url: str) -> str | None:
    """Download and compute perceptual hash of an image.

    Args:
        image_url: URL of the image to hash

    Returns:
        String representation of the perceptual hash, or None if hashing fails
    """
    try:
        response = requests.get(image_url, timeout=REQUEST_TIMEOUT, headers=HEADERS)
        response.raise_for_status()
        image = PILImage.open(BytesIO(response.content)).convert("RGB")
        return str(imagehash.phash(image))
    except Exception:
        logger.exception("wayback: failed to hash image %s", image_url)
        return None


def _dedupe_snapshot_rows(rows: list[list[str]]) -> list[list[str]]:
    """Remove duplicate snapshots, keeping only the first occurrence of each URL.

    This is a client-side alternative to using collapse=digest in CDX queries,
    which can cause slow/hanging responses on busy URLs.

    Args:
        rows: List of [timestamp, original_url] pairs from CDX API response

    Returns:
        List of [timestamp, original_url] pairs with duplicates removed
    """
    seen: set[str] = set()
    deduped: list[list[str]] = []
    for timestamp_str, original_url in rows:
        if original_url in seen:
            continue
        seen.add(original_url)
        deduped.append([timestamp_str, original_url])
    return deduped


def fetch_artist(twitter_handle: str) -> tuple[Account, list[Image]]:
    """Find archived snapshots of a Twitter handle's media tab and hash images.

    The resulting Image.hash_str values are used by analyzers/deletion.py to
    match archived images against live ones by perceptual hash, enabling
    detection of deleted images.

    Args:
        twitter_handle: The Twitter/X username (without @) to search for

    Returns:
        Tuple containing (Account, List[Image]) for the artist.
        If no snapshots are found or an error occurs, returns account with empty images list.
    """
    profile_url = f"https://twitter.com/{twitter_handle}"
    account = Account(
        platform="wayback",
        handle=twitter_handle,
        created_at=None,
        profile_url=profile_url,
    )
    images: list[Image] = []

    try:
        response = requests.get(
            CDX_API,
            params={
                "url": f"twitter.com/{twitter_handle}/media",
                "output": "json",
                "fl": "timestamp,original",
                "limit": 100,
            },
            timeout=REQUEST_TIMEOUT,
            headers=HEADERS,
        )
        response.raise_for_status()
        rows = response.json()
    except Exception:
        logger.exception("wayback: CDX lookup failed for @%s", twitter_handle)
        return account, images

    if len(rows) < 2:
        logger.info("wayback: no archived snapshots found for @%s", twitter_handle)
        return account, images

    snapshot_rows = _dedupe_snapshot_rows(rows[1:])  # rows[0] is the header row
    logger.info("wayback: %d snapshots found for @%s", len(snapshot_rows), twitter_handle)

    # Spread picks across the full history instead of just the most recent,
    # so we have a shot at seeing images from before *and* after a deletion.
    step = max(1, len(snapshot_rows) // MAX_SNAPSHOTS_TO_INSPECT)
    selected_rows = snapshot_rows[::step][:MAX_SNAPSHOTS_TO_INSPECT]

    seen_urls: set[str] = set()
    for timestamp_str, original_url in selected_rows:
        snapshot_time = _parse_cdx_timestamp(timestamp_str)
        snapshot_url = f"https://web.archive.org/web/{timestamp_str}/{original_url}"

        try:
            snapshot_response = requests.get(snapshot_url, timeout=REQUEST_TIMEOUT, headers=HEADERS)
            snapshot_response.raise_for_status()
        except Exception:
            logger.exception("wayback: failed to fetch snapshot %s", snapshot_url)
            continue

        image_urls = set(TWIMG_IMAGE_PATTERN.findall(snapshot_response.text))
        logger.debug("wayback: %d image urls found in snapshot %s", len(image_urls), snapshot_url)

        for image_url in list(image_urls)[:MAX_IMAGES_PER_SNAPSHOT]:
            if image_url in seen_urls:
                continue
            seen_urls.add(image_url)

            hash_str = _hash_image(image_url)
            if hash_str is None:
                continue

            images.append(
                Image(
                    url=image_url,
                    upload_date=snapshot_time,  # approximate: "existed by this snapshot date"
                    platform="wayback",
                    hash_str=hash_str,
                )
            )

    logger.info("wayback: %d images collected for @%s", len(images), twitter_handle)
    return account, images


def snapshot_exists_near(url: str, timestamp: datetime) -> str | None:
    """Check if a URL has an archived snapshot near a given timestamp.

    Used to verify whether a specific tweet/post was archived before it was
    deleted, by looking for the closest available snapshot.

    Args:
        url: The URL to check for archived snapshots
        timestamp: The target datetime to search around

    Returns:
        URL of the closest available snapshot, or None if not found
    """
    try:
        response = requests.get(
            AVAILABILITY_API,
            params={"url": url, "timestamp": timestamp.strftime("%Y%m%d")},
            timeout=REQUEST_TIMEOUT,
            headers=HEADERS,
        )
        response.raise_for_status()
        snapshots = response.json().get("archived_snapshots", {})
        closest = snapshots.get("closest")
        if closest and closest.get("available"):
            return closest.get("url")
    except Exception:
        logger.exception("wayback: availability lookup failed for %s", url)
        return None

    return None


__all__ = ["fetch_artist", "snapshot_exists_near"]
