from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

@dataclass(frozen=True)
class Image:
    """Represents an image found on a platform.

    Attributes:
        url: The URL where the image is hosted
        upload_date: When the image was uploaded (if known)
        platform: The platform where the image was found (e.g., 'twitter', 'gelbooru')
        is_deleted: Whether the image has been deleted from its original platform
        hash_str: Perceptual hash of the image for comparison purposes
        embedding: Vector embedding of the image for similarity detection
    """
    url: str
    upload_date: Optional[datetime]
    platform: str
    is_deleted: bool = False
    hash_str: Optional[str] = None
    embedding: Optional[List[float]] = None

@dataclass(frozen=True)
class Account:
    """Represents a social media/account profile on a platform.

    Attributes:
        platform: The platform name (e.g., 'twitter', 'instagram')
        handle: The username/handle on the platform
        created_at: When the account was created (if known)
        profile_url: URL to the account's profile page
    """
    platform: str
    handle: str
    created_at: Optional[datetime]
    profile_url: str

@dataclass(frozen=True)
class Artist:
    """Represents an artist being investigated for potential AI art tracing.

    Attributes:
        id: Internal UUID for the artist record
        twitter_handle: Primary Twitter handle used for lookups
        gelbooru_tag: Optional Gelbooru artist tag (may differ from Twitter handle)
        pixiv_id: Optional Pixiv numeric user ID
        pixiv_username: Optional Pixiv username/handle
        etsy_shop: Optional Etsy shop name
        accounts: List of accounts found across various platforms
        images: List of images associated with the artist
    """
    id: str  # internal UUID
    twitter_handle: str  # primary look up key
    gelbooru_tag: Optional[str] = None
    pixiv_id: Optional[str] = None
    pixiv_username: Optional[str] = None
    etsy_shop: Optional[str] = None
    accounts: List[Account] = field(default_factory=list)
    images: List[Image] = field(default_factory=list)

__all__ = ["Image", "Account", "Artist"]