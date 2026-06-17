from dataclasses import dataclass
from datetime import datetime

@dataclass
class Image:
    url: str
    upload_date: datetime | None
    platform: str
    is_deleted: bool = False
    hash: str | None = None

@dataclass
class Account:
    platform: str
    handle: str
    created_at: datetime | None
    profile_url: str

@dataclass
class Artist:
    id: str # internal UUID
    twitter_handle: str # primary look up key
    accounts: list[Account]
    images: list[Image]

__all__ = ["Image", "Account", "Artist"]