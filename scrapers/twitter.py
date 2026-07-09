import logging
import random
import re
import time
from datetime import datetime
from io import BytesIO
from typing import Tuple, List, Set, Optional

import imagehash
import requests
from playwright.sync_api import sync_playwright
from PIL import Image as PILImage

from models import Account, Image

logger = logging.getLogger(__name__)

# Twitter/X meta tag selectors for SSR data
META_SELECTORS = {
    'username': 'meta[name="twitter:creator"]',
    'display_name': 'meta[property="og:title"]',
    'join_date': 'meta[name="twitter:data2"]',
    'tweet_count': 'meta[name="twitter:data1"]',
    'description': 'meta[name="description"]',
}

# Image selectors - Twitter virtualizes timeline, so we collect at each scroll
TWEET_MEDIA_SELECTORS = [
    'img[src*="pbs.twimg.com/media"]',
    'div[data-testid="tweetPhoto"] img',
    'div[data-testid="videoPlayer"] video',
]

MAX_SCROLL_ATTEMPTS = 10
SCROLL_PAUSE_MIN = 1.0
SCROLL_PAUSE_MAX = 2.0


def _parse_join_date(raw_text: str | None) -> datetime | None:
    """Parse a Twitter/X join date string into a datetime object.

    Args:
        raw_text: Raw text from the join date element, or None

    Returns:
        Parsed datetime object or None if parsing fails
    """
    if not raw_text:
        return None

    cleaned = re.sub(r"\s+", " ", raw_text).strip()
    # Common formats: "February 2010", "Joined February 2010", etc.
    formats = (
        "%B %Y",           # February 2010
        "Joined %B %Y",    # Joined February 2010
        "%b %Y",           # Feb 2010
        "Joined %b %Y",    # Joined Feb 2010
    )
    for fmt in formats:
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return None


def _parse_tweet_datetime(raw_datetime: str | None) -> datetime | None:
    """Parse a tweet timestamp string into a datetime object.

    Args:
        raw_datetime: Datetime string from tweet, or None

    Returns:
        Parsed datetime object or None if parsing fails
    """
    if not raw_datetime:
        return None

    try:
        return datetime.fromisoformat(raw_datetime.replace("Z", "+00:00"))
    except ValueError:
        return None


def _extract_profile_from_meta(page) -> tuple[str | None, str | None, datetime | None]:
    """Extract profile info from meta tags (SSR data).

    Returns:
        Tuple of (handle, display_name, joined_at)
    """
    handle = None
    display_name = None
    joined_at = None

    # Get handle from twitter:creator meta tag
    creator_el = page.query_selector('meta[name="twitter:creator"]')
    if creator_el:
        content = creator_el.get_attribute("content")
        if content and content.startswith("@"):
            handle = content[1:]  # Remove @ prefix

    # Get display name from og:title
    og_title_el = page.query_selector('meta[property="og:title"]')
    if og_title_el:
        content = og_title_el.get_attribute("content")
        if content:
            # Format: "Skade (@skadels) on X"
            match = re.match(r"^(.+?)\s*\(@(\w+)\)\s+on\s+X$", content)
            if match:
                display_name = match.group(1).strip()
                if not handle:
                    handle = match.group(2)
            else:
                display_name = content

    # Get join date from twitter:data2
    join_date_el = page.query_selector('meta[name="twitter:data2"]')
    if join_date_el:
        content = join_date_el.get_attribute("content")
        if content:
            joined_at = _parse_join_date(content)

    return handle, display_name, joined_at


def _collect_images_from_current_dom(page, seen_urls: set[str]) -> list[Image]:
    """Pull images out of whatever tweet articles are currently mounted in the DOM.

    X (Twitter) virtualizes its timeline: tweets (and their images) get unmounted
    from the DOM once they scroll out of view. Querying only once, after all
    scrolling is done, misses everything that was mounted-then-unmounted along
    the way. Calling this once per scroll step and accumulating by URL avoids
    that issue.

    Args:
        page: Playwright page object
        seen_urls: Set of image URLs already processed

    Returns:
        List of Image objects found in the current DOM state
    """
    new_images: list[Image] = []
    tweets = page.query_selector_all("article")
    logger.debug("twitter: %d <article> tweets currently mounted", len(tweets))

    for tweet in tweets:
        time_el = tweet.query_selector("time")
        posted_at = _parse_tweet_datetime(
            time_el.get_attribute("datetime") if time_el is not None else None
        )

        # Try multiple selectors for media
        for selector in TWEET_MEDIA_SELECTORS:
            media_elements = tweet.query_selector_all(selector)
            for media in media_elements:
                img_url = media.get_attribute("src") or media.get_attribute("poster")
                if not img_url or "twimg.com" not in img_url or img_url in seen_urls:
                    continue
                # Skip profile images and avatars
                if "profile_images" in img_url or "profile_banners" in img_url:
                    continue
                seen_urls.add(img_url)

                try:
                    response = requests.get(img_url, timeout=20)
                    response.raise_for_status()
                except Exception:
                    logger.exception("twitter: failed to download image %s", img_url)
                    continue

                time.sleep(random.uniform(0.25, 0.75))

                try:
                    hash_str = str(
                        imagehash.phash(
                            PILImage.open(BytesIO(response.content)).convert("RGB")
                        )
                    )
                except Exception:
                    logger.exception("twitter: failed to hash image %s", img_url)
                    continue

                new_images.append(
                    Image(url=img_url, upload_date=posted_at, platform="twitter", hash_str=hash_str)
                )

    return new_images


def fetch_artist(username: str) -> tuple[Account, list[Image]]:
    """Fetch artist information and images from Twitter/X.

    Args:
        username: The Twitter/X username (without @) to fetch

    Returns:
        Tuple containing (Account, List[Image]) for the artist.
        If an error occurs during scraping, returns account with empty images list.
    """
    profile_url = f"https://x.com/{username}"
    account = Account(
        platform="twitter",
        handle=username,
        created_at=None,
        profile_url=profile_url,
    )
    images: list[Image] = []
    seen_urls: set[str] = set()

    with sync_playwright() as p:
        browser = None
        try:
            logger.info("twitter: launching browser for @%s", username)
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            # Set a realistic user agent
            page.set_extra_http_headers({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            })

            page.goto(profile_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_load_state("domcontentloaded")

            # Wait for React to hydrate - this is crucial for data-testid elements to appear
            page.wait_for_timeout(5000)

            # Extract profile info from meta tags (SSR) - works even if React doesn't hydrate
            handle, display_name, joined_at = _extract_profile_from_meta(page)

            if not handle:
                handle = username
            if not display_name:
                display_name = handle

            if joined_at is None:
                logger.warning("twitter: could not parse a join date for @%s", username)

            account = Account(
                platform="twitter",
                handle=display_name,
                created_at=joined_at,
                profile_url=profile_url,
            )

            # Try to find tweets - wait for articles to appear
            try:
                page.wait_for_selector("article", timeout=15000)
            except Exception:
                logger.warning(
                    "twitter: no <article> tweets appeared for @%s within 15s -- "
                    "empty timeline, private account, or still loading",
                    username,
                )

            # Collect images at every scroll step
            images.extend(_collect_images_from_current_dom(page, seen_urls))

            last_height = page.evaluate("document.body.scrollHeight")
            for attempt in range(MAX_SCROLL_ATTEMPTS):
                page.mouse.wheel(0, 3000)
                time.sleep(random.uniform(SCROLL_PAUSE_MIN, SCROLL_PAUSE_MAX))

                images.extend(_collect_images_from_current_dom(page, seen_urls))

                new_height = page.evaluate("document.body.scrollHeight")
                if new_height <= last_height:
                    logger.debug("twitter: page height stopped growing after %d scrolls", attempt + 1)
                    break
                last_height = new_height

            logger.info("twitter: %d images collected for @%s", len(images), username)
        except Exception:
            logger.exception("twitter: scrape failed for @%s", username)
            return account, images
        finally:
            if browser is not None:
                browser.close()

    return account, images