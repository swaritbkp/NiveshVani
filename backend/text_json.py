"""Structured JSON-array output for Gemini text calls: a thinking-safe config and a tolerant parser.

`gemini-3.8-flash` thinks by default and its thought tokens count against `max_output_tokens`,
so a small budget ends with `MAX_TOKENS` and a truncated, non-JSON preamble. The config caps
thinking at LOW (when the SDK has the field) and leaves room for the answer; the parser accepts
fenced or prefixed arrays and returns `None` instead of raising on anything else.
"""

from __future__ import annotations

import json
import re
from typing import Any

THINKING_LEVEL = "LOW"  # MINIMAL is rejected by gemini-3.8-flash (400 INVALID_ARGUMENT)
_ARRAY = re.compile(r"\[.*\]", re.DOTALL)


def json_array_config(types: Any, max_output_tokens: int = 1024, temperature: float = 0.2) -> Any:
    """GenerateContentConfig for a JSON array of strings, with thinking capped when supported."""
    extra: dict[str, Any] = {}
    fields = getattr(types.ThinkingConfig, "model_fields", {})
    if "thinking_level" in fields:
        extra["thinking_config"] = types.ThinkingConfig(thinking_level=THINKING_LEVEL)
    return types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema={"type": "ARRAY", "items": {"type": "STRING"}},
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        **extra,
    )


def parse_json_array(text: str | None) -> list[str] | None:
    """Strings from a JSON array (bare, fenced or prefixed), or None when there is none."""
    if not text:
        return None
    for candidate in (text.strip(), *(m.group(0) for m in [_ARRAY.search(text)] if m)):
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(data, list):
            return [str(x) for x in data if isinstance(x, str | int | float) and str(x).strip()]
    return None
