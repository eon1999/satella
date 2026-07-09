import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional
from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

@dataclass
class ResolvedHandles:
    twitter_handle: str
    pixiv_id: Optional[str] = None
    pixiv_username: Optional[str] = None
    gelbooru_tag: Optional[str] = None
    etsy_shop: Optional[str] = None
    website_urls: List[str] = field(default_factory=list)
    raw_bio: Optional[str] = None


def _extract_profile_from_meta(page) -> tuple[str | None, str | None, str | None, str | None]:
    """Extract profile info from meta tags (SSR data).

    Returns:
        Tuple of (handle, display_name, bio_text, website_url)
    """
    handle = None
    display_name = None
    bio_text = None
    website_url = None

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

    # Get bio/description
    desc_el = page.query_selector('meta[name="description"]')
    if desc_el:
        bio_text = desc_el.get_attribute("content")

    # Get website URL from og:url or twitter:url
    for meta_name in ['property="og:url"', 'name="twitter:url"']:
        url_el = page.query_selector(f'meta[{meta_name}]')
        if url_el:
            website_url = url_el.get_attribute("content")
            if website_url:
                break

    return handle, display_name, bio_text, website_url


def _extract_identifiers_from_text(text: str) -> dict[str, str]:
    """Extract platform-specific identifiers from text using regex."""
    result = {}

    # Pixiv: pixiv.net/users/(\d+) or pixiv.net/@([\w-]+)
    pixiv_id_match = re.search(r'pixiv\.net/(?:en/)?users?/(\d+)', text)
    if pixiv_id_match:
        result['pixiv_id'] = pixiv_id_match.group(1)
    else:
        pixiv_username_match = re.search(r'pixiv\.net/@([\w-]+)', text)
        if pixiv_username_match:
            result['pixiv_username'] = pixiv_username_match.group(1)

    # Gelbooru: gelbooru.com/index.php?page=post&s=list&tags=([^&]+)
    gelbooru_match = re.search(r'gelbooru\.com/index\.php\?page=post&s=list&tags=([^&]+)', text)
    if gelbooru_match:
        result['gelbooru_tag'] = gelbooru_match.group(1)

    # Danbooru: danbooru.donmai.us/posts?tags=([^&]+)
    # REMOVED: Danbooru support deprecated in favor of Gelbooru

    # Etsy: etsy.com/shop/([\w-]+)
    etsy_match = re.search(r'etsy\.com/shop/([\w-]+)', text)
    if etsy_match:
        result['etsy_shop'] = etsy_match.group(1)

    return result


def resolve(
    twitter_handle: str,
    gelbooru_tag: str | None = None,
    pixiv_id: str | None = None,
    pixiv_username: str | None = None,
    etsy_shop: str | None = None,
) -> ResolvedHandles:
    """
    Resolve a Twitter handle to platform-specific identifiers by scraping the Twitter profile.
    Explicit platform identifiers can be provided to override/skip resolver discovery.

    Returns a ResolvedHandles object with discovered identifiers.
    """
    logger.info("handle_resolver: resolving @%s", twitter_handle)

    # Initialize result with twitter handle and any explicit platform identifiers
    result = ResolvedHandles(
        twitter_handle=twitter_handle,
        gelbooru_tag=gelbooru_tag,
        pixiv_id=pixiv_id,
        pixiv_username=pixiv_username,
        etsy_shop=etsy_shop,
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            try:
                profile_url = f"https://x.com/{twitter_handle}"
                page.goto(profile_url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_load_state("domcontentloaded")

                # Wait for React to hydrate
                page.wait_for_timeout(5000)

                # Extract profile info from meta tags (SSR) - works even if React doesn't hydrate
                handle, display_name, bio_text, website_url = _extract_profile_from_meta(page)

                if not handle:
                    logger.warning("handle_resolver: profile not found or suspended for @%s", twitter_handle)
                    return result

                if bio_text:
                    result.raw_bio = bio_text

                # Extract platform identifiers from bio text (only fill if not explicitly provided)
                if bio_text:
                    identifiers = _extract_identifiers_from_text(bio_text)
                    if not result.pixiv_id:
                        result.pixiv_id = identifiers.get('pixiv_id')
                    if not result.pixiv_username:
                        result.pixiv_username = identifiers.get('pixiv_username')
                    if not result.gelbooru_tag:
                        result.gelbooru_tag = identifiers.get('gelbooru_tag')
                    if not result.etsy_shop:
                        result.etsy_shop = identifiers.get('etsy_shop')

                # Also check website URL in bio
                if website_url:
                    identifiers = _extract_identifiers_from_text(website_url)
                    if not result.pixiv_id:
                        result.pixiv_id = identifiers.get('pixiv_id')
                    if not result.pixiv_username:
                        result.pixiv_username = identifiers.get('pixiv_username')
                    if not result.gelbooru_tag:
                        result.gelbooru_tag = identifiers.get('gelbooru_tag')
                    if not result.etsy_shop:
                        result.etsy_shop = identifiers.get('etsy_shop')

                    if website_url.startswith("http"):
                        result.website_urls.append(website_url)

                # Extract any additional URLs from bio
                if bio_text:
                    url_pattern = r'https?://[^\s]+'
                    urls = re.findall(url_pattern, bio_text)
                    for url in urls:
                        if url not in result.website_urls:
                            result.website_urls.append(url)

                logger.info(
                    "handle_resolver: @%s -> pixiv_id=%s, pixiv_username=%s, gelbooru_tag=%s, etsy_shop=%s, website_urls=%d",
                    twitter_handle, result.pixiv_id, result.pixiv_username, result.gelbooru_tag, result.etsy_shop, len(result.website_urls)
                )
            finally:
                browser.close()
    except Exception:
        logger.exception("handle_resolver: failed to resolve @%s", twitter_handle)

    return result