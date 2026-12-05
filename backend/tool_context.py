"""Shared tool context: the session state every tool may touch, plus small helpers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from backend.canvas_session import CanvasState
from backend.config import Settings
from backend.crm_store import CrmStore
from backend.knowledge import KnowledgeService
from backend.pii_vault import SessionVault
from backend.wealth_math import fmt_inr

__all__ = ["PII_FIELDS", "Emit", "SessionContext", "ToolError", "ToolResult", "fmt_inr"]

Emit = Callable[[dict[str, Any]], Awaitable[None]]
ToolResult = tuple[dict[str, Any], str, str]

PII_FIELDS = ("phone_masked", "kyc_status")


async def _noop_emit(_: dict[str, Any]) -> None:
    return None


@dataclass
class SessionContext:
    """Everything a tool may touch during one coached meeting."""

    session_id: str
    client_id: str
    language: str
    store: CrmStore
    knowledge: KnowledgeService
    settings: Settings
    emit: Emit = _noop_emit
    ui_state: dict[str, Any] = field(default_factory=lambda: {"spin_stage": "S"})
    transcript: list[dict[str, str]] = field(default_factory=list)
    escalations: list[dict[str, Any]] = field(default_factory=list)
    action_log: list[dict[str, Any]] = field(default_factory=list)
    last_sip: dict[str, Any] | None = None
    vault: SessionVault = field(default_factory=SessionVault)
    canvas: CanvasState = field(default_factory=CanvasState)


class ToolError(ValueError):
    """Raised for invalid or disallowed tool calls."""
