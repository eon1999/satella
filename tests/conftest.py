"""Shared pytest fixtures and configuration for Satella tests."""

import pytest
from datetime import datetime
from unittest.mock import Mock, MagicMock
from typing import Generator, List, Dict, Any

from models import Artist, Account, Image


# ============================================================================
# Fixtures for Test Data
# ============================================================================

@pytest.fixture
def sample_account() -> Account:
    """Create a sample Account for testing."""
    return Account(
        platform="twitter",
        handle="testartist",
        created_at=datetime(2023, 1, 15, 12, 0, 0),
        profile_url="https://twitter.com/testartist",
    )


@pytest.fixture
def sample_accounts() -> List[Account]:
    """Create a list of sample accounts across platforms."""
    return [
        Account(
            platform="twitter",
            handle="testartist",
            created_at=datetime(2023, 1, 15, 12, 0, 0),
            profile_url="https://twitter.com/testartist",
        ),
        Account(
            platform="danbooru",
            handle="test_artist",
            created_at=datetime(2022, 6, 1, 12, 0, 0),
            profile_url="https://danbooru.donmai.us/posts?tags=test_artist",
        ),
        Account(
            platform="pixiv",
            handle="testartist",
            created_at=datetime(2021, 3, 10, 12, 0, 0),
            profile_url="https://www.pixiv.net/en/users/12345",
        ),
        Account(
            platform="wayback",
            handle="testartist",
            created_at=None,
            profile_url="https://twitter.com/testartist",
        ),
        Account(
            platform="etsy",
            handle="testartist",
            created_at=None,
            profile_url="https://www.etsy.com/shop/testartist",
        ),
    ]


@pytest.fixture
def sample_images() -> List[Image]:
    """Create a list of sample images with various properties."""
    return [
        Image(
            url="https://pbs.twimg.com/media/ABC123.jpg",
            upload_date=datetime(2024, 1, 1, 10, 0, 0),
            platform="twitter",
            is_deleted=False,
            hash_str="abc123def456",
            embedding=None,
        ),
        Image(
            url="https://pbs.twimg.com/media/DEF456.jpg",
            upload_date=datetime(2024, 1, 2, 10, 0, 0),
            platform="twitter",
            is_deleted=False,
            hash_str="def456ghi789",
            embedding=None,
        ),
        Image(
            url="https://danbooru.donmai.us/data/abc123.jpg",
            upload_date=datetime(2024, 1, 1, 10, 0, 0),
            platform="danbooru",
            is_deleted=False,
            hash_str="abc123def456",  # Same hash as first Twitter image
            embedding=None,
        ),
        Image(
            url="https://pixiv.net/img/ghi789.jpg",
            upload_date=datetime(2024, 1, 3, 10, 0, 0),
            platform="pixiv",
            is_deleted=True,
            hash_str="ghi789jkl012",
            embedding=None,
        ),
        Image(
            url="https://web.archive.org/web/20240101/https://pbs.twimg.com/media/JKL012.jpg",
            upload_date=datetime(2024, 1, 1, 10, 0, 0),
            platform="wayback",
            is_deleted=False,
            hash_str="jkl012mno345",  # Unique hash only in Wayback
            embedding=None,
        ),
    ]


@pytest.fixture
def sample_artist(sample_accounts, sample_images) -> Artist:
    """Create a sample Artist with accounts and images."""
    return Artist(
        id="test-uuid-1234",
        twitter_handle="testartist",
        accounts=sample_accounts,
        images=sample_images,
    )


@pytest.fixture
def empty_artist() -> Artist:
    """Create an Artist with no accounts or images."""
    return Artist(
        id="empty-uuid-5678",
        twitter_handle="emptyartist",
        accounts=[],
        images=[],
    )


@pytest.fixture
def mock_datetime(monkeypatch):
    """Mock datetime.now() to return a fixed time for consistent tests."""
    fixed_time = datetime(2024, 6, 15, 12, 0, 0)

    class MockDatetime:
        @classmethod
        def now(cls):
            return fixed_time

        @classmethod
        def utcnow(cls):
            return fixed_time

    # Patch datetime in all analyzer modules where it's used
    import datetime as dt_module
    monkeypatch.setattr(dt_module, "datetime", MockDatetime)

    # Also patch in specific analyzer modules
    monkeypatch.setattr("analyzers.account_age.datetime", MockDatetime)
    # posting_frequency doesn't import datetime directly, it uses datetime objects from images

    return fixed_time


# ============================================================================
# HTTP Response Fixtures
# ============================================================================

@pytest.fixture
def mock_response():
    """Factory for creating mock HTTP responses."""
    def _make_response(
        json_data: Any = None,
        status_code: int = 200,
        text: str = "",
        content: bytes = b"",
        raise_for_status: bool = True,
    ) -> Mock:
        response = Mock()
        response.json.return_value = json_data
        response.status_code = status_code
        response.text = text
        response.content = content
        if raise_for_status and status_code >= 400:
            response.raise_for_status.side_effect = Exception(f"HTTP {status_code}")
        else:
            response.raise_for_status.return_value = None
        return response
    return _make_response


@pytest.fixture
def mock_requests_get(monkeypatch, mock_response):
    """Mock requests.get with configurable responses."""
    responses = {}

    def _get(url, **kwargs):
        if url in responses:
            return responses[url]
        # Default response
        return mock_response({"data": []})

    mock = Mock(side_effect=_get)
    monkeypatch.setattr("requests.get", mock)
    return responses


# ============================================================================
# Playwright Mock Fixtures
# ============================================================================

@pytest.fixture
def mock_playwright_page():
    """Create a mock Playwright page with common methods."""
    page = Mock()

    # Common selectors return mock elements
    mock_element = Mock()
    mock_element.inner_text.return_value = "Test User"
    mock_element.get_attribute.return_value = "https://example.com/image.jpg"
    mock_element.query_selector.return_value = None
    mock_element.query_selector_all.return_value = []

    page.query_selector.return_value = mock_element
    page.query_selector_all.return_value = [mock_element]
    page.wait_for_selector.return_value = None
    page.wait_for_load_state.return_value = None
    page.goto.return_value = None
    page.evaluate.return_value = 1000
    page.mouse.wheel.return_value = None

    return page


@pytest.fixture
def mock_playwright_browser(mock_playwright_page):
    """Create a mock Playwright browser."""
    browser = Mock()
    browser.new_page.return_value = mock_playwright_page
    browser.close.return_value = None
    return browser


@pytest.fixture
def mock_playwright(mock_playwright_browser):
    """Create a mock Playwright context manager."""
    playwright = Mock()
    playwright.chromium.launch.return_value = mock_playwright_browser
    playwright.__enter__ = Mock(return_value=playwright)
    playwright.__exit__ = Mock(return_value=None)
    return playwright


# ============================================================================
# Pixiv API Mock Fixtures
# ============================================================================

@pytest.fixture
def mock_pixiv_api():
    """Create a mock AppPixivAPI instance."""
    api = Mock()

    # Default successful responses
    api.login.return_value = None
    api.search_user.return_value = {
        "user_previews": [{
            "user": {
                "id": "12345",
                "name": "testartist",
            }
        }]
    }
    api.user_illusts.return_value = {
        "illusts": [
            {
                "image_urls": {"large": "https://pixiv.net/img/abc123.jpg"},
                "create_date": "2024-01-01T10:00:00+00:00",
            },
            {
                "image_urls": {"large": "https://pixiv.net/img/def456.jpg"},
                "create_date": "2024-01-02T10:00:00+00:00",
            },
        ],
        "next_url": None,
    }
    api.parse_qs.return_value = {}

    return api


# ============================================================================
# Cloudscraper Mock Fixtures
# ============================================================================

@pytest.fixture
def mock_cloudscraper():
    """Create a mock cloudscraper session."""
    scraper = Mock()
    scraper.headers = {}
    scraper.get.return_value = Mock(
        json=lambda: [],
        raise_for_status=Mock(),
        status_code=200,
    )
    return scraper


# ============================================================================
# Image Processing Mock Fixtures
# ============================================================================

@pytest.fixture
def mock_imagehash(monkeypatch):
    """Mock imagehash.phash to return predictable hashes."""
    mock = Mock(return_value="abc123def456")
    monkeypatch.setattr("imagehash.phash", mock)
    return mock


@pytest.fixture
def mock_pil_image(monkeypatch):
    """Mock PIL Image.open to return a mock image."""
    mock_image = Mock()
    mock_image.convert.return_value = mock_image

    mock_open = Mock(return_value=mock_image)
    monkeypatch.setattr("PIL.Image.open", mock_open)
    return mock_open


@pytest.fixture
def mock_requests_get_image(monkeypatch, mock_response):
    """Mock requests.get for image downloads."""
    responses = {}

    def _get(url, **kwargs):
        if url in responses:
            return responses[url]
        # Default: return a fake image response
        return mock_response(
            status_code=200,
            content=b"fake image data",
        )

    mock = Mock(side_effect=_get)
    monkeypatch.setattr("requests.get", mock)
    return responses


# ============================================================================
# Environment Variable Fixtures
# ============================================================================

@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Clean environment variables for each test."""
    # Remove any existing test-relevant env vars
    for var in [
        "DANBOORU_LOGIN", "DANBOORU_API_KEY",
        "PIXIV_USERNAME", "PIXIV_PASSWORD",
        "ETSY_API_KEY",
    ]:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def danbooru_credentials(monkeypatch):
    """Set Danbooru credentials for tests that need them."""
    monkeypatch.setenv("DANBOORU_LOGIN", "testuser")
    monkeypatch.setenv("DANBOORU_API_KEY", "testkey123")


@pytest.fixture
def gelbooru_credentials(monkeypatch):
    """Set Gelbooru credentials for tests that need them."""
    monkeypatch.setenv("GELBOORU_API_KEY", "testkey123")
    monkeypatch.setenv("GELBOORU_USER_ID", "123456")


@pytest.fixture
def pixiv_credentials(monkeypatch):
    """Set Pixiv credentials for tests that need them."""
    monkeypatch.setenv("PIXIV_USERNAME", "testuser")
    monkeypatch.setenv("PIXIV_PASSWORD", "testpass")


# ============================================================================
# Analyzer Test Data Fixtures
# ============================================================================

@pytest.fixture
def artist_with_old_account() -> Artist:
    """Artist with Twitter account older than 1 year."""
    return Artist(
        id="old-account-uuid",
        twitter_handle="oldartist",
        accounts=[
            Account(
                platform="twitter",
                handle="oldartist",
                created_at=datetime(2020, 1, 1, 12, 0, 0),
                profile_url="https://twitter.com/oldartist",
            )
        ],
        images=[],
    )


@pytest.fixture
def artist_with_new_account() -> Artist:
    """Artist with Twitter account less than 1 year old."""
    return Artist(
        id="new-account-uuid",
        twitter_handle="newartist",
        accounts=[
            Account(
                platform="twitter",
                handle="newartist",
                created_at=datetime(2024, 1, 1, 12, 0, 0),
                profile_url="https://twitter.com/newartist",
            )
        ],
        images=[],
    )


@pytest.fixture
def artist_with_deleted_images() -> Artist:
    """Artist with images showing deletion patterns."""
    return Artist(
        id="deleted-uuid",
        twitter_handle="deletedartist",
        accounts=[
            Account(
                platform="twitter",
                handle="deletedartist",
                created_at=datetime(2023, 1, 1),
                profile_url="https://twitter.com/deletedartist",
            ),
            Account(
                platform="wayback",
                handle="deletedartist",
                created_at=None,
                profile_url="https://twitter.com/deletedartist",
            ),
        ],
        images=[
            # Image in Wayback but not Twitter (hash match)
            Image(
                url="https://web.archive.org/web/20240101/https://pbs.twimg.com/media/DEL123.jpg",
                upload_date=datetime(2024, 1, 1),
                platform="wayback",
                is_deleted=False,
                hash_str="deletedhash123",
            ),
            # Image marked as deleted on Twitter
            Image(
                url="https://pbs.twimg.com/media/DEL456.jpg",
                upload_date=datetime(2024, 1, 2),
                platform="twitter",
                is_deleted=True,
                hash_str="deletedhash456",
            ),
        ],
    )


@pytest.fixture
def artist_with_high_posting_frequency() -> Artist:
    """Artist posting many images per day."""
    base_date = datetime(2024, 1, 1)
    images = []
    for day in range(10):  # 10 days
        for post in range(3):  # 3 posts per day = 30 total
            images.append(Image(
                url=f"https://pbs.twimg.com/media/POST{day}_{post}.jpg",
                upload_date=base_date.replace(day=day + 1),
                platform="twitter",
                is_deleted=False,
                hash_str=f"hash{day}{post}",
            ))
    return Artist(
        id="high-freq-uuid",
        twitter_handle="highfreqartist",
        accounts=[
            Account(
                platform="twitter",
                handle="highfreqartist",
                created_at=datetime(2023, 1, 1),
                profile_url="https://twitter.com/highfreqartist",
            )
        ],
        images=images,
    )


@pytest.fixture
def artist_with_low_posting_frequency() -> Artist:
    """Artist posting few images over many days."""
    images = [
        Image(
            url=f"https://pbs.twimg.com/media/LOW{i}.jpg",
            upload_date=datetime(2024, 1, i * 10 + 1),
            platform="twitter",
            is_deleted=False,
            hash_str=f"lowhash{i}",
        )
        for i in range(5)  # 5 posts over 50 days = 0.1/day
    ]
    return Artist(
        id="low-freq-uuid",
        twitter_handle="lowfreqartist",
        accounts=[
            Account(
                platform="twitter",
                handle="lowfreqartist",
                created_at=datetime(2023, 1, 1),
                profile_url="https://twitter.com/lowfreqartist",
            )
        ],
        images=images,
    )


# ============================================================================
# Utility Functions for Tests
# ============================================================================

def assert_finding_structure(finding, expected_category=None, expected_confidence=None):
    """Assert a Finding has the expected structure."""
    from findings import Finding, Category, Confidence
    assert isinstance(finding, Finding)
    if expected_category:
        assert finding.category == expected_category
    if expected_confidence:
        assert finding.confidence == expected_confidence
    assert isinstance(finding.description, str)
    assert len(finding.description) > 0
    assert isinstance(finding.source_urls, list)
    assert isinstance(finding.archived_urls, list)
    assert isinstance(finding.media_paths, list)


def assert_account_structure(account):
    """Assert an Account has the expected structure."""
    assert hasattr(account, "platform")
    assert hasattr(account, "handle")
    assert hasattr(account, "created_at")
    assert hasattr(account, "profile_url")
    assert isinstance(account.platform, str)
    assert isinstance(account.handle, str)
    assert isinstance(account.profile_url, str)


def assert_image_structure(image):
    """Assert an Image has the expected structure."""
    assert hasattr(image, "url")
    assert hasattr(image, "upload_date")
    assert hasattr(image, "platform")
    assert hasattr(image, "is_deleted")
    assert hasattr(image, "hash_str")
    assert hasattr(image, "embedding")
    assert isinstance(image.url, str)
    assert isinstance(image.platform, str)
    assert isinstance(image.is_deleted, bool)