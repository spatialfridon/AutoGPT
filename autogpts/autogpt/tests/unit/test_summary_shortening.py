"""QA tests for AGPT-7: shorten displayed agent summaries (one per criterion)."""
import copy
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from autogpt.app.main import print_assistant_thoughts
from autogpt.config import Config, ConfigBuilder
from autogpt.logs.utils import shorten_text

TEMPLATE = Path(__file__).parents[2] / ".env.template"


# AC1: default maximum length is 500
def test_ac1_default_max_length_is_500(monkeypatch, tmp_path):
    monkeypatch.delenv("SUMMARY_MAX_LENGTH", raising=False)
    assert Config().summary_max_length == 500
    assert ConfigBuilder.build_config_from_env(tmp_path).summary_max_length == 500


# AC2: setting read from the environment and documented in .env.template
def test_ac2_setting_read_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("SUMMARY_MAX_LENGTH", "120")
    assert ConfigBuilder.build_config_from_env(tmp_path).summary_max_length == 120


def test_ac2_setting_documented_in_env_template():
    assert "SUMMARY_MAX_LENGTH" in TEMPLATE.read_text()


def test_ac2_displayed_summary_uses_configured_limit():
    config = Config(summary_max_length=20, speak_mode=False)
    reply = {"thoughts": {"speak": "word " * 50}}
    with patch("autogpt.app.main.print_attribute") as pa:
        print_assistant_thoughts("ai", reply, config)
    speak_calls = [c for c in pa.call_args_list if c.args[0] == "SPEAK"]
    assert len(speak_calls) == 1
    assert len(speak_calls[0].args[1]) <= 20


# AC3: cut on a word boundary
@pytest.mark.parametrize("limit", range(10, 40))
def test_ac3_cut_on_word_boundary(limit):
    text = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"
    result = shorten_text(text, limit)
    assert result.endswith("...")
    kept = result[:-3]
    words = text.split()
    assert kept.split() == words[: len(kept.split())]
    assert kept == kept.rstrip()


# AC4: ends with "...", counted inside the limit
@pytest.mark.parametrize("limit", [3, 4, 10, 25, 50])
def test_ac4_ellipsis_inside_limit(limit):
    result = shorten_text("lorem ipsum dolor sit amet " * 20, limit)
    assert result.endswith("...")
    assert len(result) <= limit


def test_ac4_uses_full_budget_when_possible():
    assert shorten_text("aaaa bbbb cccc", 12) == "aaaa bbbb..."


# AC5: at or under limit unchanged
def test_ac5_under_and_at_limit_unchanged():
    assert shorten_text("short text", 500) == "short text"
    assert shorten_text("x" * 50, 50) == "x" * 50
    assert shorten_text("two words", 9) == "two words"


def test_ac5_one_over_limit_is_cut():
    assert len(shorten_text("x " * 25 + "x", 50)) <= 50
    assert shorten_text("x" * 51, 50).endswith("...")


# AC6: single word longer than limit is cut at the limit, ending with "..."
def test_ac6_long_single_word_cut_at_limit():
    result = shorten_text("a" * 100, 10)
    assert result == "a" * 7 + "..."
    assert len(result) == 10


def test_ac6_long_first_word_followed_by_text():
    result = shorten_text("a" * 100 + " tail", 10)
    assert result == "a" * 7 + "..."


# AC7: empty -> empty; None -> TypeError with message
def test_ac7_empty_returns_empty():
    assert shorten_text("", 500) == ""


def test_ac7_none_raises_type_error_with_message():
    with pytest.raises(TypeError, match=r".+"):
        shorten_text(None, 500)  # type: ignore[arg-type]


def test_ac7_wrong_type_raises_type_error():
    with pytest.raises(TypeError, match=r".+"):
        shorten_text(123, 500)  # type: ignore[arg-type]


# Edge cases
def test_edge_max_length_too_small_raises():
    with pytest.raises(ValueError):
        shorten_text("hello world", 2)


def test_edge_config_rejects_too_small_value():
    with pytest.raises(Exception):
        Config(summary_max_length=2)


def test_edge_whitespace_only_long_text_does_not_crash():
    result = shorten_text(" " * 100, 10)
    assert len(result) <= 10


def test_edge_newline_boundary():
    result = shorten_text("first line\nsecond line is long", 20)
    assert len(result) <= 20 and result.endswith("...")


# AC8: only the display is shortened; stored data unchanged
def test_ac8_reply_dict_unchanged_and_display_shortened():
    long_speak = "summary word " * 100
    reply = {"thoughts": {"speak": long_speak, "text": "t"}}
    original = copy.deepcopy(reply)
    config = Config(summary_max_length=100, speak_mode=False)
    with patch("autogpt.app.main.print_attribute") as pa:
        print_assistant_thoughts("ai", reply, config)
    assert reply == original
    assert reply["thoughts"]["speak"] == long_speak
    shown = [c.args[1] for c in pa.call_args_list if c.args[0] == "SPEAK"]
    assert len(shown) == 1 and len(shown[0]) <= 100 and shown[0] != long_speak


def test_ac8_logged_output_is_shortened(caplog):
    config = Config(summary_max_length=50, speak_mode=False)
    reply = {"thoughts": {"speak": "word " * 100}}
    with caplog.at_level(logging.INFO):
        print_assistant_thoughts("ai", reply, config)
    speak_records = [r for r in caplog.records if getattr(r, "title", "") == "SPEAK:"]
    assert speak_records
    assert all(len(r.getMessage()) <= 50 for r in speak_records)
