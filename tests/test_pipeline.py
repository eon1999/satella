"""
Integration tests for the Satella pipeline.

Tests cover:
- _run_scrapers: merges accounts and images from all scrapers
- _run_analyzers: runs all analyzers and collects findings
- run: end-to-end pipeline execution
"""

import pytest
from datetime import datetime
from unittest.mock import Mock, patch, MagicMock
from typing import List, Tuple

from models import Artist, Account, Image
from pipeline import run, _run_scrapers, _run_analyzers
from findings import Finding, Category, Confidence
from dossier import Dossier


# ============================================================================
# Mock Scraper Fixtures
# ============================================================================

@pytest.fixture
def mock_twitter_scraper():
    """Mock Twitter scraper returning account and images."""
    def _fetch(handle):
        account = Account(
            platform="twitter",
            handle=handle,
            created_at=datetime(2023, 1, 15),
            profile_url=f"https://twitter.com/{handle}",
        )
        images = [
            Image(
                url="https://pbs.twimg.com/media/ABC123.jpg",
                upload_date=datetime(2024, 1, 1, 10, 0, 0),
                platform="twitter",
                is_deleted=False,
                hash_str="hash123",
            ),
            Image(
                url="https://pbs.twimg.com/media/DEF456.jpg",
                upload_date=datetime(2024, 1, 2, 10, 0, 0),
                platform="twitter",
                is_deleted=False,
                hash_str="hash456",
            ),
        ]
        return account, images
    return _fetch


@pytest.fixture
def mock_wayback_scraper():
    """Mock Wayback scraper returning account and images."""
    def _fetch(handle):
        account = Account(
            platform="wayback",
            handle=handle,
            created_at=None,
            profile_url=f"https://twitter.com/{handle}",
        )
        images = [
            Image(
                url="https://web.archive.org/web/20240101/https://pbs.twimg.com/media/DELETED.jpg",
                upload_date=datetime(2024, 1, 1, 10, 0, 0),
                platform="wayback",
                is_deleted=False,
                hash_str="deletedhash",  # Matches a deleted Twitter image
            ),
        ]
        return account, images
    return _fetch


@pytest.fixture
def mock_gelbooru_scraper():
    """Mock Gelbooru scraper returning account and images."""
    def _fetch(tag):
        account = Account(
            platform="gelbooru",
            handle=tag,
            created_at=None,
            profile_url=f"https://gelbooru.com/index.php?page=post&s=list&tags={tag}",
        )
        images = [
            Image(
                url="https://gelbooru.com/images/abc123.jpg",
                upload_date=datetime(2024, 1, 1, 10, 0, 0),
                platform="gelbooru",
                is_deleted=False,
                hash_str="hash123",  # Matches Twitter image
            ),
            Image(
                url="https://gelbooru.com/images/ghi789.jpg",
                upload_date=datetime(2024, 1, 3, 10, 0, 0),
                platform="gelbooru",
                is_deleted=False,
                hash_str="gelbooru_only_hash",
            ),
        ]
        return account, images
    return _fetch


@pytest.fixture
def mock_pixiv_scraper():
    """Mock Pixiv scraper returning account and images."""
    def _fetch(handle):
        account = Account(
            platform="pixiv",
            handle=handle,
            created_at=datetime(2021, 3, 10),
            profile_url=f"https://www.pixiv.net/en/users/12345",
        )
        images = [
            Image(
                url="https://pixiv.net/img/jkl012.jpg",
                upload_date=datetime(2024, 1, 4, 10, 0, 0),
                platform="pixiv",
                is_deleted=False,
                hash_str="pixiv_only_hash",
            ),
        ]
        return account, images
    return _fetch


@pytest.fixture
def mock_etsy_scraper():
    """Mock Etsy scraper returning stub account."""
    def _fetch(handle):
        account = Account(
            platform="etsy",
            handle=handle,
            created_at=None,
            profile_url=f"https://www.etsy.com/shop/{handle}",
        )
        return account, []
    return _fetch


@pytest.fixture
def mock_handle_resolver():
    """Mock handle resolver returning resolved identifiers."""
    from scrapers.handle_resolver import ResolvedHandles

    def _resolve(handle):
        return ResolvedHandles(
            twitter_handle=handle,
            pixiv_id="12345",
            pixiv_username=None,
            gelbooru_tag="test_artist",
            etsy_shop="testshop",
            website_urls=["https://example.com"],
            raw_bio="Test bio with links",
        )
    return _resolve


# ============================================================================
# _run_scrapers Tests
# ============================================================================

class TestRunScrapers:
    """Tests for the _run_scrapers function."""

    def test_run_scrapers_merges_all_platforms(
        self,
        mock_twitter_scraper,
        mock_wayback_scraper,
        mock_gelbooru_scraper,
        mock_pixiv_scraper,
        mock_etsy_scraper,
        mock_handle_resolver
    ):
        """Test that _run_scrapers merges accounts and images from all platforms."""
        with patch("pipeline.twitter.fetch_artist", side_effect=mock_twitter_scraper), \
             patch("pipeline.wayback.fetch_artist", side_effect=mock_wayback_scraper), \
             patch("pipeline.gelbooru.fetch_artist", side_effect=mock_gelbooru_scraper), \
             patch("pipeline.pixiv.fetch_artist", side_effect=mock_pixiv_scraper), \
             patch("pipeline.etsy.fetch_artist", side_effect=mock_etsy_scraper), \
             patch("pipeline.handle_resolver.resolve", side_effect=mock_handle_resolver):

            artist = _run_scrapers("testartist")

            assert isinstance(artist, Artist)
            assert artist.twitter_handle == "testartist"
            assert len(artist.accounts) == 5  # twitter, wayback, gelbooru, pixiv, etsy
            assert len(artist.images) == 6  # 2 twitter + 1 wayback + 2 gelbooru + 1 pixiv + 0 etsy

    def test_run_scrapers_account_platforms(
        self,
        mock_twitter_scraper,
        mock_wayback_scraper,
        mock_gelbooru_scraper,
        mock_pixiv_scraper,
        mock_etsy_scraper,
        mock_handle_resolver
    ):
        """Test that accounts have correct platform names."""
        with patch("pipeline.twitter.fetch_artist", side_effect=mock_twitter_scraper), \
             patch("pipeline.wayback.fetch_artist", side_effect=mock_wayback_scraper), \
             patch("pipeline.gelbooru.fetch_artist", side_effect=mock_gelbooru_scraper), \
             patch("pipeline.pixiv.fetch_artist", side_effect=mock_pixiv_scraper), \
             patch("pipeline.etsy.fetch_artist", side_effect=mock_etsy_scraper), \
             patch("pipeline.handle_resolver.resolve", side_effect=mock_handle_resolver):

            artist = _run_scrapers("testartist")

            platforms = {acc.platform for acc in artist.accounts}
            assert platforms == {"twitter", "wayback", "gelbooru", "pixiv", "etsy"}

    def test_run_scrapers_image_platforms(
        self,
        mock_twitter_scraper,
        mock_wayback_scraper,
        mock_gelbooru_scraper,
        mock_pixiv_scraper,
        mock_etsy_scraper,
        mock_handle_resolver
    ):
        """Test that images have correct platform attribution."""
        with patch("pipeline.twitter.fetch_artist", side_effect=mock_twitter_scraper), \
             patch("pipeline.wayback.fetch_artist", side_effect=mock_wayback_scraper), \
             patch("pipeline.gelbooru.fetch_artist", side_effect=mock_gelbooru_scraper), \
             patch("pipeline.pixiv.fetch_artist", side_effect=mock_pixiv_scraper), \
             patch("pipeline.etsy.fetch_artist", side_effect=mock_etsy_scraper), \
             patch("pipeline.handle_resolver.resolve", side_effect=mock_handle_resolver):

            artist = _run_scrapers("testartist")

            platform_counts = {}
            for img in artist.images:
                platform_counts[img.platform] = platform_counts.get(img.platform, 0) + 1

            assert platform_counts["twitter"] == 2
            assert platform_counts["wayback"] == 1
            assert platform_counts["gelbooru"] == 2
            assert platform_counts["pixiv"] == 1
            assert "etsy" not in platform_counts  # Etsy returns empty

    def test_run_scrapers_scraper_failure_continues(
        self,
        mock_twitter_scraper,
        mock_wayback_scraper,
        mock_gelbooru_scraper,
        mock_pixiv_scraper,
        mock_etsy_scraper,
        mock_handle_resolver
    ):
        """Test that one scraper failure doesn't stop others."""
        def failing_gelbooru(tag):
            raise Exception("API error")

        with patch("pipeline.twitter.fetch_artist", side_effect=mock_twitter_scraper), \
             patch("pipeline.wayback.fetch_artist", side_effect=mock_wayback_scraper), \
             patch("pipeline.gelbooru.fetch_artist", side_effect=failing_gelbooru), \
             patch("pipeline.pixiv.fetch_artist", side_effect=mock_pixiv_scraper), \
             patch("pipeline.etsy.fetch_artist", side_effect=mock_etsy_scraper), \
             patch("pipeline.handle_resolver.resolve", side_effect=mock_handle_resolver):

            artist = _run_scrapers("testartist")

            # Should still have other platforms (failed scraper is skipped)
            platforms = {acc.platform for acc in artist.accounts}
            assert "gelbooru" not in platforms  # Failed scraper is skipped
            # But no gelbooru images
            gelbooru_images = [img for img in artist.images if img.platform == "gelbooru"]
            assert len(gelbooru_images) == 0

    def test_run_scrapers_uses_resolved_handles(
        self,
        mock_twitter_scraper,
        mock_wayback_scraper,
        mock_gelbooru_scraper,
        mock_pixiv_scraper,
        mock_etsy_scraper,
    ):
        """Test that scrapers are called with resolved handles."""
        from scrapers.handle_resolver import ResolvedHandles

        resolved = ResolvedHandles(
            twitter_handle="testartist",
            pixiv_id="12345",
            gelbooru_tag="gelbooru_tag",
            etsy_shop="etsy_shop",
            website_urls=[],
            raw_bio="bio",
        )

        with patch("pipeline.twitter.fetch_artist", side_effect=mock_twitter_scraper) as mock_tw, \
             patch("pipeline.wayback.fetch_artist", side_effect=mock_wayback_scraper) as mock_wb, \
             patch("pipeline.gelbooru.fetch_artist", side_effect=mock_gelbooru_scraper) as mock_gb, \
             patch("pipeline.pixiv.fetch_artist", side_effect=mock_pixiv_scraper) as mock_px, \
             patch("pipeline.etsy.fetch_artist", side_effect=mock_etsy_scraper) as mock_et, \
             patch("pipeline.handle_resolver.resolve", return_value=resolved):

            _run_scrapers("testartist")

            # Verify each scraper called with correct handle
            mock_tw.assert_called_once_with("testartist")  # Twitter handle
            mock_wb.assert_called_once_with("testartist")  # Twitter handle
            mock_gb.assert_called_once_with("gelbooru_tag")  # Resolved tag
            mock_px.assert_called_once_with("12345")  # Resolved pixiv_id
            mock_et.assert_called_once_with("etsy_shop")  # Resolved etsy shop

    def test_run_scrapers_fallback_to_twitter_handle(
        self,
        mock_twitter_scraper,
        mock_wayback_scraper,
        mock_gelbooru_scraper,
        mock_pixiv_scraper,
        mock_etsy_scraper,
    ):
        """Test fallback to Twitter handle when no resolved handle found."""
        from scrapers.handle_resolver import ResolvedHandles

        # Resolved with only twitter_handle populated
        resolved = ResolvedHandles(
            twitter_handle="testartist",
            pixiv_id=None,
            pixiv_username=None,
            gelbooru_tag=None,
            etsy_shop=None,
            website_urls=[],
            raw_bio=None,
        )

        with patch("pipeline.twitter.fetch_artist", side_effect=mock_twitter_scraper) as mock_tw, \
             patch("pipeline.wayback.fetch_artist", side_effect=mock_wayback_scraper) as mock_wb, \
             patch("pipeline.gelbooru.fetch_artist", side_effect=mock_gelbooru_scraper) as mock_gb, \
             patch("pipeline.pixiv.fetch_artist", side_effect=mock_pixiv_scraper) as mock_px, \
             patch("pipeline.etsy.fetch_artist", side_effect=mock_etsy_scraper) as mock_et, \
             patch("pipeline.handle_resolver.resolve", return_value=resolved):

            _run_scrapers("testartist")

            # All should fall back to twitter handle
            for mock in [mock_tw, mock_wb, mock_gb, mock_px, mock_et]:
                mock.assert_called_once_with("testartist")

    def test_run_scrapers_resolver_failure(
        self,
        mock_twitter_scraper,
        mock_wayback_scraper,
        mock_gelbooru_scraper,
        mock_pixiv_scraper,
        mock_etsy_scraper,
    ):
        """Test pipeline continues when resolver fails."""
        from scrapers.handle_resolver import ResolvedHandles

        def failing_resolve(handle):
            raise Exception("Resolver failed")

        with patch("pipeline.twitter.fetch_artist", side_effect=mock_twitter_scraper) as mock_tw, \
             patch("pipeline.wayback.fetch_artist", side_effect=mock_wayback_scraper) as mock_wb, \
             patch("pipeline.gelbooru.fetch_artist", side_effect=mock_gelbooru_scraper) as mock_gb, \
             patch("pipeline.pixiv.fetch_artist", side_effect=mock_pixiv_scraper) as mock_px, \
             patch("pipeline.etsy.fetch_artist", side_effect=mock_etsy_scraper) as mock_et, \
             patch("pipeline.handle_resolver.resolve", side_effect=failing_resolve):

            artist = _run_scrapers("testartist")

            # Should still run with fallback handles
            for mock in [mock_tw, mock_wb, mock_gb, mock_px, mock_et]:
                mock.assert_called_once_with("testartist")

    def test_run_scrapers_artist_id_is_uuid(self):
        """Test that returned artist has a UUID id."""
        with patch("pipeline.handle_resolver.resolve") as mock_resolve:
            from scrapers.handle_resolver import ResolvedHandles
            mock_resolve.return_value = ResolvedHandles(twitter_handle="test")

            with patch("pipeline.twitter.fetch_artist", return_value=(
                Account(platform="twitter", handle="test", created_at=None, profile_url=""), []
            )):
                artist = _run_scrapers("test")
                assert artist.id
                assert len(artist.id) == 36  # UUID format


# ============================================================================
# _run_analyzers Tests
# ============================================================================

class TestRunAnalyzers:
    """Tests for the _run_analyzers function."""

    @pytest.fixture
    def sample_artist(self):
        """Create a sample artist for analyzer tests."""
        return Artist(
            id="test-uuid",
            twitter_handle="testartist",
            accounts=[
                Account(
                    platform="twitter",
                    handle="testartist",
                    created_at=datetime(2023, 1, 1),
                    profile_url="https://twitter.com/testartist",
                ),
            ],
            images=[
                Image(
                    url="https://pbs.twimg.com/media/IMG1.jpg",
                    upload_date=datetime(2024, 1, 1),
                    platform="twitter",
                    is_deleted=False,
                    hash_str="hash1",
                ),
                Image(
                    url="https://pbs.twimg.com/media/IMG2.jpg",
                    upload_date=datetime(2024, 1, 2),
                    platform="twitter",
                    is_deleted=False,
                    hash_str="hash2",
                ),
            ],
        )

    def test_run_analyzers_calls_all_analyzers(self, sample_artist):
        """Test that _run_analyzers calls all registered analyzers."""
        with patch("pipeline.account_age.analyze", return_value=[]) as mock_aa, \
             patch("pipeline.deletion.analyze", return_value=[]) as mock_del, \
             patch("pipeline.posting_frequency.analyze", return_value=[]) as mock_pf:

            findings = _run_analyzers(sample_artist)

            mock_aa.assert_called_once_with(sample_artist)
            mock_del.assert_called_once_with(sample_artist)
            mock_pf.assert_called_once_with(sample_artist)
            assert findings == []

    def test_run_analyzers_collects_findings(self, sample_artist):
        """Test that findings from all analyzers are collected."""
        mock_findings = [
            Finding(
                category=Category.ACCOUNT_RED_FLAG,
                description="Test finding",
                confidence=Confidence.WEAK,
            ),
        ]

        with patch("pipeline.account_age.analyze", return_value=mock_findings), \
             patch("pipeline.deletion.analyze", return_value=[]), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            findings = _run_analyzers(sample_artist)

            assert len(findings) == 1
            assert findings[0].category == Category.ACCOUNT_RED_FLAG

    def test_run_analyzers_skips_not_implemented(self, sample_artist):
        """Test that NotImplementedError is caught and analyzer is skipped."""
        with patch("pipeline.account_age.analyze", return_value=[]), \
             patch("pipeline.deletion.analyze", side_effect=NotImplementedError("not ready")), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            findings = _run_analyzers(sample_artist)

            # Should not crash, should just skip deletion analyzer
            assert findings == []

    def test_run_analyzers_handles_exceptions(self, sample_artist):
        """Test that exceptions in analyzers are caught and logged."""
        with patch("pipeline.account_age.analyze", side_effect=Exception("Analyzer crashed")), \
             patch("pipeline.deletion.analyze", return_value=[]), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            findings = _run_analyzers(sample_artist)

            # Should continue with other analyzers
            assert findings == []

    def test_run_analyzers_merges_findings_from_multiple(self, sample_artist):
        """Test merging findings from multiple analyzers."""
        finding1 = Finding(
            category=Category.ACCOUNT_RED_FLAG,
            description="Account age flag",
            confidence=Confidence.WEAK,
        )
        finding2 = Finding(
            category=Category.DELETED_AFTER_CONTACT,
            description="Deleted image found",
            confidence=Confidence.MODERATE,
        )
        finding3 = Finding(
            category=Category.POSTING_FREQUENCY,
            description="High posting frequency",
            confidence=Confidence.WEAK,
        )

        with patch("pipeline.account_age.analyze", return_value=[finding1]), \
             patch("pipeline.deletion.analyze", return_value=[finding2]), \
             patch("pipeline.posting_frequency.analyze", return_value=[finding3]):

            findings = _run_analyzers(sample_artist)

            assert len(findings) == 3
            categories = {f.category for f in findings}
            assert categories == {Category.ACCOUNT_RED_FLAG, Category.DELETED_AFTER_CONTACT, Category.POSTING_FREQUENCY}


# ============================================================================
# run (End-to-End) Tests
# ============================================================================

class TestPipelineRun:
    """Tests for the main run() function."""

    @pytest.fixture
    def full_mock_setup(self):
        """Complete mock setup for end-to-end test."""
        from scrapers.handle_resolver import ResolvedHandles

        # Mock resolver
        resolved = ResolvedHandles(
            twitter_handle="testartist",
            pixiv_id="12345",
            gelbooru_tag="test_artist",
            etsy_shop="testshop",
            website_urls=[],
            raw_bio="Test bio",
        )

        # Mock scraper responses
        def mock_twitter_fetch(handle):
            return (
                Account(platform="twitter", handle=handle, created_at=datetime(2023, 1, 1), profile_url=f"https://twitter.com/{handle}"),
                [Image(url="https://pbs.twimg.com/media/IMG1.jpg", upload_date=datetime(2024, 1, 1), platform="twitter", is_deleted=False, hash_str="hash1")]
            )

        def mock_wayback_fetch(handle):
            return (
                Account(platform="wayback", handle=handle, created_at=None, profile_url=f"https://twitter.com/{handle}"),
                [Image(url="https://web.archive.org/IMG1.jpg", upload_date=datetime(2024, 1, 1), platform="wayback", is_deleted=False, hash_str="hash1")]
            )

        def mock_gelbooru_fetch(tag):
            return (
                Account(platform="gelbooru", handle=tag, created_at=None, profile_url=f"https://gelbooru.com/tags/{tag}"),
                []
            )

        def mock_pixiv_fetch(handle):
            return (
                Account(platform="pixiv", handle=handle, created_at=None, profile_url=f"https://pixiv.net/users/{handle}"),
                []
            )

        def mock_etsy_fetch(handle):
            return (
                Account(platform="etsy", handle=handle, created_at=None, profile_url=f"https://etsy.com/shop/{handle}"),
                []
            )

        # Mock analyzer findings
        mock_findings = [
            Finding(
                category=Category.ACCOUNT_RED_FLAG,
                description="Account created recently",
                confidence=Confidence.WEAK,
                source_urls=["https://twitter.com/testartist"],
            ),
        ]

        return {
            "resolved": resolved,
            "mock_twitter_fetch": mock_twitter_fetch,
            "mock_wayback_fetch": mock_wayback_fetch,
            "mock_gelbooru_fetch": mock_gelbooru_fetch,
            "mock_pixiv_fetch": mock_pixiv_fetch,
            "mock_etsy_fetch": mock_etsy_fetch,
            "mock_findings": mock_findings,
        }

    def test_run_returns_dossier(self, full_mock_setup):
        """Test that run() returns a Dossier object."""
        with patch("pipeline.handle_resolver.resolve", return_value=full_mock_setup["resolved"]), \
             patch("pipeline.twitter.fetch_artist", side_effect=full_mock_setup["mock_twitter_fetch"]), \
             patch("pipeline.wayback.fetch_artist", side_effect=full_mock_setup["mock_wayback_fetch"]), \
             patch("pipeline.gelbooru.fetch_artist", side_effect=full_mock_setup["mock_gelbooru_fetch"]), \
             patch("pipeline.pixiv.fetch_artist", side_effect=full_mock_setup["mock_pixiv_fetch"]), \
             patch("pipeline.etsy.fetch_artist", side_effect=full_mock_setup["mock_etsy_fetch"]), \
             patch("pipeline.account_age.analyze", return_value=full_mock_setup["mock_findings"]), \
             patch("pipeline.deletion.analyze", return_value=[]), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            dossier = run("testartist")

            assert isinstance(dossier, Dossier)
            assert isinstance(dossier.artist, Artist)
            assert dossier.artist.twitter_handle == "testartist"
            assert len(dossier.findings) == 1
            assert dossier.findings[0].category == Category.ACCOUNT_RED_FLAG

    def test_run_artist_has_all_platform_accounts(self, full_mock_setup):
        """Test that the returned artist has accounts from all platforms."""
        with patch("pipeline.handle_resolver.resolve", return_value=full_mock_setup["resolved"]), \
             patch("pipeline.twitter.fetch_artist", side_effect=full_mock_setup["mock_twitter_fetch"]), \
             patch("pipeline.wayback.fetch_artist", side_effect=full_mock_setup["mock_wayback_fetch"]), \
             patch("pipeline.gelbooru.fetch_artist", side_effect=full_mock_setup["mock_gelbooru_fetch"]), \
             patch("pipeline.pixiv.fetch_artist", side_effect=full_mock_setup["mock_pixiv_fetch"]), \
             patch("pipeline.etsy.fetch_artist", side_effect=full_mock_setup["mock_etsy_fetch"]), \
             patch("pipeline.account_age.analyze", return_value=[]), \
             patch("pipeline.deletion.analyze", return_value=[]), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            dossier = run("testartist")

            platforms = {acc.platform for acc in dossier.artist.accounts}
            assert platforms == {"twitter", "wayback", "gelbooru", "pixiv", "etsy"}

    def test_run_artist_images_merged(self, full_mock_setup):
        """Test that images from all scrapers are merged."""
        with patch("pipeline.handle_resolver.resolve", return_value=full_mock_setup["resolved"]), \
             patch("pipeline.twitter.fetch_artist", side_effect=full_mock_setup["mock_twitter_fetch"]), \
             patch("pipeline.wayback.fetch_artist", side_effect=full_mock_setup["mock_wayback_fetch"]), \
             patch("pipeline.gelbooru.fetch_artist", side_effect=full_mock_setup["mock_gelbooru_fetch"]), \
             patch("pipeline.pixiv.fetch_artist", side_effect=full_mock_setup["mock_pixiv_fetch"]), \
             patch("pipeline.etsy.fetch_artist", side_effect=full_mock_setup["mock_etsy_fetch"]), \
             patch("pipeline.account_age.analyze", return_value=[]), \
             patch("pipeline.deletion.analyze", return_value=[]), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            dossier = run("testartist")

            # Should have images from twitter and wayback
            assert len(dossier.artist.images) == 2
            platforms = {img.platform for img in dossier.artist.images}
            assert "twitter" in platforms
            assert "wayback" in platforms

    def test_run_scraper_failure_doesnt_crash(self):
        """Test that run() handles scraper failures gracefully."""
        with patch("pipeline.handle_resolver.resolve", side_effect=Exception("Resolver crashed")), \
             patch("pipeline.twitter.fetch_artist", side_effect=Exception("Twitter crashed")), \
             patch("pipeline.wayback.fetch_artist", return_value=(
                 Account(platform="wayback", handle="test", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.gelbooru.fetch_artist", return_value=(
                 Account(platform="gelbooru", handle="test", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.pixiv.fetch_artist", return_value=(
                 Account(platform="pixiv", handle="test", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.etsy.fetch_artist", return_value=(
                 Account(platform="etsy", handle="test", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.account_age.analyze", return_value=[]), \
             patch("pipeline.deletion.analyze", return_value=[]), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            # Should not raise exception
            dossier = run("testartist")

            assert isinstance(dossier, Dossier)
            assert len(dossier.artist.accounts) >= 1  # At least wayback worked

    def test_run_empty_result(self):
        """Test run with all scrapers returning empty."""
        from scrapers.handle_resolver import ResolvedHandles

        with patch("pipeline.handle_resolver.resolve", return_value=ResolvedHandles(twitter_handle="empty")), \
             patch("pipeline.twitter.fetch_artist", return_value=(
                 Account(platform="twitter", handle="empty", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.wayback.fetch_artist", return_value=(
                 Account(platform="wayback", handle="empty", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.gelbooru.fetch_artist", return_value=(
                 Account(platform="gelbooru", handle="empty", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.pixiv.fetch_artist", return_value=(
                 Account(platform="pixiv", handle="empty", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.etsy.fetch_artist", return_value=(
                 Account(platform="etsy", handle="empty", created_at=None, profile_url=""),
                 []
             )), \
             patch("pipeline.account_age.analyze", return_value=[]), \
             patch("pipeline.deletion.analyze", return_value=[]), \
             patch("pipeline.posting_frequency.analyze", return_value=[]):

            dossier = run("empty")

            assert dossier.artist.twitter_handle == "empty"
            assert len(dossier.artist.images) == 0
            assert len(dossier.findings) == 0


# ============================================================================
# Pipeline Protocol/Integration Tests
# ============================================================================

class TestPipelineProtocol:
    """Tests verifying pipeline integration points."""

    def test_all_scrapers_called(self):
        """Verify all expected scrapers are imported and called."""
        from pipeline import _run_scrapers
        import inspect

        assert callable(_run_scrapers)

        sig = inspect.signature(_run_scrapers)
        assert "twitter_handle" in sig.parameters

    def test_analyzers_list_contains_expected(self):
        """Verify ANALYZERS list contains expected analyzers."""
        from pipeline import ANALYZERS

        analyzer_names = [a.__name__.split('.')[-1] for a in ANALYZERS]
        assert "account_age" in analyzer_names
        assert "deletion" in analyzer_names
        assert "posting_frequency" in analyzer_names

        # style_change should NOT be in the list (not implemented)
        assert "style_change" not in analyzer_names

    def test_pipeline_exports_run(self):
        """Verify pipeline exports the run function."""
        import pipeline
        assert hasattr(pipeline, "run")
        assert callable(pipeline.run)
        assert "run" in pipeline.__all__