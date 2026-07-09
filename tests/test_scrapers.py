"""
Comprehensive tests for all scrapers in the Satella project.

Tests cover:
- Twitter scraper (Playwright-based, uses SSR meta tags)
- Wayback scraper (Archive.org CDX API)
- Gelbooru scraper (Gelbooru API with cloudscraper)
- Pixiv scraper (Pixiv API via pixivpy3)
- Etsy scraper (stub)
- Handle resolver
"""

import pytest
import re
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch, MagicMock, call
from typing import List, Tuple, Dict, Any

from models import Account, Image


# ============================================================================
# Twitter Scraper Tests
# ============================================================================

class TestTwitterScraper:
    """Tests for scrapers.twitter module."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from scrapers import twitter
        self.module = twitter

    # --- _parse_join_date tests ---

    @pytest.mark.parametrize("input_text,expected", [
        ("Joined January 2024", datetime(2024, 1, 1)),
        ("Joined December 2023", datetime(2023, 12, 1)),
        ("Joined March 2022", datetime(2022, 3, 1)),
        ("Joined August 2021", datetime(2021, 8, 1)),
        ("  Joined   June   2020  ", datetime(2020, 6, 1)),  # Extra whitespace
        (None, None),
        ("", None),
        ("Invalid format", None),
        ("Joined 2024", None),  # Missing month
        ("Joined January", None),  # Missing year
        ("February 2024", datetime(2024, 2, 1)),  # Without "Joined" prefix
        ("Feb 2024", datetime(2024, 2, 1)),  # Abbreviated month
    ])
    def test_parse_join_date(self, input_text, expected):
        """Test _parse_join_date with various inputs."""
        result = self.module._parse_join_date(input_text)
        assert result == expected

    # --- _parse_tweet_datetime tests ---

    @pytest.mark.parametrize("input_str,expected", [
        ("2024-01-15T10:30:00.000Z", datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)),
        ("2024-01-15T10:30:00Z", datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)),
        ("2024-01-15T10:30:00+00:00", datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)),
        ("2024-01-15T10:30:00-05:00", datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone(timedelta(hours=-5)))),
        (None, None),
        ("", None),
        ("invalid", None),
    ])
    def test_parse_tweet_datetime(self, input_str, expected):
        """Test tweet datetime parsing."""
        result = self.module._parse_tweet_datetime(input_str)
        assert result == expected

    # --- _collect_images_from_current_dom tests ---

    def test_collect_images_no_tweets(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test collecting images when no tweets are mounted."""
        mock_playwright_page.query_selector_all.return_value = []

        result = self.module._collect_images_from_current_dom(mock_playwright_page, set())

        assert result == []
        mock_playwright_page.query_selector_all.assert_called_once_with("article")

    def test_collect_images_with_images(
        self, mock_playwright, mock_playwright_browser, mock_playwright_page,
        mock_requests_get_image, mock_pil_image, mock_imagehash
    ):
        """Test collecting images from mounted tweets."""
        # Setup mock tweet
        mock_tweet = Mock()
        mock_time_el = Mock()
        mock_time_el.get_attribute.return_value = "2024-01-15T10:30:00Z"
        mock_tweet.query_selector.return_value = mock_time_el

        mock_img_el = Mock()
        mock_img_el.get_attribute.return_value = "https://pbs.twimg.com/media/ABC123.jpg"
        mock_tweet.query_selector_all.return_value = [mock_img_el]

        mock_playwright_page.query_selector_all.return_value = [mock_tweet]

        mock_requests_get_image["https://pbs.twimg.com/media/ABC123.jpg"] = Mock(
            status_code=200, content=b"fake image", raise_for_status=Mock(),
        )

        result = self.module._collect_images_from_current_dom(mock_playwright_page, set())

        assert len(result) == 1
        assert result[0].url == "https://pbs.twimg.com/media/ABC123.jpg"
        assert result[0].upload_date == datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc)
        assert result[0].platform == "twitter"
        assert result[0].hash_str == "abc123def456"

    def test_collect_images_skips_duplicates(
        self, mock_playwright, mock_playwright_browser, mock_playwright_page,
        mock_requests_get_image, mock_pil_image, mock_imagehash
    ):
        """Test that duplicate image URLs are skipped."""
        seen_urls = {"https://pbs.twimg.com/media/ABC123.jpg"}

        mock_tweet = Mock()
        mock_time_el = Mock()
        mock_time_el.get_attribute.return_value = "2024-01-15T10:30:00Z"
        mock_tweet.query_selector.return_value = mock_time_el

        mock_img_el = Mock()
        mock_img_el.get_attribute.return_value = "https://pbs.twimg.com/media/ABC123.jpg"
        mock_tweet.query_selector_all.return_value = [mock_img_el]

        mock_playwright_page.query_selector_all.return_value = [mock_tweet]

        mock_requests_get_image["https://pbs.twimg.com/media/ABC123.jpg"] = Mock(
            status_code=200, content=b"fake image", raise_for_status=Mock(),
        )

        result = self.module._collect_images_from_current_dom(mock_playwright_page, seen_urls)

        assert result == []

    def test_collect_images_skips_non_twimg(
        self, mock_playwright, mock_playwright_browser, mock_playwright_page
    ):
        """Test that non-twimg URLs are skipped."""
        mock_tweet = Mock()
        mock_time_el = Mock()
        mock_time_el.get_attribute.return_value = "2024-01-15T10:30:00Z"
        mock_tweet.query_selector.return_value = mock_time_el

        mock_img_el = Mock()
        mock_img_el.get_attribute.return_value = "https://example.com/image.jpg"
        mock_tweet.query_selector_all.return_value = [mock_img_el]

        mock_playwright_page.query_selector_all.return_value = [mock_tweet]

        result = self.module._collect_images_from_current_dom(mock_playwright_page, set())

        assert result == []

    def test_collect_images_handles_download_error(
        self, mock_playwright, mock_playwright_browser, mock_playwright_page,
        mock_requests_get_image
    ):
        """Test handling of image download failure."""
        mock_tweet = Mock()
        mock_time_el = Mock()
        mock_time_el.get_attribute.return_value = "2024-01-15T10:30:00Z"
        mock_tweet.query_selector.return_value = mock_time_el

        mock_img_el = Mock()
        mock_img_el.get_attribute.return_value = "https://pbs.twimg.com/media/ABC123.jpg"
        mock_tweet.query_selector_all.return_value = [mock_img_el]

        mock_playwright_page.query_selector_all.return_value = [mock_tweet]

        mock_requests_get_image["https://pbs.twimg.com/media/ABC123.jpg"] = Mock(
            side_effect=Exception("Network error"),
        )

        result = self.module._collect_images_from_current_dom(mock_playwright_page, set())

        assert result == []

    def test_collect_images_handles_hash_error(
        self, mock_playwright, mock_playwright_browser, mock_playwright_page,
        mock_requests_get_image
    ):
        """Test handling of image hash failure."""
        mock_tweet = Mock()
        mock_time_el = Mock()
        mock_time_el.get_attribute.return_value = "2024-01-15T10:30:00Z"
        mock_tweet.query_selector.return_value = mock_time_el

        mock_img_el = Mock()
        mock_img_el.get_attribute.return_value = "https://pbs.twimg.com/media/ABC123.jpg"
        mock_tweet.query_selector_all.return_value = [mock_img_el]

        mock_playwright_page.query_selector_all.return_value = [mock_tweet]

        mock_requests_get_image["https://pbs.twimg.com/media/ABC123.jpg"] = Mock(
            status_code=200, content=b"fake image", raise_for_status=Mock(),
        )

        # Patch imagehash to raise exception
        with patch("scrapers.twitter.imagehash.phash", side_effect=Exception("Hash failed")):
            result = self.module._collect_images_from_current_dom(mock_playwright_page, set())

        assert result == []

    # --- fetch_artist tests ---

    def test_fetch_artist_success(self, mock_playwright, mock_playwright_browser, mock_playwright_page,
                                   mock_requests_get_image, mock_pil_image, mock_imagehash):
        """Test successful artist fetch."""
        with patch("scrapers.twitter.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright

            # Mock meta tag elements for profile info
            mock_creator_meta = Mock()
            mock_creator_meta.get_attribute.return_value = "@testartist"
            mock_og_title_meta = Mock()
            mock_og_title_meta.get_attribute.return_value = "Test Artist (@testartist) on X"
            mock_desc_meta = Mock()
            mock_desc_meta.get_attribute.return_value = "Artist bio"
            mock_url_meta = Mock()
            mock_url_meta.get_attribute.return_value = "https://x.com/testartist"
            mock_join_date_meta = Mock()
            mock_join_date_meta.get_attribute.return_value = "January 2024"

            mock_playwright_page.query_selector.side_effect = [
                mock_creator_meta,    # twitter:creator
                mock_og_title_meta,   # og:title
                mock_desc_meta,       # description
                mock_url_meta,        # og:url / twitter:url
                mock_join_date_meta,  # twitter:data2
            ]

            # Mock tweet collection
            mock_tweet = Mock()
            mock_time_el = Mock()
            mock_time_el.get_attribute.return_value = "2024-01-15T10:30:00Z"
            mock_tweet.query_selector.return_value = mock_time_el

            mock_img_el = Mock()
            mock_img_el.get_attribute.return_value = "https://pbs.twimg.com/media/ABC123.jpg"
            mock_tweet.query_selector_all.return_value = [mock_img_el]

            mock_playwright_page.query_selector_all.return_value = [mock_tweet]

            mock_requests_get_image["https://pbs.twimg.com/media/ABC123.jpg"] = Mock(
                status_code=200, content=b"fake image", raise_for_status=Mock(),
            )

            account, images = self.module.fetch_artist("testartist")

            assert account.platform == "twitter"
            assert account.handle == "Test Artist"
            assert account.created_at == datetime(2024, 1, 1)  # From og:title "on X" pattern not matching, falls back to handle
            assert account.profile_url == "https://x.com/testartist"
            assert len(images) == 1
            assert images[0].url == "https://pbs.twimg.com/media/ABC123.jpg"

    def test_fetch_artist_login_wall(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test fetch_artist handles login wall gracefully."""
        with patch("scrapers.twitter.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright

            # Wait for selector times out (login wall)
            mock_playwright_page.wait_for_selector.side_effect = Exception("Timeout")

            account, images = self.module.fetch_artist("testartist")

            assert account.platform == "twitter"
            assert account.handle == "testartist"
            assert images == []

    def test_fetch_artist_no_tweets(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test when no tweets are found."""
        with patch("scrapers.twitter.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright

            # Mock meta tags
            mock_creator_meta = Mock()
            mock_creator_meta.get_attribute.return_value = "@testartist"
            mock_og_title_meta = Mock()
            mock_og_title_meta.get_attribute.return_value = "Test Artist (@testartist) on X"
            mock_desc_meta = Mock()
            mock_desc_meta.get_attribute.return_value = "Artist bio"
            mock_url_meta = Mock()
            mock_url_meta.get_attribute.return_value = "https://x.com/testartist"

            mock_playwright_page.query_selector.side_effect = [
                mock_creator_meta,
                mock_og_title_meta,
                mock_desc_meta,
                mock_url_meta,
            ]

            # No tweets mounted
            mock_playwright_page.query_selector_all.return_value = []

            account, images = self.module.fetch_artist("testartist")

            assert account.platform == "twitter"
            assert account.handle == "Test Artist"
            assert images == []

    def test_fetch_artist_browser_error_cleanup(
        self, mock_playwright, mock_playwright_browser, mock_playwright_page
    ):
        """Test browser is closed on exception."""
        with patch("scrapers.twitter.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright
            mock_playwright_page.goto.side_effect = Exception("Navigation failed")

            account, images = self.module.fetch_artist("testartist")

            assert account.platform == "twitter"
            assert images == []
            mock_playwright_browser.close.assert_called_once()

    def test_fetch_artist_exception_handling(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test exception handling returns partial account."""
        with patch("scrapers.twitter.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright
            mock_playwright_page.goto.side_effect = Exception("Navigation failed")

            account, images = self.module.fetch_artist("testartist")

            assert account.platform == "twitter"
            assert account.handle == "testartist"
            assert images == []


# ============================================================================
# Wayback Scraper Tests
# ============================================================================

class TestWaybackScraper:
    """Tests for scrapers.wayback module."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from scrapers import wayback
        self.module = wayback

    # --- _parse_cdx_timestamp tests ---

    @pytest.mark.parametrize("input_str,expected", [
        ("20240115103000", datetime(2024, 1, 15, 10, 30, 0)),
        ("20231231235959", datetime(2023, 12, 31, 23, 59, 59)),
        ("20200101000000", datetime(2020, 1, 1, 0, 0, 0)),
        ("invalid", None),
        ("", None),
        ("20240115", None),
    ])
    def test_parse_cdx_timestamp(self, input_str, expected):
        """Test CDX timestamp parsing."""
        result = self.module._parse_cdx_timestamp(input_str)
        assert result == expected

    # --- _hash_image tests ---

    def test_hash_image_success(self, mock_requests_get_image, mock_pil_image, mock_imagehash):
        """Test successful image hashing."""
        mock_requests_get_image["https://web.archive.org/web/20240101/https://pbs.twimg.com/media/IMG.jpg"] = Mock(
            status_code=200, content=b"fake image", raise_for_status=Mock(),
        )

        result = self.module._hash_image("https://web.archive.org/web/20240101/https://pbs.twimg.com/media/IMG.jpg")
        assert result == "abc123def456"

    def test_hash_image_download_failure(self, mock_requests_get_image):
        """Test handling of image download failure."""
        mock_requests_get_image["https://web.archive.org/web/20240101/https://pbs.twimg.com/media/IMG.jpg"] = Mock(
            side_effect=Exception("Download failed"),
        )

        result = self.module._hash_image("https://web.archive.org/web/20240101/https://pbs.twimg.com/media/IMG.jpg")
        assert result is None

    def test_hash_image_hash_failure(self, mock_requests_get_image, mock_pil_image):
        """Test handling of image hash failure."""
        mock_requests_get_image["https://web.archive.org/web/20240101/https://pbs.twimg.com/media/IMG.jpg"] = Mock(
            status_code=200, content=b"fake image", raise_for_status=Mock(),
        )

        with patch("scrapers.wayback.imagehash.phash", side_effect=Exception("Hash failed")):
            result = self.module._hash_image("https://web.archive.org/web/20240101/https://pbs.twimg.com/media/IMG.jpg")

        assert result is None

    # --- snapshot_exists_near tests ---

    def test_snapshot_exists_near_found(self):
        """Test finding snapshot near target date."""
        snapshots = [
            ["20240110103000", "url1", "img1.jpg", "200", ""],
            ["20240120103000", "url2", "img2.jpg", "200", ""],
        ]
        result = self.module.snapshot_exists_near(snapshots, datetime(2024, 1, 15))
        assert result is not None
        assert result[0] == "20240110103000"  # Closest before target

    def test_snapshot_exists_near_not_found(self):
        """Test when no snapshot exists near target."""
        snapshots = [
            ["20230115103000", "url1", "img1.jpg", "200", ""],
        ]
        result = self.module.snapshot_exists_near(snapshots, datetime(2024, 1, 15))
        assert result is None

    def test_snapshot_exists_near_invalid_timestamp(self):
        """Test handling of invalid timestamp in snapshot data."""
        snapshots = [
            [None, "url1", "img1.jpg", "200", ""],  # Invalid timestamp
        ]
        result = self.module.snapshot_exists_near(snapshots, datetime(2024, 1, 15))
        assert result is None

    # --- fetch_artist tests ---

    def test_fetch_artist_with_snapshots(self, mock_requests_get, mock_requests_get_image, mock_pil_image, mock_imagehash):
        """Test fetch_artist with available snapshots."""
        # CDX API response
        mock_requests_get["https://web.archive.org/cdx/search/cdx"].return_value = Mock(
            text="20240115103000 https://twitter.com/artist/status/123 image1.jpg 200 abc\n"
                 "20240116103000 https://twitter.com/artist/status/456 image2.jpg 200 def",
            status_code=200,
            raise_for_status=Mock(),
        )

        # Snapshot content
        mock_requests_get["https://web.archive.org/web/20240115103000/https://twitter.com/artist/status/123"].return_value = Mock(
            text='<html><img src="https://pbs.twimg.com/media/IMG1.jpg"></html>',
            status_code=200,
            raise_for_status=Mock(),
        )
        mock_requests_get["https://web.archive.org/web/20240116103000/https://twitter.com/artist/status/456"].return_value = Mock(
            text='<html><img src="https://pbs.twimg.com/media/IMG2.jpg"></html>',
            status_code=200,
            raise_for_status=Mock(),
        )

        mock_requests_get_image["https://pbs.twimg.com/media/IMG1.jpg"] = Mock(
            status_code=200, content=b"img1", raise_for_status=Mock(),
        )
        mock_requests_get_image["https://pbs.twimg.com/media/IMG2.jpg"] = Mock(
            status_code=200, content=b"img2", raise_for_status=Mock(),
        )

        account, images = self.module.fetch_artist("testartist")

        assert account.platform == "wayback"
        assert account.handle == "testartist"
        assert len(images) == 2

    def test_fetch_artist_snapshot_fetch_failure(self, mock_requests_get, mock_requests_get_image):
        """Test handling of snapshot fetch failure."""
        mock_requests_get["https://web.archive.org/cdx/search/cdx"].return_value = Mock(
            text="20240115103000 https://twitter.com/artist/status/123 image1.jpg 200 abc",
            status_code=200,
            raise_for_status=Mock(),
        )

        mock_requests_get["https://web.archive.org/web/20240115103000/https://twitter.com/artist/status/123"].return_value = Mock(
            side_effect=Exception("Network error"),
        )

        account, images = self.module.fetch_artist("testartist")

        assert account.platform == "wayback"
        assert images == []

    def test_fetch_artist_cdx_api_failure(self, mock_requests_get):
        """Test handling of CDX API failure."""
        mock_requests_get["https://web.archive.org/cdx/search/cdx"].return_value = Mock(
            side_effect=Exception("API error"),
        )

        account, images = self.module.fetch_artist("testartist")

        assert account.platform == "wayback"
        assert images == []

    def test_fetch_artist_max_snapshots_limit(self, mock_requests_get, mock_requests_get_image):
        """Test that max snapshots limit is respected."""
        # Return 5 snapshots but limit is 3
        mock_requests_get["https://web.archive.org/cdx/search/cdx"].return_value = Mock(
            text="\n".join([f"202401{i:02d}103000 https://twitter.com/artist/status/{i} image.jpg 200 hash" for i in range(1, 6)]),
            status_code=200,
            raise_for_status=Mock(),
        )

        for i in range(1, 6):
            mock_requests_get[f"https://web.archive.org/web/202401{i:02d}103000/https://twitter.com/artist/status/{i}"].return_value = Mock(
                text=f'<html><img src="https://pbs.twimg.com/media/IMG{i}.jpg"></html>',
                status_code=200,
                raise_for_status=Mock(),
            )
            mock_requests_get_image[f"https://pbs.twimg.com/media/IMG{i}.jpg"] = Mock(
                status_code=200, content=b"img", raise_for_status=Mock(),
            )

        account, images = self.module.fetch_artist("testartist")

        # Should only process 3 (max_snapshots default)
        assert len(images) <= 3

    def test_fetch_artist_max_images_per_snapshot(self, mock_requests_get, mock_requests_get_image):
        """Test max images per snapshot limit."""
        mock_requests_get["https://web.archive.org/cdx/search/cdx"].return_value = Mock(
            text="20240115103000 https://twitter.com/artist/status/123 image1.jpg 200 abc",
            status_code=200,
            raise_for_status=Mock(),
        )

        # Multiple images in one snapshot
        mock_requests_get["https://web.archive.org/web/20240115103000/https://twitter.com/artist/status/123"].return_value = Mock(
            text='<html><img src="https://pbs.twimg.com/media/IMG1.jpg"><img src="https://pbs.twimg.com/media/IMG2.jpg"><img src="https://pbs.twimg.com/media/IMG3.jpg"></html>',
            status_code=200,
            raise_for_status=Mock(),
        )

        for i in range(1, 4):
            mock_requests_get_image[f"https://pbs.twimg.com/media/IMG{i}.jpg"] = Mock(
                status_code=200, content=b"img", raise_for_status=Mock(),
            )

        # Default max_images_per_snapshot is 20, so all 3 should be processed
        account, images = self.module.fetch_artist("testartist")
        assert len(images) == 3


# ============================================================================
# Gelbooru Scraper Tests
# ============================================================================

class TestGelbooruScraper:
    """Tests for scrapers.gelbooru module."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from scrapers import gelbooru
        self.module = gelbooru

    # --- _parse_gelbooru_datetime tests ---

    @pytest.mark.parametrize("input_str,expected", [
        ("2024-01-15 10:30:00", datetime(2024, 1, 15, 10, 30, 0)),
        ("2023-12-31 23:59:59", datetime(2023, 12, 31, 23, 59, 59)),
        (None, None),
        ("", None),
        ("invalid", None),
    ])
    def test_parse_gelbooru_datetime(self, input_str, expected):
        """Test Gelbooru datetime parsing."""
        result = self.module._parse_gelbooru_datetime(input_str)
        assert result == expected

    # --- _auth_params tests ---

    def test_auth_params_with_credentials(self, gelbooru_credentials):
        """Test auth params when credentials are set."""
        params = self.module._auth_params()
        assert params == {"api_key": "testkey123", "user_id": "testuser"}

    def test_auth_params_without_credentials(self):
        """Test auth params when credentials are not set."""
        params = self.module._auth_params()
        assert params == {}

    def test_auth_params_partial_credentials(self, monkeypatch):
        """Test auth params with only one credential set."""
        monkeypatch.setenv("GELBOORU_API_KEY", "testkey123")
        # user_id not set

        params = self.module._auth_params()
        assert params == {}

    # --- _hash_image tests ---

    def test_hash_image_success(self, mock_requests_get_image, mock_pil_image, mock_imagehash):
        """Test successful image hashing."""
        mock_requests_get_image["https://gelbooru.com/images/abc.jpg"] = Mock(
            status_code=200, content=b"fake image", raise_for_status=Mock(),
        )

        result = self.module._hash_image("https://gelbooru.com/images/abc.jpg")
        assert result == "abc123def456"

    def test_hash_image_failure(self, mock_requests_get_image):
        """Test handling of image hash failure."""
        mock_requests_get_image["https://gelbooru.com/images/abc.jpg"] = Mock(
            side_effect=Exception("Download failed"),
        )

        result = self.module._hash_image("https://gelbooru.com/images/abc.jpg")
        assert result is None

    # --- fetch_artist tests ---

    def test_fetch_artist_not_found(self, mock_cloudscraper):
        """Test when artist is not found on Gelbooru."""
        with patch("scrapers.gelbooru._scraper", mock_cloudscraper):
            mock_cloudscraper.get.return_value = Mock(
                json=lambda: [],
                raise_for_status=Mock(),
            )

            account, images = self.module.fetch_artist("nonexistent")

            assert account.platform == "gelbooru"
            assert account.handle == "nonexistent"
            assert images == []

    def test_fetch_artist_found_with_posts(
        self, mock_cloudscraper, mock_requests_get_image, mock_pil_image, mock_imagehash
    ):
        """Test successful artist lookup with posts."""
        with patch("scrapers.gelbooru._scraper", mock_cloudscraper):
            mock_cloudscraper.get.return_value = Mock(
                json=lambda: [
                    {"file_url": "https://gelbooru.com/images/abc123.jpg", "created_at": "2024-01-01 10:00:00"},
                    {"file_url": "https://gelbooru.com/images/def456.jpg", "created_at": "2024-01-02 10:00:00"},
                ],
                raise_for_status=Mock(),
            )

            mock_requests_get_image["https://gelbooru.com/images/abc123.jpg"] = Mock(
                status_code=200, content=b"data", raise_for_status=Mock(),
            )
            mock_requests_get_image["https://gelbooru.com/images/def456.jpg"] = Mock(
                status_code=200, content=b"data", raise_for_status=Mock(),
            )

            account, images = self.module.fetch_artist("test_artist")

            assert account.platform == "gelbooru"
            assert account.handle == "test_artist"
            assert len(images) == 2
            assert images[0].url == "https://gelbooru.com/images/abc123.jpg"
            assert images[1].url == "https://gelbooru.com/images/def456.jpg"
            assert all(img.platform == "gelbooru" for img in images)

    def test_fetch_artist_posts_lookup_failure(self, mock_cloudscraper):
        """Test handling of posts lookup API failure."""
        with patch("scrapers.gelbooru._scraper", mock_cloudscraper):
            mock_cloudscraper.get.return_value = Mock(
                side_effect=Exception("API error"),
            )

            account, images = self.module.fetch_artist("test_artist")

            assert account.platform == "gelbooru"
            assert account.handle == "test_artist"
            assert images == []

    def test_fetch_artist_anonymous_warning(self, mock_cloudscraper, mock_requests_get_image, caplog):
        """Test warning logged when no credentials provided."""
        mock_requests_get_image["https://gelbooru.com/images/has_image.jpg"] = Mock(
            status_code=200, content=b"data", raise_for_status=Mock(),
        )
        with patch("scrapers.gelbooru._scraper", mock_cloudscraper):
            mock_cloudscraper.get.return_value = Mock(
                json=lambda: [
                    {"file_url": "https://gelbooru.com/images/has_image.jpg", "created_at": "2024-01-01 10:00:00"},
                ],
                raise_for_status=Mock(),
            )

            with caplog.at_level("WARNING"):
                self.module.fetch_artist("test_artist")

            assert any("no GELBOORU_API_KEY/GELBOORU_USER_ID" in record.message for record in caplog.records)

    def test_fetch_artist_authenticated(self, gelbooru_credentials, mock_cloudscraper, mock_requests_get_image):
        """Test that auth params are included when credentials are set."""
        mock_requests_get_image["https://gelbooru.com/images/test.jpg"] = Mock(
            status_code=200, content=b"data", raise_for_status=Mock(),
        )
        with patch("scrapers.gelbooru._scraper", mock_cloudscraper):
            mock_cloudscraper.get.return_value = Mock(
                json=lambda: [
                    {"file_url": "https://gelbooru.com/images/test.jpg", "created_at": "2024-01-01 10:00:00"},
                ],
                raise_for_status=Mock(),
            )

            self.module.fetch_artist("test_artist")

            call = mock_cloudscraper.get.call_args
            assert call is not None
            params = call.kwargs.get("params", {})
            assert params.get("api_key") == "testkey123"
            assert params.get("user_id") == "testuser"

    def test_fetch_artist_post_without_file_url(self, mock_cloudscraper, mock_requests_get_image):
        """Test skipping posts that lack file_url."""
        mock_requests_get_image["https://gelbooru.com/images/has_image.jpg"] = Mock(
            status_code=200, content=b"data", raise_for_status=Mock(),
        )
        with patch("scrapers.gelbooru._scraper", mock_cloudscraper):
            mock_cloudscraper.get.return_value = Mock(
                json=lambda: [
                    {"file_url": "https://gelbooru.com/images/has_image.jpg", "created_at": "2024-01-01 10:00:00"},
                    {"created_at": "2024-01-02 10:00:00"},  # No file_url
                ],
                raise_for_status=Mock(),
            )

            account, images = self.module.fetch_artist("test_artist")

            assert len(images) == 1
            assert images[0].url == "https://gelbooru.com/images/has_image.jpg"


# ============================================================================
# Pixiv Scraper Tests
# ============================================================================

class TestPixivScraper:
    """Tests for scrapers.pixiv module."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from scrapers import pixiv
        self.module = pixiv

    # --- _parse_pixiv_datetime tests ---

    @pytest.mark.parametrize("input_str,expected", [
        ("2024-01-15T10:30:00+00:00", datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc)),
        ("2024-01-15T10:30:00Z", datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc)),
        ("2023-12-31T23:59:59+09:00", datetime(2023, 12, 31, 23, 59, 59, tzinfo=timezone(timedelta(hours=9)))),
        (None, None),
        ("", None),
    ])
    def test_parse_pixiv_datetime(self, input_str, expected):
        """Test Pixiv datetime parsing."""
        result = self.module._parse_pixiv_datetime(input_str)
        assert result == expected

    # --- _build_partial_account tests ---

    def test_build_partial_account(self):
        """Test building a basic Account object."""
        account = self.module._build_partial_account("testartist", "https://pixiv.net/users/12345")

        assert account.platform == "pixiv"
        assert account.handle == "testartist"
        assert account.created_at is None
        assert account.profile_url == "https://pixiv.net/users/12345"

    # --- _get_pixiv_credentials tests ---

    def test_get_pixiv_credentials_set(self, pixiv_credentials):
        """Test getting credentials when both are set."""
        result = self.module._get_pixiv_credentials()
        assert result == ("testuser", "testpass")

    def test_get_pixiv_credentials_not_set(self, monkeypatch):
        """Test getting credentials when not set."""
        monkeypatch.delenv("PIXIV_USERNAME", raising=False)
        monkeypatch.delenv("PIXIV_PASSWORD", raising=False)

        result = self.module._get_pixiv_credentials()
        assert result is None

    def test_get_pixiv_credentials_partial(self, monkeypatch):
        """Test getting credentials when only one is set."""
        monkeypatch.setenv("PIXIV_USERNAME", "test@example.com")
        monkeypatch.delenv("PIXIV_PASSWORD", raising=False)

        result = self.module._get_pixiv_credentials()
        assert result is None

    # --- _hash_image tests ---

    def test_hash_image_success(self, mock_requests_get_image, mock_pil_image, mock_imagehash):
        """Test successful image hashing."""
        mock_requests_get_image["https://pixiv.net/img/test.jpg"] = Mock(
            status_code=200, content=b"fake image", raise_for_status=Mock(),
        )

        result = self.module._hash_image("https://pixiv.net/img/test.jpg")
        assert result == "abc123def456"

    def test_hash_image_failure(self, mock_requests_get_image):
        """Test handling of image hash failure."""
        mock_requests_get_image["https://pixiv.net/img/test.jpg"] = Mock(
            side_effect=Exception("Download failed"),
        )

        result = self.module._hash_image("https://pixiv.net/img/test.jpg")
        assert result is None


# ============================================================================
# Etsy Scraper Tests
# ============================================================================

class TestEtsyScraper:
    """Tests for scrapers.etsy module."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from scrapers import etsy
        self.module = etsy

    def test_fetch_artist_returns_stub(self):
        """Test that Etsy scraper returns a stub account."""
        account, images = self.module.fetch_artist("testshop")

        assert account.platform == "etsy"
        assert account.handle == "testshop"
        assert account.created_at is None
        assert account.profile_url == "https://www.etsy.com/shop/testshop"
        assert images == []


# ============================================================================
# Handle Resolver Tests
# ============================================================================

class TestHandleResolver:
    """Tests for scrapers.handle_resolver module."""

    @pytest.fixture(autouse=True)
    def setup(self):
        from scrapers import handle_resolver
        self.module = handle_resolver

    def test_resolve_returns_resolved_handles(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test that resolve returns a ResolvedHandles object."""
        with patch("scrapers.handle_resolver.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright

            # Mock meta tag elements
            mock_creator_meta = Mock()
            mock_creator_meta.get_attribute.return_value = "@testartist"
            mock_og_title_meta = Mock()
            mock_og_title_meta.get_attribute.return_value = "Test Artist (@testartist) on X"
            mock_desc_meta = Mock()
            mock_desc_meta.get_attribute.return_value = "Artist | Pixiv: testartist | https://pixiv.net/users/12345"
            mock_url_meta = Mock()
            mock_url_meta.get_attribute.return_value = "https://x.com/testartist"

            mock_playwright_page.query_selector.side_effect = [
                mock_creator_meta,
                mock_og_title_meta,
                mock_desc_meta,
                mock_url_meta,
            ]

            result = self.module.resolve("testartist")

            from scrapers.handle_resolver import ResolvedHandles
            assert isinstance(result, ResolvedHandles)
            assert result.twitter_handle == "testartist"
            assert result.pixiv_id == "12345"
            assert "https://pixiv.net/users/12345" in result.website_urls
            assert "https://x.com/testartist" in result.website_urls

    def test_resolve_no_links_found(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test resolve when no platform links are found."""
        with patch("scrapers.handle_resolver.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright

            mock_creator_meta = Mock()
            mock_creator_meta.get_attribute.return_value = "@testartist"
            mock_og_title_meta = Mock()
            mock_og_title_meta.get_attribute.return_value = "Test Artist (@testartist) on X"
            mock_desc_meta = Mock()
            mock_desc_meta.get_attribute.return_value = "Just an artist"
            mock_url_meta = Mock()
            mock_url_meta.get_attribute.return_value = "https://x.com/testartist"

            mock_playwright_page.query_selector.side_effect = [
                mock_creator_meta,
                mock_og_title_meta,
                mock_desc_meta,
                mock_url_meta,
            ]

            result = self.module.resolve("testartist")

            assert result.twitter_handle == "testartist"
            assert result.pixiv_id is None
            assert result.pixiv_username is None
            assert result.gelbooru_tag is None
            assert result.etsy_shop is None
            assert result.website_urls == ["https://x.com/testartist"]

    def test_resolve_login_wall(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test resolve handles login wall gracefully."""
        with patch("scrapers.handle_resolver.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright

            # Wait for selector times out (login wall)
            mock_playwright_page.wait_for_selector.side_effect = Exception("Timeout")

            result = self.module.resolve("testartist")

            assert result.twitter_handle == "testartist"
            assert result.pixiv_id is None
            assert result.website_urls == []

    def test_resolve_exception_handling(self, mock_playwright, mock_playwright_browser, mock_playwright_page):
        """Test resolve handles exceptions gracefully."""
        with patch("scrapers.handle_resolver.sync_playwright") as mock_sync_pw:
            mock_sync_pw.return_value.__enter__.return_value = mock_playwright
            mock_playwright_page.goto.side_effect = Exception("Navigation failed")

            result = self.module.resolve("testartist")

            assert result.twitter_handle == "testartist"
            assert result.pixiv_id is None

    def test_extract_pixiv_id_from_url(self):
        """Test Pixiv ID extraction from various URL formats."""
        from scrapers.handle_resolver import _extract_identifiers_from_text

        # Test user ID URL
        bio = "Check my Pixiv: https://pixiv.net/users/12345"
        result = _extract_identifiers_from_text(bio)
        assert result.get('pixiv_id') == "12345"

        # Test username URL
        bio = "Pixiv: https://pixiv.net/@myusername"
        result = _extract_identifiers_from_text(bio)
        assert result.get('pixiv_username') == "myusername"

        # Test with en/ prefix
        bio = "https://pixiv.net/en/users/67890"
        result = _extract_identifiers_from_text(bio)
        assert result.get('pixiv_id') == "67890"

    def test_extract_gelbooru_tag(self):
        """Test Gelbooru tag extraction."""
        from scrapers.handle_resolver import _extract_identifiers_from_text

        bio = "Gelbooru: https://gelbooru.com/index.php?page=post&s=list&tags=my_artist_tag"
        result = _extract_identifiers_from_text(bio)
        assert result.get('gelbooru_tag') == "my_artist_tag"

    def test_extract_etsy_shop(self):
        """Test Etsy shop extraction."""
        from scrapers.handle_resolver import _extract_identifiers_from_text

        bio = "Shop: https://etsy.com/shop/myshopname"
        result = _extract_identifiers_from_text(bio)
        assert result.get('etsy_shop') == "myshopname"

        bio = "https://www.etsy.com/shop/another_shop"
        result = _extract_identifiers_from_text(bio)
        assert result.get('etsy_shop') == "another_shop"


# ============================================================================
# Helper Functions (referenced from conftest)
# ============================================================================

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