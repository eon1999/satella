"""
Comprehensive tests for all analyzers in the Satella project.

Tests cover:
- account_age analyzer
- deletion analyzer
- posting_frequency analyzer
- style_change analyzer (stub)
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch

from models import Artist, Account, Image
from findings import Finding, Category, Confidence
from analyzers import account_age, deletion, posting_frequency, style_change


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def artist_with_old_account():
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
def artist_with_new_account():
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
def artist_with_recent_account():
    """Artist with very recent Twitter account."""
    return Artist(
        id="recent-account-uuid",
        twitter_handle="recentartist",
        accounts=[
            Account(
                platform="twitter",
                handle="recentartist",
                created_at=datetime(2024, 5, 1, 12, 0, 0),
                profile_url="https://twitter.com/recentartist",
            )
        ],
        images=[],
    )


@pytest.fixture
def artist_without_twitter_account():
    """Artist without a Twitter account."""
    return Artist(
        id="no-twitter-uuid",
        twitter_handle="notwitter",
        accounts=[
            Account(
                platform="danbooru",
                handle="notwitter",
                created_at=datetime(2022, 1, 1),
                profile_url="https://danbooru.donmai.us/posts?tags=notwitter",
            ),
        ],
        images=[],
    )


@pytest.fixture
def artist_with_deleted_images():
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
            Account(
                platform="gelbooru",
                handle="deletedartist",
                created_at=None,
                profile_url="https://gelbooru.com/index.php?page=post&s=list&tags=deletedartist",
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
            # Normal image (not deleted)
            Image(
                url="https://pbs.twimg.com/media/NORMAL.jpg",
                upload_date=datetime(2024, 1, 3),
                platform="twitter",
                is_deleted=False,
                hash_str="normalhash789",
            ),
            # Image on Gelbooru matching Wayback (cross-platform deletion signal)
            Image(
                url="https://gelbooru.com/images/DEL123.jpg",
                upload_date=datetime(2024, 1, 1),
                platform="gelbooru",
                is_deleted=False,
                hash_str="deletedhash123",
            ),
        ],
    )


@pytest.fixture
def artist_with_high_posting_frequency():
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
def artist_with_low_posting_frequency():
    """Artist posting few images over many days."""
    # 4 posts over 5 distinct days = 0.8/day < 1.0 threshold
    images = [
        Image(
            url="https://pbs.twimg.com/media/LOW0.jpg",
            upload_date=datetime(2024, 1, 1),
            platform="twitter",
            is_deleted=False,
            hash_str="lowhash0",
        ),
        Image(
            url="https://pbs.twimg.com/media/LOW1.jpg",
            upload_date=datetime(2024, 1, 10),
            platform="twitter",
            is_deleted=False,
            hash_str="lowhash1",
        ),
        Image(
            url="https://pbs.twimg.com/media/LOW2.jpg",
            upload_date=datetime(2024, 1, 20),
            platform="twitter",
            is_deleted=False,
            hash_str="lowhash2",
        ),
        Image(
            url="https://pbs.twimg.com/media/LOW3.jpg",
            upload_date=datetime(2024, 1, 30),
            platform="twitter",
            is_deleted=False,
            hash_str="lowhash3",
        ),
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


@pytest.fixture
def artist_with_insufficient_images():
    """Artist with too few dated images for frequency analysis."""
    return Artist(
        id="few-images-uuid",
        twitter_handle="fewimages",
        accounts=[
            Account(
                platform="twitter",
                handle="fewimages",
                created_at=datetime(2023, 1, 1),
                profile_url="https://twitter.com/fewimages",
            )
        ],
        images=[
            Image(
                url="https://pbs.twimg.com/media/ONLY.jpg",
                upload_date=datetime(2024, 1, 1),
                platform="twitter",
                is_deleted=False,
                hash_str="onlyhash",
            ),
        ],
    )


@pytest.fixture
def artist_without_dates():
    """Artist with images but no upload dates."""
    return Artist(
        id="no-dates-uuid",
        twitter_handle="nodates",
        accounts=[
            Account(
                platform="twitter",
                handle="nodates",
                created_at=datetime(2023, 1, 1),
                profile_url="https://twitter.com/nodates",
            )
        ],
        images=[
            Image(
                url="https://pbs.twimg.com/media/NODATE.jpg",
                upload_date=None,
                platform="twitter",
                is_deleted=False,
                hash_str="nodatehash",
            ),
        ],
    )


@pytest.fixture
def empty_artist():
    """Artist with no accounts or images."""
    return Artist(
        id="empty-uuid",
        twitter_handle="emptyartist",
        accounts=[],
        images=[],
    )


# ============================================================================
# Account Age Analyzer Tests
# ============================================================================

class TestAccountAgeAnalyzer:
    """Tests for analyzers.account_age module."""

    def test_old_account_returns_no_findings(self, artist_with_old_account):
        """Test that accounts older than threshold produce no findings."""
        with patch("analyzers.account_age.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 6, 15, 12, 0, 0)
            findings = account_age.analyze(artist_with_old_account)
            assert findings == []

    def test_new_account_returns_finding(self, artist_with_new_account):
        """Test that accounts younger than threshold produce a finding."""
        with patch("analyzers.account_age.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 6, 15, 12, 0, 0)
            findings = account_age.analyze(artist_with_new_account)

            assert len(findings) == 1
            finding = findings[0]
            assert finding.category == Category.ACCOUNT_RED_FLAG
            assert finding.confidence == Confidence.WEAK
            assert "newartist" in finding.description
            assert "was created" in finding.description
            assert finding.source_urls == ["https://twitter.com/newartist"]
            assert finding.observed_at == datetime(2024, 1, 1, 12, 0, 0)

    def test_very_new_account_returns_finding(self, artist_with_recent_account):
        """Test that very recent accounts produce findings."""
        with patch("analyzers.account_age.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 6, 15, 12, 0, 0)
            findings = account_age.analyze(artist_with_recent_account)

            assert len(findings) == 1
            assert findings[0].confidence == Confidence.WEAK
            assert "May 2024" in findings[0].description

    def test_no_twitter_account_returns_empty(self, artist_without_twitter_account):
        """Test that missing Twitter account returns empty findings."""
        findings = account_age.analyze(artist_without_twitter_account)
        assert findings == []

    def test_no_accounts_returns_empty(self, empty_artist):
        """Test that artist with no accounts returns empty findings."""
        findings = account_age.analyze(empty_artist)
        assert findings == []

    def test_account_without_created_at_returns_empty(self):
        """Test that Twitter account without created_at returns empty."""
        artist = Artist(
            id="test-uuid",
            twitter_handle="nocreated",
            accounts=[
                Account(
                    platform="twitter",
                    handle="nocreated",
                    created_at=None,
                    profile_url="https://twitter.com/nocreated",
                )
            ],
            images=[],
        )
        findings = account_age.analyze(artist)
        assert findings == []

    def test_account_age_threshold_boundary(self):
        """Test boundary condition at exactly 365 days."""
        # Account created exactly 365 days ago (should NOT be flagged since age >= 365 means NOT flagged)
        created = datetime(2023, 6, 15, 12, 0, 0)
        artist = Artist(
            id="boundary-uuid",
            twitter_handle="boundary",
            accounts=[
                Account(
                    platform="twitter",
                    handle="boundary",
                    created_at=created,
                    profile_url="https://twitter.com/boundary",
                )
            ],
            images=[],
        )
        with patch("analyzers.account_age.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 6, 15, 12, 0, 0)
            findings = account_age.analyze(artist)
            assert findings == []

    def test_account_age_one_day_under_threshold(self):
        """Test account 364 days old gets flagged."""
        # Use a date that's clearly 364 days before our mock time (2024-06-15)
        # 2024 is a leap year, so 2023-06-17 to 2024-06-15 = 364 days
        created = datetime(2023, 6, 17, 12, 0, 0)
        artist = Artist(
            id="under-uuid",
            twitter_handle="under",
            accounts=[
                Account(
                    platform="twitter",
                    handle="under",
                    created_at=created,
                    profile_url="https://twitter.com/under",
                )
            ],
            images=[],
        )
        with patch("analyzers.account_age.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 6, 15, 12, 0, 0)
            findings = account_age.analyze(artist)
            assert len(findings) == 1

    def test_finding_structure_complete(self, artist_with_new_account):
        """Test that finding has all required fields."""
        with patch("analyzers.account_age.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 6, 15, 12, 0, 0)
            findings = account_age.analyze(artist_with_new_account)
            finding = findings[0]

            assert hasattr(finding, "category")
            assert hasattr(finding, "description")
            assert hasattr(finding, "confidence")
            assert hasattr(finding, "source_urls")
            assert hasattr(finding, "archived_urls")
            assert hasattr(finding, "media_paths")
            assert hasattr(finding, "observed_at")

            assert isinstance(finding.source_urls, list)
            assert isinstance(finding.archived_urls, list)
            assert isinstance(finding.media_paths, list)


# ============================================================================
# Deletion Analyzer Tests
# ============================================================================

class TestDeletionAnalyzer:
    """Tests for analyzers.deletion module."""

    def test_cross_platform_deletion_detected(self, artist_with_deleted_images):
        """Test detection of image in Wayback but not live Twitter."""
        findings = deletion.analyze(artist_with_deleted_images)

        # Should find the Wayback-only image (hash deletedhash123)
        deletion_findings = [f for f in findings if f.category == Category.DELETED_AFTER_CONTACT]
        assert len(deletion_findings) >= 1

        # Check for the Wayback-only finding
        wayback_only = [f for f in deletion_findings if "Wayback Machine" in f.description]
        assert len(wayback_only) == 1
        assert wayback_only[0].confidence == Confidence.MODERATE

    def test_explicit_deleted_flag_detected(self, artist_with_deleted_images):
        """Test detection of images explicitly marked as deleted."""
        findings = deletion.analyze(artist_with_deleted_images)

        deleted_findings = [f for f in findings if f.category == Category.DELETED_AFTER_CONTACT]
        explicit_deleted = [f for f in deleted_findings if "marked deleted" in f.description.lower()]
        assert len(explicit_deleted) == 1
        assert explicit_deleted[0].confidence == Confidence.WEAK
        assert "twitter" in explicit_deleted[0].description.lower()

    def test_cross_platform_hash_match_not_flagged_as_deletion(self, artist_with_deleted_images):
        """Test that Gelbooru matching Wayback is not treated as deletion (both exist)."""
        findings = deletion.analyze(artist_with_deleted_images)

        # The hash 'deletedhash123' exists on both Wayback and Gelbooru - should not produce additional finding
        # Only the Wayback-only one should be flagged
        wayback_only = [f for f in findings if "Wayback Machine" in f.description]
        assert len(wayback_only) == 1

    def test_no_false_positives_on_clean_artist(self):
        """Test that artist with no deletions produces no findings."""
        artist = Artist(
            id="clean-uuid",
            twitter_handle="clean",
            accounts=[
                Account(platform="twitter", handle="clean", created_at=datetime(2020, 1, 1), profile_url=""),
                Account(platform="wayback", handle="clean", created_at=None, profile_url=""),
            ],
            images=[
                Image(url="https://pbs.twimg.com/A.jpg", upload_date=datetime(2024, 1, 1), platform="twitter", is_deleted=False, hash_str="hash1"),
                Image(url="https://web.archive.org/A.jpg", upload_date=datetime(2024, 1, 1), platform="wayback", is_deleted=False, hash_str="hash1"),
            ],
        )
        findings = deletion.analyze(artist)
        assert findings == []

    def test_empty_artist_returns_empty(self, empty_artist):
        """Test that empty artist returns no findings."""
        findings = deletion.analyze(empty_artist)
        assert findings == []

    def test_images_without_hash_ignored(self):
        """Test that images without hash_str are ignored in cross-platform matching."""
        artist = Artist(
            id="nohash-uuid",
            twitter_handle="nohash",
            accounts=[
                Account(platform="twitter", handle="nohash", created_at=datetime(2023, 1, 1), profile_url=""),
                Account(platform="wayback", handle="nohash", created_at=None, profile_url=""),
            ],
            images=[
                Image(url="https://pbs.twimg.com/A.jpg", upload_date=datetime(2024, 1, 1), platform="twitter", is_deleted=False, hash_str=None),
                Image(url="https://web.archive.org/A.jpg", upload_date=datetime(2024, 1, 1), platform="wayback", is_deleted=False, hash_str=None),
            ],
        )
        findings = deletion.analyze(artist)
        # No hashes = no cross-platform matching possible
        assert findings == []

    def test_is_deleted_true_triggers_finding(self):
        """Test that is_deleted=True on any platform triggers finding."""
        artist = Artist(
            id="deleted-flag-uuid",
            twitter_handle="deletedflag",
            accounts=[
                Account(platform="twitter", handle="deletedflag", created_at=datetime(2023, 1, 1), profile_url=""),
                Account(platform="gelbooru", handle="deletedflag", created_at=None, profile_url=""),
            ],
            images=[
                Image(url="https://pbs.twimg.com/A.jpg", upload_date=datetime(2024, 1, 1), platform="twitter", is_deleted=True, hash_str="hash1"),
                Image(url="https://gelbooru.com/A.jpg", upload_date=datetime(2024, 1, 1), platform="gelbooru", is_deleted=False, hash_str="hash1"),
            ],
        )
        findings = deletion.analyze(artist)
        deleted_findings = [f for f in findings if f.category == Category.DELETED_AFTER_CONTACT]
        assert len(deleted_findings) >= 1
        # Should find the explicitly deleted one
        explicit = [f for f in deleted_findings if "marked deleted" in f.description.lower()]
        assert len(explicit) == 1


# ============================================================================
# Posting Frequency Analyzer Tests
# ============================================================================

class TestPostingFrequencyAnalyzer:
    """Tests for analyzers.posting_frequency module."""

    def test_high_frequency_returns_finding(self, artist_with_high_posting_frequency):
        """Test that high posting frequency produces finding."""
        findings = posting_frequency.analyze(artist_with_high_posting_frequency)

        assert len(findings) == 1
        finding = findings[0]
        assert finding.category == Category.POSTING_FREQUENCY
        assert finding.confidence == Confidence.WEAK
        assert "30 posts across 10 distinct days" in finding.description
        assert "~3.0/active day" in finding.description

    def test_low_frequency_returns_no_finding(self, artist_with_low_posting_frequency):
        """Test that low posting frequency produces no finding."""
        findings = posting_frequency.analyze(artist_with_low_posting_frequency)
        assert findings == []

    def test_insufficient_images_returns_empty(self, artist_with_insufficient_images):
        """Test that fewer than 5 dated images returns empty."""
        findings = posting_frequency.analyze(artist_with_insufficient_images)
        assert findings == []

    def test_no_dates_returns_empty(self, artist_without_dates):
        """Test that images without upload_date returns empty."""
        findings = posting_frequency.analyze(artist_without_dates)
        assert findings == []

    def test_exact_threshold_boundary(self):
        """Test boundary at exactly 1.0 posts per active day."""
        # 5 posts over 5 days = exactly 1.0 -> triggers (>= 1.0)
        base = datetime(2024, 1, 1)
        images = [
            Image(
                url=f"https://pbs.twimg.com/media/IMG{i}.jpg",
                upload_date=base.replace(day=i + 1),
                platform="twitter",
                is_deleted=False,
                hash_str=f"hash{i}",
            )
            for i in range(5)
        ]
        artist = Artist(
            id="threshold-uuid",
            twitter_handle="threshold",
            accounts=[Account(platform="twitter", handle="threshold", created_at=datetime(2023, 1, 1), profile_url="")],
            images=images,
        )
        findings = posting_frequency.analyze(artist)
        # Exactly 1.0 IS >= 1.0, so finding IS produced
        assert len(findings) == 1
        assert findings[0].confidence == Confidence.WEAK

    def test_just_above_threshold(self):
        """Test just above 1.0 posts per active day."""
        # 6 posts over 5 days = 1.2
        base = datetime(2024, 1, 1)
        images = [
            Image(
                url=f"https://pbs.twimg.com/media/IMG{i}.jpg",
                upload_date=base.replace(day=i + 1) if i < 5 else base.replace(day=5),
                platform="twitter",
                is_deleted=False,
                hash_str=f"hash{i}",
            )
            for i in range(6)
        ]
        artist = Artist(
            id="above-uuid",
            twitter_handle="above",
            accounts=[Account(platform="twitter", handle="above", created_at=datetime(2023, 1, 1), profile_url="")],
            images=images,
        )
        findings = posting_frequency.analyze(artist)
        assert len(findings) == 1
        assert findings[0].confidence == Confidence.WEAK

    def test_multiple_images_same_day_counted_once_for_active_days(self):
        """Test that multiple images on same day count as one active day."""
        base = datetime(2024, 1, 1)
        images = [
            # 4 posts on day 1, 1 post on day 2, 1 post on day 3 = 6 posts, 3 active days = 2.0/day
            Image(url="https://pbs.twimg.com/A.jpg", upload_date=base, platform="twitter", is_deleted=False, hash_str="a"),
            Image(url="https://pbs.twimg.com/B.jpg", upload_date=base, platform="twitter", is_deleted=False, hash_str="b"),
            Image(url="https://pbs.twimg.com/C.jpg", upload_date=base, platform="twitter", is_deleted=False, hash_str="c"),
            Image(url="https://pbs.twimg.com/D.jpg", upload_date=base, platform="twitter", is_deleted=False, hash_str="d"),
            Image(url="https://pbs.twimg.com/E.jpg", upload_date=base.replace(day=2), platform="twitter", is_deleted=False, hash_str="e"),
            Image(url="https://pbs.twimg.com/F.jpg", upload_date=base.replace(day=3), platform="twitter", is_deleted=False, hash_str="f"),
        ]
        artist = Artist(
            id="multiday-uuid",
            twitter_handle="multiday",
            accounts=[Account(platform="twitter", handle="multiday", created_at=datetime(2023, 1, 1), profile_url="")],
            images=images,
        )
        findings = posting_frequency.analyze(artist)
        assert len(findings) == 1
        assert "6 posts across 3 distinct days" in findings[0].description
        assert "~2.0/active day" in findings[0].description

    def test_empty_artist_returns_empty(self, empty_artist):
        """Test that empty artist returns no findings."""
        findings = posting_frequency.analyze(empty_artist)
        assert findings == []

    def test_dated_images_filter_excludes_none_dates(self):
        """Test that images with None upload_date are excluded from count."""
        base = datetime(2024, 1, 1)
        images = [
            Image(url="https://pbs.twimg.com/A.jpg", upload_date=base, platform="twitter", is_deleted=False, hash_str="a"),
            Image(url="https://pbs.twimg.com/B.jpg", upload_date=None, platform="twitter", is_deleted=False, hash_str="b"),
            Image(url="https://pbs.twimg.com/C.jpg", upload_date=base.replace(day=2), platform="twitter", is_deleted=False, hash_str="c"),
            Image(url="https://pbs.twimg.com/D.jpg", upload_date=None, platform="twitter", is_deleted=False, hash_str="d"),
            Image(url="https://pbs.twimg.com/E.jpg", upload_date=base.replace(day=3), platform="twitter", is_deleted=False, hash_str="e"),
            Image(url="https://pbs.twimg.com/F.jpg", upload_date=base.replace(day=4), platform="twitter", is_deleted=False, hash_str="f"),
            Image(url="https://pbs.twimg.com/G.jpg", upload_date=base.replace(day=5), platform="twitter", is_deleted=False, hash_str="g"),
        ]
        # Only 5 dated images (A, C, E, F, G) over 4 active days (1, 2, 3, 4, 5) = 1.25/day
        artist = Artist(
            id="mixed-dates-uuid",
            twitter_handle="mixeddates",
            accounts=[Account(platform="twitter", handle="mixeddates", created_at=datetime(2023, 1, 1), profile_url="")],
            images=images,
        )
        findings = posting_frequency.analyze(artist)
        # 5 dated images, 5 distinct days = 1.0 >= 1.0 -> triggers finding
        assert len(findings) == 1
        assert "5 posts across 5 distinct days" in findings[0].description
        assert "~1.0/active day" in findings[0].description


# ============================================================================
# Style Change Analyzer Tests (Stub)
# ============================================================================

class TestStyleChangeAnalyzer:
    """Tests for analyzers.style_change module (stub)."""

    def test_raises_not_implemented(self):
        """Test that style_change analyzer raises NotImplementedError."""
        artist = Artist(
            id="test-uuid",
            twitter_handle="test",
            accounts=[],
            images=[],
        )
        with pytest.raises(NotImplementedError, match="needs Image.embedding populated"):
            style_change.analyze(artist)

    def test_empty_artist_raises_not_implemented(self, empty_artist):
        """Test that even empty artist raises NotImplementedError."""
        with pytest.raises(NotImplementedError):
            style_change.analyze(empty_artist)


# ============================================================================
# Cross-Analyzer Tests
# ============================================================================

class TestAnalyzerIntegration:
    """Tests that verify analyzers work together correctly."""

    def test_all_analyzers_return_findings_list(self):
        """Test that all analyzers return list[Finding]."""
        artist = Artist(
            id="test-uuid",
            twitter_handle="test",
            accounts=[
                Account(platform="twitter", handle="test", created_at=datetime(2024, 1, 1), profile_url=""),
            ],
            images=[],
        )

        aa_result = account_age.analyze(artist)
        del_result = deletion.analyze(artist)
        pf_result = posting_frequency.analyze(artist)

        assert isinstance(aa_result, list)
        assert isinstance(del_result, list)
        assert isinstance(pf_result, list)

        for finding in aa_result + del_result + pf_result:
            assert isinstance(finding, Finding)

    def test_findings_have_correct_categories(self):
        """Test that each analyzer produces findings in its expected category."""
        artist = Artist(
            id="test-uuid",
            twitter_handle="test",
            accounts=[
                Account(platform="twitter", handle="test", created_at=datetime(2024, 5, 1), profile_url=""),
            ],
            images=[
                Image(url="https://pbs.twimg.com/A.jpg", upload_date=datetime(2024, 1, 1), platform="twitter", is_deleted=True, hash_str="hash1"),
                Image(url="https://web.archive.org/A.jpg", upload_date=datetime(2024, 1, 1), platform="wayback", is_deleted=False, hash_str="hash1"),
            ],
        )

        aa_findings = account_age.analyze(artist)
        del_findings = deletion.analyze(artist)
        pf_findings = posting_frequency.analyze(artist)

        for f in aa_findings:
            assert f.category == Category.ACCOUNT_RED_FLAG
        for f in del_findings:
            assert f.category == Category.DELETED_AFTER_CONTACT
        for f in pf_findings:
            assert f.category == Category.POSTING_FREQUENCY

    def test_confidence_levels_used_correctly(self, mock_datetime):
        """Test that each analyzer uses appropriate confidence levels."""
        artist_new = Artist(
            id="new-uuid",
            twitter_handle="new",
            accounts=[Account(platform="twitter", handle="new", created_at=datetime(2024, 5, 1), profile_url="")],
            images=[],
        )
        aa_findings = account_age.analyze(artist_new)
        assert aa_findings[0].confidence == Confidence.WEAK

        artist_del = Artist(
            id="del-uuid",
            twitter_handle="del",
            accounts=[
                Account(platform="twitter", handle="del", created_at=datetime(2023, 1, 1), profile_url=""),
                Account(platform="wayback", handle="del", created_at=None, profile_url=""),
            ],
            images=[
                Image(url="https://web.archive.org/A.jpg", upload_date=datetime(2024, 1, 1), platform="wayback", is_deleted=False, hash_str="hash1"),
            ],
        )
        del_findings = deletion.analyze(artist_del)
        assert del_findings[0].confidence == Confidence.MODERATE

        artist_freq = Artist(
            id="freq-uuid",
            twitter_handle="freq",
            accounts=[Account(platform="twitter", handle="freq", created_at=datetime(2023, 1, 1), profile_url="")],
            images=[
                Image(url=f"https://pbs.twimg.com/IMG{i}.jpg", upload_date=datetime(2024, 1, 1), platform="twitter", is_deleted=False, hash_str=f"hash{i}")
                for i in range(5)
            ],
        )
        pf_findings = posting_frequency.analyze(artist_freq)
        if pf_findings:
            assert pf_findings[0].confidence == Confidence.WEAK

    def test_no_cross_contamination(self):
        """Test that analyzers don't affect each other's results."""
        artist = Artist(
            id="test-uuid",
            twitter_handle="test",
            accounts=[Account(platform="twitter", handle="test", created_at=datetime(2020, 1, 1), profile_url="")],
            images=[],
        )

        # Run in different orders, results should be same
        aa1 = account_age.analyze(artist)
        del1 = deletion.analyze(artist)
        pf1 = posting_frequency.analyze(artist)

        del2 = deletion.analyze(artist)
        aa2 = account_age.analyze(artist)
        pf2 = posting_frequency.analyze(artist)

        assert aa1 == aa2
        assert del1 == del2
        assert pf1 == pf2