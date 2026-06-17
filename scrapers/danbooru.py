import requests, imagehash
from models import Account, Image, Artist
from PIL import Image as PILImage

db_main = "https://danbooru.donmai.us"
db_test = "https://testbooru.donmai.us"

def fetch_artist(artist_name) -> tuple[Account, list[Image]]:
    url = f"{db_test}/artists.json?search[name]={artist_name}"
    response = requests.get(url)

    if (response.status_code != 200):
        raise Exception(f"Failed to fetch artist: {response.status_code}")

    data = response.json()

    if len(data) == 0:
        raise Exception(f"Artist not found: {artist_name}")

    artist_data = data[0]
    account = Account(
        platform="danbooru",
        handle=artist_data.get("name"),
        created_at=artist_data.get("created_at"),
        profile_url=f"{db_test}/posts?tags={artist_data.get("name")}"
    )

    images = []
    for image_data in artist_data.get("images", []):
        image = Image(
            url=image_data["file_url"],
            upload_date=None,
            platform="danbooru",
            hash = phash
        )
        images.append(image)

    return account, images

