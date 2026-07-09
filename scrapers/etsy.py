# under construction
# Etsy has no handle-based artist lookup — a shop URL first needs to be
# resolved from the artist's twitter bio/pinned tweet/link-in-description.
# Once resolved, listing photos + upload dates can be pulled via Etsy's
# Open API (requires ETSY_API_KEY in .env, not yet configured).

from typing import Tuple, List
from models import Account, Image


def fetch_artist(shop_name: str) -> tuple[Account, list[Image]]:
    """Fetch Etsy shop information (placeholder implementation).

    Note: This function is currently under construction. Etsy does not
    provide direct handle-based artist lookup - a shop URL must first be
    resolved from the artist's external profiles (Twitter bio, etc.).
    Once ETSY_API_KEY is configured in .env, this function will be able
    to fetch actual listing photos and upload dates via Etsy's Open API.

    Args:
        shop_name: The Etsy shop name to look up

    Returns:
        Tuple containing (Account, empty List[Image]) - images are not
        yet implemented due to missing API key and lookup mechanism.
    """
    account = Account(
        platform="etsy",
        handle=shop_name,
        created_at=None,
        profile_url=f"https://www.etsy.com/shop/{shop_name}",
    )
    return account, []


__all__ = ["fetch_artist"]
