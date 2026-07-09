import logging
import os
from datetime import datetime
from io import BytesIO
from typing import Dict, List, Optional, Tuple

import cloudscraper
import imagehash
import requests
from PIL import Image as PILImage

from models import Account, Image

logger = logging.getLogger(__name__)

GELBOORU_BASE = "https://gelbooru.com"
POSTS_LIMIT = 40

# Gelbooru sits behind Cloudflare. cloudscraper solves the JS-challenge page.
_scraper = cloudscraper.create_scraper()
_scraper.headers.update(
    {
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": f"{GELBOORU_BASE}/",
    }
)


def _parse_gelbooru_datetime(value: Optional[str]) -> Optional[datetime]:
    """Parse a Gelbooru datetime string into a datetime object.

    Args:
        value: Datetime string from Gelbooru API, or None

    Returns:
        Parsed datetime object or None if parsing fails
    """
    if not value:
        return None
    try:
        # Gelbooru returns dates in format: "2023-01-01 00:00:00"
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        logger.exception("gelbooru: failed to parse datetime %s", value)
        return None


def _auth_params() -> Dict[str, str]:
    """Get authentication parameters for Gelbooru API.

    Gelbooru's API accepts optional api_key and user_id for higher rate limits.

    Returns:
        Dictionary containing api_key and user_id if both are available,
        otherwise empty dictionary
    """
    api_key = os.getenv("GELBOORU_API_KEY")
    user_id = os.getenv("GELBOORU_USER_ID")  # Note: Gelbooru uses user_id, not user_id
    if api_key and user_id:
        return {"api_key": api_key, "user_id": user_id}
    return {}


def _hash_image(image_url: str) -> Optional[str]:
    """Download and compute perceptual hash of an image.

    Args:
        image_url: URL of the image to hash

    Returns:
        String representation of the perceptual hash, or None if hashing fails
    """
    try:
        response = requests.get(image_url, timeout=20)
        response.raise_for_status()
        image = PILImage.open(BytesIO(response.content)).convert("RGB")
        return str(imagehash.phash(image))
    except Exception:
        logger.exception("gelbooru: failed to hash image %s", image_url)
        return None


def fetch_artist(artist_name: str) -> Tuple[Account, List[Image]]:
    """Look up posts by tag on Gelbooru and pull images.

    Note: Gelbooru doesn't have an artist lookup endpoint like Danbooru.
    We search posts directly by tag (using the Twitter handle as tag).

    Args:
        artist_name: The artist name/tag to search for on Gelbooru

    Returns:
        Tuple containing (Account, List[Image]) for the artist.
        If no posts are found or an error occurs, returns an Account
        with empty images list.
    """
    # Gelbooru doesn't have artist metadata, so we create a basic account
    account = Account(
        platform="gelbooru",
        handle=artist_name,
        created_at=None,
        profile_url=f"{GELBOORU_BASE}/index.php?page=post&s=list&tags={artist_name}",
    )
    images: List[Image] = []

    auth_params = _auth_params()
    if not auth_params:
        logger.warning(
            "gelbooru: no GELBOORU_API_KEY/GELBOORO_USER_ID pair set -- "
            "requesting anonymously, which may be rate-limited"
        )

    try:
        posts_response = _scraper.get(
            f"{GELBOORU_BASE}/index.php",
            params={
                "page": "dapi",
                "s": "post",
                "q": "index",
                "tags": artist_name,
                "limit": POSTS_LIMIT,
                "json": 1,
                **auth_params,
            },
            timeout=20,
        )
        posts_response.raise_for_status()
        posts_data = posts_response.json()
    except Exception:
        logger.exception("gelbooru: posts lookup failed for tag %s", artist_name)
        return account, images

    # Gelbooru returns a list of posts directly (not wrapped in a "post" key)
    posts = posts_data if isinstance(posts_data, list) else []

    logger.info("gelbooru: %d posts found for tag %s", len(posts), artist_name)

    for post in posts:
        # Gelbooru post structure: {'id': '123', 'tags': '...', ' , ' , 'created_at': '...', 'file_url': '...'}
        file_url = post.get("file_url")
        if not file_url:
            continue

        hash_str = _hash_image(file_url)
        if hash_str is None:
            continue

        images.append(
            Image(
                url=file_url,
                upload_date=_parse_gelbooru_datetime(post.get("created_at")),
                platform="gelbooru",
                hash_str=hash_str,
            )
        )

    return account, images


__all__ = ["fetch_artist"]