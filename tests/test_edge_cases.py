"""Boundary behavior: empty input, unstarted clients and falsy results."""

import asyncio
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src import main as main_module
from src.bale_bot import BaleBot
from src.cadence import CadenceChangeReason, CadenceDecision, IntensityLevel
from src.cloudflare_radar import CloudflareRadarMonitor
from src.config import Config, DeduplicationConfig, _load_sources_yaml
from src.database import ArticleFingerprint
from src.deduplicator import Deduplicator
from src.main import NewsSummarizer
from src.message_utils import MAX_MESSAGE_LENGTH, split_message
from src.models import Message, Summary, TrafficChange
from src.rss_reader import RSSReader, _extract_entry_text
from src.summarizer import Summarizer
from src.telegram_reader import TelegramReader


def fingerprint(url: str, entities: list[str]) -> ArticleFingerprint:
    return ArticleFingerprint(
        url=url,
        title=f"Title of {url}",
        topic="politics",
        entities=entities,
        event_type="report",
        keywords=["vote"],
        source="Feed",
    )


async def test_bale_retry_loop_skips_flush_when_queue_is_empty(sample_config: Config) -> None:
    bot = BaleBot("token", "channel")
    bot._queue = []
    with (
        patch(
            "src.bale_bot.asyncio.sleep",
            new_callable=AsyncMock,
            side_effect=[None, asyncio.CancelledError()],
        ),
        patch.object(bot, "_flush_queue", new_callable=AsyncMock) as flush,
        pytest.raises(asyncio.CancelledError),
    ):
        await bot._retry_loop()
    flush.assert_not_awaited()


async def test_radar_stop_before_start_still_saves_state(radar_config: Config) -> None:
    monitor = CloudflareRadarMonitor(radar_config)
    with patch.object(monitor, "_save_state") as save:
        await monitor.stop()
    save.assert_called_once_with()
    assert monitor._http_client is None


@pytest.mark.parametrize("content", [None, '{"last_traffic_value": 7}'])
def test_radar_loads_missing_or_partial_state(
    radar_config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str | None
) -> None:
    state = tmp_path / "radar.json"
    if content is not None:
        state.write_text(content)
    monkeypatch.setattr("src.cloudflare_radar.RADAR_STATE_FILE", state)
    monitor = CloudflareRadarMonitor(radar_config)
    monitor._load_state()
    assert monitor._last_traffic_value == (None if content is None else 7)
    assert monitor._last_alert_timestamp is None


async def test_radar_cooldown_does_not_suppress_opposite_direction(radar_config: Config) -> None:
    monitor = CloudflareRadarMonitor(
        replace(
            radar_config,
            radar_monitor=replace(radar_config.radar_monitor, alert_cooldown_hours=6),
        )
    )
    monitor._last_alert_timestamp = datetime.now()
    monitor._last_alert_direction = "spike"
    change = TrafficChange(
        timestamp=datetime.now(), current_value=40, previous_value=100, change_percent=-60
    )
    with (
        patch.object(monitor, "get_cloudflare_anomalies", new_callable=AsyncMock, return_value=[]),
        patch.object(monitor, "detect_traffic_change", new_callable=AsyncMock, return_value=change),
        patch.object(monitor, "_save_state"),
    ):
        alerts = await monitor.check_all()
    assert [alert.change_percent for alert in alerts] == [-60]
    assert monitor._last_alert_direction == "drop"


def test_config_ignores_non_list_rss_feeds(tmp_path: Path) -> None:
    path = tmp_path / "channels.yaml"
    path.write_text("channels: [one]\nrss_feeds: not-a-list\n")
    channels, feeds, *_ = _load_sources_yaml(path)
    assert channels == ["one"]
    assert feeds == []


@pytest.fixture
def dedup(sample_config: Config, tmp_path: Path) -> Deduplicator:
    return Deduplicator(
        replace(
            sample_config,
            deduplication=DeduplicationConfig(enabled=True),
            dedup_db_path=str(tmp_path / "dedup.db"),
        )
    )


def test_articles_without_entities_are_not_duplicates(dedup: Deduplicator) -> None:
    dedup.start()
    try:
        assert dedup.store(fingerprint("https://example.com/a", []))
        assert dedup.is_duplicate(fingerprint("https://example.com/b", [])) is False
    finally:
        dedup.stop()


def test_failed_store_keeps_message_but_is_not_rolled_back(
    dedup: Deduplicator, sample_messages: list[Message]
) -> None:
    with (
        patch.object(dedup, "extract_features", return_value=fingerprint("https://x.test", ["A"])),
        patch.object(dedup, "is_duplicate", return_value=False),
        patch.object(dedup, "store", return_value=False),
    ):
        assert dedup.process_messages(sample_messages[:1]) == sample_messages[:1]
    assert dedup._last_batch_urls == []


async def test_rss_message_without_url_is_not_marked_seen(
    sample_config: Config,
    sample_rss_messages: list[Message],
    sample_summary: Summary,
) -> None:
    app = NewsSummarizer(sample_config)
    message = replace(sample_rss_messages[0], url="", channel_username="", text="Iran news")
    with (
        patch.object(
            app.telegram_reader, "get_all_channel_updates", new_callable=AsyncMock, return_value=[]
        ),
        patch.object(
            app.rss_reader, "get_all_feed_updates", new_callable=AsyncMock, return_value=[message]
        ),
        patch.object(app.summarizer, "summarize_news", return_value=sample_summary) as summarize,
        patch.object(app.output_writer, "post_summary", new_callable=AsyncMock, return_value=True),
    ):
        await app._summarize_job()
    summarize.assert_called_once()
    assert app._last_check is not None
    assert app._seen_urls == set()


async def test_probe_reescalation_reschedules_without_a_notice(cadence_config: Config) -> None:
    app = NewsSummarizer(cadence_config)
    assert app.cadence_controller is not None
    decision = CadenceDecision(
        previous_interval=15,
        new_interval=5,
        level=IntensityLevel.SURGE,
        reason=CadenceChangeReason.NEWS_VOLUME,
        previous_level=IntensityLevel.ELEVATED,
    )
    with (
        patch.object(
            app.telegram_reader, "get_all_channel_updates", new_callable=AsyncMock, return_value=[]
        ),
        patch.object(
            app.rss_reader, "get_all_feed_updates", new_callable=AsyncMock, return_value=[]
        ),
        patch.object(app.cadence_controller, "consider_escalation", return_value=decision),
        patch.object(app.scheduler, "reschedule_job") as reschedule,
        patch.object(app, "_post_cadence_notice", new_callable=AsyncMock) as notice,
    ):
        await app._probe_intensity_job()
    reschedule.assert_called_once_with("summarize_news", trigger="interval", minutes=5)
    notice.assert_not_awaited()


async def test_main_with_sources_does_not_warn(sample_config: Config) -> None:
    app = MagicMock(start=AsyncMock(), stop=AsyncMock())
    with (
        patch.object(Config, "from_env", return_value=sample_config),
        patch.object(main_module, "NewsSummarizer", return_value=app),
        patch("src.main.asyncio.get_running_loop", return_value=MagicMock()),
        patch("src.main.asyncio.Event", return_value=MagicMock(wait=AsyncMock())),
        patch.object(main_module.logger, "warning") as warning,
    ):
        await main_module.main()
    warning.assert_not_called()
    app.stop.assert_awaited_once()


def test_split_message_starting_with_an_oversized_line() -> None:
    line = "x" * (MAX_MESSAGE_LENGTH + 1)
    assert split_message(f"{line}\nshort") == [line, "short"]


def test_split_message_of_only_blank_paragraphs_is_empty() -> None:
    assert split_message("\n\n" * MAX_MESSAGE_LENGTH) == []


async def test_rss_stop_before_start_is_a_no_op(sample_config: Config) -> None:
    reader = RSSReader(sample_config)
    await reader.stop()
    assert reader._client is None


@pytest.mark.parametrize(
    "extra", [{"content": "plain string"}, {"summary": "<br/>"}], ids=["non-list", "only-tags"]
)
def test_rss_entry_without_usable_body_keeps_title(extra: dict[str, str]) -> None:
    assert _extract_entry_text({"title": "Title", **extra}) == "Title"


@pytest.mark.parametrize("responses", [[None], ["English summary", None]])
def test_two_stage_skips_failed_english_stage(
    sample_config: Config, responses: list[str | None]
) -> None:
    summarizer = Summarizer(replace(sample_config, two_stage_summarization=True))
    message = Message(
        id=1,
        channel_username="feed",
        channel_title="Feed",
        text="English only news",
        timestamp=datetime(2024, 1, 1),
    )
    with patch.object(summarizer, "_call_llm", side_effect=responses) as call:
        assert summarizer.summarize_news([message]) is None
    assert call.call_count == len(responses)


@pytest.mark.parametrize(("reason", "warnings"), [("stop", 0), ("length", 1)])
def test_only_truncated_llm_output_warns(sample_config: Config, reason: str, warnings: int) -> None:
    summarizer = Summarizer(sample_config)
    response = MagicMock()
    response.choices = [MagicMock(finish_reason=reason)]
    response.choices[0].message.content = "Complete text"
    with (
        patch.object(summarizer._client.chat.completions, "create", return_value=response),
        patch("src.summarizer.logger.warning") as warning,
    ):
        content = summarizer._call_llm(model="m", system_prompt="s", user_prompt="u")
    assert content == "Complete text"
    assert warning.call_count == warnings


async def test_missing_telegram_history_returns_no_messages(sample_config: Config) -> None:
    reader = TelegramReader(sample_config)
    client = MagicMock(get_chat=AsyncMock())
    client.get_chat_history.return_value = None
    reader._client = client
    with patch("src.telegram_reader.logger.error") as error:
        assert await reader.get_recent_messages("channel", datetime(2024, 1, 1)) == []
    error.assert_called_once()


def test_config_loads_filter_radar_and_dedup_sections(tmp_path: Path) -> None:
    path = tmp_path / "channels.yaml"
    path.write_text(
        "iran_filter: {enabled: false}\n"
        "radar_monitor: {enabled: true, location: DE, alert_cooldown_hours: 4}\n"
        "deduplication: {enabled: false, similarity_threshold: 0.7, ttl_days: 9}\n"
    )
    _, _, iran_filter, radar, deduplication, _ = _load_sources_yaml(path)
    assert iran_filter.enabled is False
    assert iran_filter.keywords
    assert (radar.enabled, radar.location, radar.alert_cooldown_hours) == (True, "DE", 4)
    assert radar.interval_minutes == 60
    assert deduplication == DeduplicationConfig(
        enabled=False, similarity_threshold=0.7, keyword_similarity_threshold=0.3, ttl_days=9
    )
