import random
import os
import time
from datetime import datetime
from io import BytesIO
from typing import Tuple, List, Optional

import imagehash
import requests
from PIL import Image as PILImage
from pixivpy3 import AppPixivAPI

from models import Account, Image


MAX_ILLUST_PAGE_ATTEMPTS = 10
REQUEST_DELAY_RANGE = (0.3, 0.9)
PAGE_DELAY_RANGE = (0.8, 1.6)


def _sleep_jitter(delay_range: tuple[float, float]) -> None:
    """Sleep for a random duration within the specified range.

    Args:
        delay_range: Tuple of (min_seconds, max_seconds) to sleep
    """
    time.sleep(random.uniform(*delay_range))


def _parse_pixiv_datetime(value: str | None) -> datetime | None:
    """Parse a datetime string from Pixiv API.

    Args:
        value: Datetime string from Pixiv API response (may be None)

    Returns:
        Parsed datetime object or None if parsing fails
    """
    if not value:
        return None

    normalized_value = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized_value)
    except ValueError:
        return None


def _build_partial_account(artist_name: str, profile_url: str) -> Account:
    """Build a basic Account object for Pixiv.

    Args:
        artist_name: The artist name/handle
        profile_url: URL to the artist's profile

    Returns:
        Account object with basic information
    """
    return Account(
        platform="pixiv",
        handle=artist_name,
        created_at=None,
        profile_url=profile_url,
    )


def _get_pixiv_credentials() -> tuple[str, str] | None:
    """Get Pixiv credentials from environment variables.

    Returns:
        Tuple of (username, password) if both are set, None otherwise
    """
    username = os.getenv("PIXIV_USERNAME")
    password = os.getenv("PIXIV_PASSWORD")
    if not username or not password:
        return None

    return username, password


def _hash_image(image_url: str) -> str | None:
    """Download and compute perceptual hash of an image.

    Args:
        image_url: URL of the image to hash

    Returns:
        String representation of the perceptual hash, or None if failed
    """
    try:
        response = requests.get(image_url, timeout=20)
        response.raise_for_status()
        image = PILImage.open(BytesIO(response.content)).convert("RGB")
        return str(imagehash.phash(image))
    except Exception:
        return None


MAX_ILLUST_PAGE_ATTEMPTS = 10
REQUEST_DELAY_RANGE = (0.3, 0.9)
PAGE_DELAY_RANGE = (0.8, 1.6)


def _sleep_jitter(delay_range: tuple[float, float]) -> None:
    """Sleep for a random duration within the specified range.

    Args:
        delay_range: Tuple of (min_seconds, max_seconds) to sleep
    """
    time.sleep(random.uniform(*delay_range))


def fetch_artist(artist_name: str) -> tuple[Account, list[Image]]:
    """Fetch artist information and images from Pixiv.

    Args:
        artist_name: The artist name to search for on Pixiv

    Returns:
        Tuple containing (Account, List[Image]) for the artist.
        If credentials are missing or artist not found, returns account with empty images list.
    """
    api = AppPixivAPI()
    account = _build_partial_account(
        artist_name,
        f"https://www.pixiv.net/en/users/{artist_name}",
    )
    images: list[Image] = []

    try:
        credentials = _get_pixiv_credentials()
        if credentials is None:
            return account, images

        username, password = credentials
        api.login(username, password)
        _sleep_jitter(REQUEST_DELAY_RANGE)

        result = api.search_user(artist_name)
        user_previews = result.get("user_previews") or []
        if not user_previews:
            return account, images

        artist_data = user_previews[0]
        user_data = artist_data.get("user", artist_data)
        artist_id = user_data.get("id") or user_data.get("user_id")
        artist_handle = user_data.get("name") or artist_name

        if artist_id is None:
            return account, images

        account = Account(
            platform="pixiv",
            handle=artist_handle,
            created_at=None,
            profile_url=f"https://www.pixiv.net/en/users/{artist_id}",
        )

        offset: str | None = None
        for _ in range(MAX_ILLUST_PAGE_ATTEMPTS):
            works = api.user_illusts(artist_id, offset=offset)
            for work in works.get("illusts") or []:
                image_url = (work.get("image_urls") or {}).get("large")
                if not image_url:
                    continue

                image = Image(
                    url=image_url,
                    upload_date=_parse_pixiv_datetime(work.get("create_date")),
                    platform="pixiv",
                    hash_str=_hash_image(image_url),
                )
                images.append(image)
                _sleep_jitter(REQUEST_DELAY_RANGE)

            next_url = works.get("next_url")
            next_params = api.parse_qs(next_url)
            if not next_params:
                break

            offset = next_params.get("offset")
            if not offset:
                break

            _sleep_jitter(PAGE_DELAY_RANGE)

    except Exception:
        return account, images

    return account, images


__all__ = ["fetch_artist"]