"""Offline tests for the operator scripts."""

import json
import runpy
import sys
from collections.abc import Coroutine
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts import generate_session
from scripts import test_deduplication as script
from src.config import Config, ConfigError, DeduplicationConfig
from src.database import ArticleFingerprint
from src.deduplicator import Deduplicator
from src.models import Message


def article(number: int, text: str = "Iran news") -> Message:
    return Message(
        id=number,
        channel_username="feed",
        channel_title="Feed",
        text=f"{text} {number}",
        timestamp=datetime(2024, 1, 1),
        url=f"https://example.com/{number}",
    )


def features(message: Message, entities: list[str], topic: str = "politics") -> ArticleFingerprint:
    return ArticleFingerprint(
        url=message.url,
        title=message.text,
        topic=topic,
        entities=entities,
        event_type="report",
        keywords=["vote"],
        source="Feed",
    )


# --- generate_session.py ---


@pytest.fixture
def session_client(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    app = SimpleNamespace(export_session_string=AsyncMock(return_value="SESSION-VALUE"))
    client = MagicMock()
    client.return_value.__aenter__ = AsyncMock(return_value=app)
    client.return_value.__aexit__ = AsyncMock(return_value=None)
    monkeypatch.setattr(generate_session, "Client", client)
    monkeypatch.setattr(generate_session, "load_dotenv", lambda: None)
    monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
    return client


async def test_session_uses_environment_credentials(
    session_client: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TELEGRAM_API_ID", "42")
    monkeypatch.setenv("TELEGRAM_API_HASH", "hash")
    with patch("builtins.input") as prompt:
        await generate_session.main()
    prompt.assert_not_called()
    session_client.assert_called_once_with(
        name="session_generator", api_id=42, api_hash="hash", in_memory=True
    )
    assert "SESSION-VALUE" in capsys.readouterr().out


async def test_session_prompts_for_missing_credentials(session_client: MagicMock) -> None:
    with patch("builtins.input", side_effect=[" 7 ", " typed "]):
        await generate_session.main()
    assert session_client.call_args.kwargs["api_id"] == 7
    assert session_client.call_args.kwargs["api_hash"] == "typed"


async def test_session_rejects_blank_credentials(session_client: MagicMock) -> None:
    with patch("builtins.input", return_value=" "), pytest.raises(SystemExit) as error:
        await generate_session.main()
    assert error.value.code == 1
    session_client.assert_not_called()


@pytest.mark.parametrize("name", ["generate_session", "test_deduplication"])
def test_scripts_run_main_when_executed(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[str] = []

    def fake_run(coroutine: Coroutine[object, object, None]) -> None:
        ran.append(coroutine.__qualname__)
        coroutine.close()

    monkeypatch.setattr("asyncio.run", fake_run)
    monkeypatch.setattr(sys, "path", list(sys.path))
    runpy.run_path(
        str(Path(generate_session.__file__).with_name(f"{name}.py")), run_name="__main__"
    )
    assert ran == ["main"]


# --- test_deduplication.py ---


@pytest.fixture
def config(sample_config: Config, tmp_path: Path) -> Config:
    return replace(
        sample_config,
        deduplication=DeduplicationConfig(enabled=True, similarity_threshold=0.5),
        dedup_db_path=str(tmp_path / "dedup.db"),
    )


@pytest.mark.parametrize("verbose", [False, True])
def test_verbose_deduplicator_records_each_comparison(
    config: Config, verbose: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second, third, empty = (article(n) for n in range(1, 5))
    dedup = script.VerboseDeduplicator(config, verbose=verbose)
    dedup.start()
    try:
        stored = features(first, ["Iran", "EU"])
        assert dedup.is_duplicate(stored) is False
        dedup.store(stored)
        assert dedup.is_duplicate(stored) is True  # same URL
        assert dedup.is_duplicate(features(second, ["Japan"])) is False
        assert dedup.is_duplicate(features(third, ["iran", "eu"])) is True
        dedup.store(features(empty, [], topic="weather"))
        assert dedup.is_duplicate(features(second, [], topic="weather")) is False
    finally:
        dedup.stop()
    assert [(c["similarity"], c["is_duplicate"]) for c in dedup.comparisons] == [
        (0.0, False),
        (1.0, True),
    ]
    output = capsys.readouterr().out
    assert ("URL already exists" in output) is verbose
    assert ("Result: DUPLICATE" in output) is verbose
    assert ("Result: UNIQUE" in output) is verbose


@pytest.mark.parametrize(("filtered", "expected"), [(True, [1]), (False, [1, 2])])
async def test_fetch_articles_filters_limits_and_stops_reader(
    config: Config, filtered: bool, expected: list[int]
) -> None:
    config.iran_filter.enabled = filtered
    reader = MagicMock(start=AsyncMock(), stop=AsyncMock())
    reader.get_all_feed_updates = AsyncMock(
        return_value=[article(1), article(2, "Local weather"), article(3, "Sports")]
    )
    with patch.object(script, "RSSReader", return_value=reader):
        messages = await script.fetch_articles(config, limit=2, hours_back=1)
    assert [m.id for m in messages] == expected
    reader.stop.assert_awaited_once()


@pytest.fixture
def run_script(config: Config, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    """Run the CLI with fixed articles and features instead of RSS and an LLM."""
    messages = [article(1), article(2), article(3)]
    known = {
        messages[0].url: features(messages[0], ["Iran"]),
        messages[1].url: features(messages[1], ["Iran"]),
        messages[2].url: None,
    }
    monkeypatch.setattr(script, "load_dotenv", lambda: None)
    monkeypatch.setattr(script.logging, "basicConfig", MagicMock())
    monkeypatch.setattr(Config, "from_env", lambda: config)
    monkeypatch.setattr(Deduplicator, "extract_features", lambda _self, m: known[m.url])
    fetch = AsyncMock(return_value=messages)
    monkeypatch.setattr(script, "fetch_articles", fetch)
    db = tmp_path / "script.db"

    async def run(*args: str) -> None:
        monkeypatch.setattr(sys, "argv", ["script", "--db", str(db), *args])
        await script.main()

    return SimpleNamespace(run=run, fetch=fetch, db=db)


async def test_cli_report_shows_features_and_duplicates(
    run_script: SimpleNamespace, config: Config, capsys: pytest.CaptureFixture[str]
) -> None:
    run_script.db.write_text("stale, not a database")
    await run_script.run("--clear", "--show-features", "--threshold", "0.9", "--limit", "5")
    output = capsys.readouterr().out
    assert "Cleared test database" in output
    assert "Topic: politics" in output
    assert "Feature extraction failed" in output
    assert "Total articles processed: 3" in output
    assert "Unique articles: 2" in output
    assert "Duplicates removed: 1" in output
    assert "Successful: 2" in output
    assert "politics: 2" in output
    assert "Duplicate Pairs Found" in output
    assert config.deduplication.similarity_threshold == 0.9
    assert config.dedup_db_path == str(run_script.db)
    run_script.fetch.assert_awaited_once_with(config, 5, 24)


async def test_cli_json_output_is_machine_readable(
    run_script: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    await run_script.run("--json", "--show-features")
    result = json.loads(capsys.readouterr().out)
    assert result["total_articles"] == 3
    assert result["duplicates_removed"] == 1
    assert [a["url"] for a in result["articles"]] == [
        "https://example.com/1",
        "https://example.com/3",
    ]
    assert result["duplicate_pairs"][0]["similarity"] == 1.0


@pytest.mark.parametrize("json_output", [False, True])
async def test_cli_without_articles(
    run_script: SimpleNamespace, json_output: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    run_script.fetch.return_value = []
    await run_script.run(*(["--json"] if json_output else []))
    output = capsys.readouterr().out
    assert (output == "") if json_output else ("No articles found" in output)
    assert not run_script.db.exists()


async def test_cli_exits_on_bad_configuration(
    run_script: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(Config, "from_env", MagicMock(side_effect=ConfigError("missing key")))
    with pytest.raises(SystemExit) as error:
        await run_script.run()
    assert error.value.code == 1
    assert "missing key" in capsys.readouterr().err
    run_script.fetch.assert_not_awaited()


def test_report_omits_empty_sections(config: Config, capsys: pytest.CaptureFixture[str]) -> None:
    script.generate_report(script.VerboseDeduplicator(config), [], [])
    output = capsys.readouterr().out
    assert "Total articles processed: 0" in output
    assert "Topic Distribution" not in output
    assert "Duplicate Pairs Found" not in output
