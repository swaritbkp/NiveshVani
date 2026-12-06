"""Structured JSON-array output for Gemini text calls (highlights)."""

from __future__ import annotations

from google.genai import types

from backend.text_json import THINKING_LEVEL, json_array_config, parse_json_array


def test_parse_json_array_shapes() -> None:
    assert parse_json_array('["a", "b"]') == ["a", "b"]
    assert parse_json_array('```json\n["a", "b"]\n```') == ["a", "b"]
    assert parse_json_array('Here is the JSON requested:\n["a"]') == ["a"]
    assert parse_json_array('["a", "", 3, null, {"x": 1}]') == ["a", "3"]


def test_parse_json_array_rejects_without_raising() -> None:
    assert parse_json_array(None) is None
    assert parse_json_array("") is None
    assert parse_json_array("Here is the JSON requested:\n") is None  # observed MAX_TOKENS output
    assert parse_json_array('{"a": 1}') is None
    assert parse_json_array('["unterminated') is None


def test_json_array_config_caps_thinking() -> None:
    cfg = json_array_config(types)
    assert cfg.response_mime_type == "application/json"
    assert cfg.max_output_tokens == 1024
    assert cfg.thinking_config is not None
    assert str(cfg.thinking_config.thinking_level).endswith(THINKING_LEVEL)
