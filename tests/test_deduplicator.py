"""Tests for the deduplicator module."""

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.config import Config, DeduplicationConfig
from src.database import ArticleFingerprint
from src.deduplicator import Deduplicator
from src.models import Message, SourceType


@pytest.fixture
def mock_config(tmp_path: Path) -> Config:
    """Create a mock config for testing."""
    return Config(
        telegram_api_id=12345,
        telegram_api_hash="hash",
        telegram_session_string="session",
        telegram_bot_token="token",
        output_channel_id="@channel",
        openrouter_api_key="test_key",
        llm_model="test-model",
        deduplication=DeduplicationConfig(
            enabled=True,
            similarity_threshold=0.6,
            keyword_similarity_threshold=0.3,
            ttl_days=3,
        ),
        dedup_db_path=str(tmp_path / ".dedup.db"),
    )


@pytest.fixture
def sample_message() -> Message:
    """Create a sample message for testing."""
    return Message(
        id=1,
        channel_username="test_channel",
        channel_title="Test Channel",
        text="Iran signs nuclear deal with EU in historic agreement",
        timestamp=datetime.now(),
        url="https://example.com/article1",
        source_type=SourceType.RSS,
    )


class TestDeduplicator:
    """Tests for the Deduplicator class."""

    def test_start_stop(self, mock_config: Config) -> None:
        """Test starting and stopping the deduplicator."""
        dedup = Deduplicator(mock_config)
        dedup.start()
        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_extract_features_success(
        self, mock_openai: MagicMock, mock_config: Config, sample_message: Message
    ) -> None:
        """Test successful feature extraction."""
        # Mock the LLM response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = """{
            "topic": "nuclear_diplomacy",
            "entities": ["Iran", "EU"],
            "event_type": "announcement",
            "keywords": ["nuclear", "deal", "historic"]
        }"""
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        fp = dedup.extract_features(sample_message)

        assert fp is not None
        assert fp.topic == "nuclear_diplomacy"
        assert fp.entities == ["Iran", "EU"]
        assert fp.event_type == "announcement"
        assert fp.keywords == ["nuclear", "deal", "historic"]
        assert fp.url == sample_message.url
        assert fp.source == sample_message.channel_title

        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_extract_features_with_markdown_response(
        self, mock_openai: MagicMock, mock_config: Config, sample_message: Message
    ) -> None:
        """Test feature extraction with markdown code blocks."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = """```json
{
    "topic": "politics",
    "entities": ["Iran"],
    "event_type": "report",
    "keywords": ["news"]
}
```"""
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        fp = dedup.extract_features(sample_message)

        assert fp is not None
        assert fp.topic == "politics"
        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_extract_features_empty_response(
        self, mock_openai: MagicMock, mock_config: Config, sample_message: Message
    ) -> None:
        """Test feature extraction with empty LLM response."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = ""
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        fp = dedup.extract_features(sample_message)

        assert fp is None
        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_extract_features_invalid_json(
        self, mock_openai: MagicMock, mock_config: Config, sample_message: Message
    ) -> None:
        """Test feature extraction with invalid JSON response."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "not valid json"
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        fp = dedup.extract_features(sample_message)

        assert fp is None
        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_extract_features_missing_topic(
        self, mock_openai: MagicMock, mock_config: Config, sample_message: Message
    ) -> None:
        """Test feature extraction with missing topic field."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = """{
            "entities": ["Iran"],
            "event_type": "report",
            "keywords": ["news"]
        }"""
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        fp = dedup.extract_features(sample_message)

        assert fp is None
        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_extract_features_api_error(
        self, mock_openai: MagicMock, mock_config: Config, sample_message: Message
    ) -> None:
        """Test feature extraction with API error."""
        mock_openai.return_value.chat.completions.create.side_effect = Exception(
            "API Error"
        )

        dedup = Deduplicator(mock_config)
        dedup.start()

        fp = dedup.extract_features(sample_message)

        assert fp is None
        dedup.stop()

    def test_is_duplicate_url_match(self, mock_config: Config) -> None:
        """Test duplicate detection by URL match."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        # Store a fingerprint
        fp = ArticleFingerprint(
            url="https://example.com/article",
            title="Test",
            topic="news",
            entities=["Iran"],
            event_type="report",
            keywords=["test"],
            source="Reuters",
        )
        dedup.store(fp)

        # Same URL should be duplicate
        assert dedup.is_duplicate(fp) is True
        dedup.stop()

    def test_is_duplicate_entity_overlap(self, mock_config: Config) -> None:
        """Test duplicate detection by entity and keyword overlap."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        # Store original
        original = ArticleFingerprint(
            url="https://example.com/original",
            title="Original Article",
            topic="nuclear_diplomacy",
            entities=["Iran", "EU", "IAEA"],
            event_type="announcement",
            keywords=["nuclear", "deal", "agreement"],
            source="Reuters",
        )
        dedup.store(original)

        # Similar article with 66% entity overlap and keyword overlap
        similar = ArticleFingerprint(
            url="https://example.com/similar",
            title="Similar Article",
            topic="nuclear_diplomacy",
            entities=["Iran", "EU"],  # 2 out of 3 entities match
            event_type="report",
            keywords=["nuclear", "deal"],  # 2 out of 3 keywords match
            source="BBC",
        )

        assert dedup.is_duplicate(similar) is True
        dedup.stop()

    def test_is_duplicate_low_overlap(self, mock_config: Config) -> None:
        """Test that low entity overlap is not duplicate."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        original = ArticleFingerprint(
            url="https://example.com/original",
            title="Original",
            topic="politics",
            entities=["Iran", "EU", "USA", "UK"],
            event_type="announcement",
            keywords=["nuclear"],
            source="Reuters",
        )
        dedup.store(original)

        # Only 25% overlap (1 out of 4)
        different = ArticleFingerprint(
            url="https://example.com/different",
            title="Different",
            topic="politics",
            entities=["Iran", "China", "Russia"],
            event_type="report",
            keywords=["trade"],
            source="BBC",
        )

        assert dedup.is_duplicate(different) is False
        dedup.stop()

    def test_is_duplicate_cross_topic(self, mock_config: Config) -> None:
        """Test that high entity and keyword overlap across topics IS a duplicate."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        original = ArticleFingerprint(
            url="https://example.com/original",
            title="Original",
            topic="politics",
            entities=["Iran", "EU"],
            event_type="announcement",
            keywords=["nuclear", "agreement"],
            source="Reuters",
        )
        dedup.store(original)

        # Same entities, overlapping keywords, different topic — still duplicate
        similar = ArticleFingerprint(
            url="https://example.com/different",
            title="Different",
            topic="diplomacy",
            entities=["Iran", "EU"],
            event_type="report",
            keywords=["nuclear", "deal"],
            source="BBC",
        )

        assert dedup.is_duplicate(similar) is True
        dedup.stop()

    def test_is_duplicate_different_entities_different_topic(
        self, mock_config: Config
    ) -> None:
        """Test that low entity overlap with different topic is NOT duplicate."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        original = ArticleFingerprint(
            url="https://example.com/original",
            title="Original",
            topic="politics",
            entities=["Iran", "EU", "IAEA", "Vienna"],
            event_type="announcement",
            keywords=["nuclear"],
            source="Reuters",
        )
        dedup.store(original)

        # Different entities and different topic
        different = ArticleFingerprint(
            url="https://example.com/different",
            title="Different",
            topic="sports",
            entities=["Iran", "FIFA", "Qatar"],
            event_type="report",
            keywords=["football"],
            source="BBC",
        )

        assert dedup.is_duplicate(different) is False
        dedup.stop()

    def test_is_duplicate_cross_topic_high_overlap(self, mock_config: Config) -> None:
        """Regression test: same event with variant topic labels must be caught."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        # Article about Iran-EU nuclear talks labeled as "nuclear negotiations"
        original = ArticleFingerprint(
            url="https://example.com/original",
            title="Iran and EU resume nuclear talks in Vienna",
            topic="nuclear negotiations",
            entities=["Iran", "EU", "Vienna", "IAEA"],
            event_type="announcement",
            keywords=["nuclear", "talks"],
            source="Reuters",
        )
        dedup.store(original)

        # Same event but labeled with a different topic — keywords also overlap
        variant = ArticleFingerprint(
            url="https://example.com/variant",
            title="EU-Iran nuclear discussions continue",
            topic="diplomacy",
            entities=["Iran", "EU", "Vienna", "IAEA"],
            event_type="report",
            keywords=["nuclear", "talks", "diplomacy"],
            source="BBC",
        )

        assert dedup.is_duplicate(variant) is True
        dedup.stop()

    def test_is_duplicate_high_entity_low_keyword(self, mock_config: Config) -> None:
        """Test that high entity overlap but low keyword overlap is NOT duplicate."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        # Store article about protests
        original = ArticleFingerprint(
            url="https://example.com/protests",
            title="Thousands march worldwide in solidarity with Iran",
            topic="military",
            entities=["Iran", "US", "Israel"],
            event_type="report",
            keywords=["protests", "solidarity", "march", "worldwide"],
            source="Reuters",
        )
        dedup.store(original)

        # Different story about civilian experience — same entities, different keywords
        different = ArticleFingerprint(
            url="https://example.com/civilians",
            title="Our hearts were shaking: Tehran residents endure bombing",
            topic="military",
            entities=["Iran", "US", "Israel"],  # 100% entity overlap
            event_type="report",
            keywords=["civilians", "bombing", "Tehran", "endure"],  # 0% keyword overlap
            source="BBC",
        )

        assert dedup.is_duplicate(different) is False
        dedup.stop()

    def test_is_duplicate_both_overlap(self, mock_config: Config) -> None:
        """Test that both entity and keyword overlap above threshold = duplicate."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        original = ArticleFingerprint(
            url="https://example.com/original",
            title="Iran nuclear deal talks resume in Vienna",
            topic="diplomacy",
            entities=["Iran", "EU", "IAEA"],
            event_type="announcement",
            keywords=["nuclear", "deal", "talks", "Vienna"],
            source="Reuters",
        )
        dedup.store(original)

        # Same story from different source — both entity and keyword overlap high
        similar = ArticleFingerprint(
            url="https://example.com/similar",
            title="Nuclear negotiations continue between Iran and EU",
            topic="diplomacy",
            entities=["Iran", "EU", "IAEA"],  # 100% entity overlap
            event_type="report",
            keywords=["nuclear", "deal", "negotiations"],  # 2/5 = 40% keyword overlap
            source="BBC",
        )

        assert dedup.is_duplicate(similar) is True
        dedup.stop()

    def test_is_duplicate_case_insensitive(self, mock_config: Config) -> None:
        """Test that entity and keyword comparison is case insensitive."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        original = ArticleFingerprint(
            url="https://example.com/original",
            title="Original",
            topic="news",
            entities=["IRAN", "EU"],
            event_type="announcement",
            keywords=["NUCLEAR", "deal"],
            source="Reuters",
        )
        dedup.store(original)

        # Same entities and keywords in different case
        similar = ArticleFingerprint(
            url="https://example.com/similar",
            title="Similar",
            topic="news",
            entities=["iran", "eu"],  # Lowercase
            event_type="report",
            keywords=["nuclear", "Deal"],  # Mixed case
            source="BBC",
        )

        assert dedup.is_duplicate(similar) is True
        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_process_messages_filters_duplicates(
        self, mock_openai: MagicMock, mock_config: Config
    ) -> None:
        """Test that process_messages filters duplicates."""
        # Mock LLM responses
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = """{
            "topic": "news",
            "entities": ["Iran", "EU"],
            "event_type": "report",
            "keywords": ["test"]
        }"""
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        messages = [
            Message(
                id=1,
                channel_username="ch1",
                channel_title="Channel 1",
                text="Article about Iran and EU",
                timestamp=datetime.now(),
                url="https://example.com/1",
            ),
            Message(
                id=2,
                channel_username="ch2",
                channel_title="Channel 2",
                text="Similar article about Iran and EU",
                timestamp=datetime.now(),
                url="https://example.com/2",
            ),
        ]

        # First message should be kept, second filtered as duplicate
        unique = dedup.process_messages(messages)

        # Both have same extracted features, second should be duplicate
        assert len(unique) == 1
        assert unique[0].url == "https://example.com/1"

        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_rollback_last_batch_forgets_only_the_last_batch(
        self, mock_openai: MagicMock, mock_config: Config
    ) -> None:
        """Rollback deletes the last batch's fingerprints and keeps older ones."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        def message(msg_id: int, entity: str) -> Message:
            mock_response.choices[0].message.content = (
                f'{{"topic": "{entity}", "entities": ["{entity}"], '
                f'"event_type": "report", "keywords": ["{entity}"]}}'
            )
            return Message(
                id=msg_id,
                channel_username="ch",
                channel_title="Channel",
                text=f"Article about {entity}",
                timestamp=datetime.now(),
                url=f"https://example.com/{msg_id}",
            )

        older = message(1, "Tehran")
        assert dedup.process_messages([older]) == [older]

        newer = message(2, "Isfahan")
        assert dedup.process_messages([newer]) == [newer]

        assert dedup.rollback_last_batch() == 1
        assert dedup.rollback_last_batch() == 0
        assert dedup._db.url_exists("https://example.com/1")
        assert not dedup._db.url_exists("https://example.com/2")
        # The forgotten message is unique again, so a retried window keeps it.
        assert dedup.process_messages([newer]) == [newer]

        dedup.stop()

    @patch("src.deduplicator.OpenAI")
    def test_process_messages_keeps_failed_extractions(
        self, mock_openai: MagicMock, mock_config: Config
    ) -> None:
        """Test that messages with failed extraction are kept."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "invalid json"
        mock_openai.return_value.chat.completions.create.return_value = mock_response

        dedup = Deduplicator(mock_config)
        dedup.start()

        messages = [
            Message(
                id=1,
                channel_username="ch1",
                channel_title="Channel 1",
                text="Article",
                timestamp=datetime.now(),
                url="https://example.com/1",
            ),
        ]

        unique = dedup.process_messages(messages)

        # Message should be kept despite failed extraction
        assert len(unique) == 1

        dedup.stop()

    def test_process_messages_disabled(self, mock_config: Config) -> None:
        """Test that disabled deduplication returns all messages."""
        mock_config.deduplication.enabled = False

        dedup = Deduplicator(mock_config)
        dedup.start()

        messages = [
            Message(
                id=1,
                channel_username="ch1",
                channel_title="Channel 1",
                text="Article 1",
                timestamp=datetime.now(),
                url="https://example.com/1",
            ),
            Message(
                id=2,
                channel_username="ch2",
                channel_title="Channel 2",
                text="Article 2",
                timestamp=datetime.now(),
                url="https://example.com/2",
            ),
        ]

        unique = dedup.process_messages(messages)

        assert len(unique) == 2

        dedup.stop()

    def test_cleanup(self, mock_config: Config) -> None:
        """Test cleanup method."""
        dedup = Deduplicator(mock_config)
        dedup.start()

        # Store and cleanup
        fp = ArticleFingerprint(
            url="https://example.com/1",
            title="Test",
            topic="news",
            entities=[],
            event_type="report",
            keywords=[],
            source="BBC",
        )
        dedup.store(fp)

        deleted = dedup.cleanup()
        assert deleted == 0  # Recent entry not cleaned

        dedup.stop()


class TestParseJsonResponseCoverage:
    """Tests for _parse_json_response validation branches."""

    def test_non_list_entities_returns_none(self, mock_config: Config) -> None:
        """A response whose entities field is not a list is rejected."""
        dedup = Deduplicator(mock_config)
        result = dedup._parse_json_response('{"topic": "x", "entities": "not-a-list"}')
        assert result is None
