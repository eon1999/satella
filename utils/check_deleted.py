# a file is deleted if it exists on one platform but not on another or if it is marked as deleted
# on one platform but not on another

# under construction

from typing import List, Dict
from models import Account, Image, Artist


def check_deleted(artist: Artist) -> list[Image]:
    """Check for images that appear to be deleted based on cross-platform consistency.

    An image is considered deleted if:
    1. It is marked as deleted (is_deleted=True) on one platform but not another, OR
    2. It exists on one platform but is completely missing from another platform

    Args:
        artist: Artist object containing images from various platforms

    Returns:
        List of images that show evidence of deletion
    """
    deleted_images = []
    for image in artist.images:
        if image.is_deleted:
            deleted_images.append(image)
        else:
            # TODO: Implement cross-platform deletion detection
            # This would involve checking if the same image (by hash) appears
            # on some platforms but is missing from others
            pass

    return deleted_images


def group_images(images: list[Image]) -> dict[str, list[Image]]:
    """Group images by hash similarity for deduplication and comparison.

    Groups images by their perceptual hash to identify duplicates or
    similar images across different platforms.

    Args:
        images: List of Image objects to group

    Returns:
        Dictionary mapping hash strings to lists of images with that hash
        (images with None hash are excluded from grouping)
    """
    # group by hash similarity
    grouped_images = {}

    for image in images:
        if image.hash_str is None:
            continue
        # TODO: Implement actual grouping logic
        # This would group similar hashes, not just exact matches
        if image.hash_str not in grouped_images:
            grouped_images[image.hash_str] = []
        grouped_images[image.hash_str].append(image)

    return grouped_images


__all__ = ["check_deleted", "group_images"]