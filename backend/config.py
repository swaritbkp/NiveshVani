"""Runtime configuration, read once from environment variables.

Every model name, price and limit is env-configurable so the service can be
re-pointed at new Gemini releases without a code change.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
FRONTEND_DIR = ROOT_DIR / "frontend"


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


def _optional(name: str, default: str, alias: str = "") -> str:
    """Env string where an empty value (or "off"/"none") means "omit this field"."""
    raw = os.getenv(name)
    if raw is None and alias:
        raw = os.getenv(alias)
    raw = default if raw is None else raw.strip()
    return "" if raw.lower() in {"", "off", "none"} else raw


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _csv(name: str, default: str = "") -> tuple[str, ...]:
    return tuple(p.strip() for p in os.getenv(name, default).split(",") if p.strip())


@dataclass(frozen=True)
class Settings:
    """Immutable service settings."""

    mock_live: bool = True
    use_local_store: bool = True
    gcp_project: str = ""
    gcp_location: str = "us-central1"
    live_model: str = "gemini-3.8-live"
    live_voice: str = "Despina"
    live_custom_vocabulary: bool = True
    use_vertexai: bool = True
    gemini_api_key: str = field(default="", repr=False)
    thinking_level: str = ""
    live_language: str = ""  # native-audio Live models reject speech_config.language_code
    live_enable_vad_tuning: bool = True
    vad_start_sensitivity: str = "LOW"
    vad_end_sensitivity: str = "LOW"
    vad_prefix_padding_ms: int = 200
    vad_silence_duration_ms: int = 800
    live_enable_context_updates: bool = True
    live_enable_non_blocking_tools: bool = True
    text_model: str = "gemini-3.8-flash"
    adk_model: str = "gemini-3.8-flash"
    text_location: str = "global"
    vertex_search_serving_config: str = ""
    search_sla_s: float = 1.5
    search_fallback_reserve_s: float = 0.25
    max_session_seconds: int = 720
    max_session_cost_inr: float = 60.0
    max_global_cost_inr: float = 4000.0
    max_daily_cost_inr: float = 1500.0
    tool_timeout_s: float = 2.5
    audio_in_queue_max: int = 64
    audio_out_queue_max: int = 256
    resume_ttl_s: int = 7200
    idempotency_ttl_s: int = 86400
    distributor_arn: str = "ARN-000000 (synthetic demo)"
    distributor_euin: str = "E000000 (synthetic demo)"
    price_in_per_mtok_inr: float = 255.0
    price_out_per_mtok_inr: float = 1020.0
    allowed_origins: tuple[str, ...] = field(default_factory=tuple)
    self_base_url: str = "http://127.0.0.1:8080"
    webhook_allowed_hosts: tuple[str, ...] = field(default_factory=tuple)
    webhook_secret: str = ""
    webhook_timeout_s: float = 3.0
    rate_limit_per_min: int = 120
    rate_limit_burst: int = 40
    ws_max_frame_bytes: int = 65536
    demo_reset_token: str = ""
    metrics_token: str = ""
    enable_eval_hooks: bool = False
    mock_speed: float = 1.0
    log_level: str = "INFO"

    @property
    def live_endpoint(self) -> str:
        return "vertexai" if self.use_vertexai else "gemini-api"

    @property
    def search_remote_timeout_s(self) -> float:
        """Time budget for Vertex AI Search, leaving room for the local fallback."""
        return max(0.1, self.search_sla_s - self.search_fallback_reserve_s)

    @property
    def self_host(self) -> str:
        return urlparse(self.self_base_url).netloc

    def webhook_hosts(self) -> set[str]:
        """Hosts the CRM webhook may target (SSRF allowlist)."""
        hosts = {h.lower() for h in self.webhook_allowed_hosts}
        if self.self_host:
            hosts.add(self.self_host.lower())
        return hosts

    def validate(self) -> list[str]:
        """Return a list of configuration problems (empty when ready)."""
        problems: list[str] = []
        if not self.mock_live and self.use_vertexai and not self.gcp_project:
            problems.append("GOOGLE_CLOUD_PROJECT is required when MOCK_LIVE=0")
        if not self.mock_live and not self.use_vertexai and not self.gemini_api_key:
            problems.append("GEMINI_API_KEY is required when USE_VERTEXAI=false")
        if not self.mock_live and len(self.webhook_secret) < 16:
            problems.append("WEBHOOK_SECRET must be at least 16 characters when MOCK_LIVE=0")
        if min(self.max_session_seconds, self.max_session_cost_inr, self.max_daily_cost_inr) <= 0:
            problems.append("session budget limits must be positive")
        if urlparse(self.self_base_url).scheme not in {"http", "https"}:
            problems.append("SELF_BASE_URL must be an http(s) URL")
        return problems


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build settings from the environment (cached; call cache_clear() in tests)."""
    mock = _bool("MOCK_LIVE", True)
    secret = os.getenv("WEBHOOK_SECRET", "")
    if not secret and mock:
        secret = "offline-demo-secret-not-for-prod"  # noqa: S105 - mock mode only
    return Settings(
        mock_live=mock,
        use_local_store=_bool("USE_LOCAL_STORE", mock),
        gcp_project=os.getenv("GOOGLE_CLOUD_PROJECT", ""),
        gcp_location=os.getenv("GOOGLE_CLOUD_LOCATION") or os.getenv("GCP_LOCATION", "us-central1"),
        live_model=os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live"),
        live_voice=os.getenv("GEMINI_LIVE_VOICE", "Despina"),
        live_custom_vocabulary=_bool("LIVE_CUSTOM_VOCABULARY", True),
        use_vertexai=_bool("USE_VERTEXAI", True),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        thinking_level=_optional("GEMINI_THINKING_LEVEL", "").upper(),
        live_language=_optional("GEMINI_LIVE_LANGUAGE", "", alias="LIVE_LANGUAGE_CODE"),
        live_enable_vad_tuning=_bool("LIVE_ENABLE_VAD_TUNING", True),
        vad_start_sensitivity=os.getenv("VAD_START_SENSITIVITY", "LOW").strip().upper(),
        vad_end_sensitivity=os.getenv("VAD_END_SENSITIVITY", "LOW").strip().upper(),
        vad_prefix_padding_ms=_int("VAD_PREFIX_PADDING_MS", 200),
        vad_silence_duration_ms=_int("VAD_SILENCE_DURATION_MS", 800),
        live_enable_context_updates=_bool("LIVE_ENABLE_CONTEXT_UPDATES", True),
        live_enable_non_blocking_tools=_bool("LIVE_ENABLE_NON_BLOCKING_TOOLS", True),
        text_model=os.getenv("GEMINI_TEXT_MODEL", "gemini-3.8-flash"),
        adk_model=os.getenv("ADK_MODEL", os.getenv("GEMINI_TEXT_MODEL", "gemini-3.8-flash")),
        text_location=os.getenv("VERTEX_TEXT_LOCATION", "global").strip() or "global",
        vertex_search_serving_config=os.getenv("VERTEX_SEARCH_SERVING_CONFIG", ""),
        search_sla_s=_float("SEARCH_SLA_S", 1.5),
        max_session_seconds=_int("MAX_SESSION_SECONDS", 720),
        max_session_cost_inr=_float("MAX_SESSION_COST_INR", 60.0),
        max_global_cost_inr=_float("MAX_GLOBAL_COST_INR", 4000.0),
        max_daily_cost_inr=_float("MAX_DAILY_COST_INR", 1500.0),
        tool_timeout_s=_float("TOOL_TIMEOUT_S", 2.5),
        audio_in_queue_max=_int("AUDIO_IN_QUEUE_MAX", 64),
        audio_out_queue_max=_int("AUDIO_OUT_QUEUE_MAX", 256),
        resume_ttl_s=_int("RESUME_TTL_S", 7200),
        idempotency_ttl_s=_int("IDEMPOTENCY_TTL_S", 86400),
        distributor_arn=os.getenv("DISTRIBUTOR_ARN", "ARN-000000 (synthetic demo)"),
        distributor_euin=os.getenv("DISTRIBUTOR_EUIN", "E000000 (synthetic demo)"),
        price_in_per_mtok_inr=_float("PRICE_IN_PER_MTOK_INR", 255.0),
        price_out_per_mtok_inr=_float("PRICE_OUT_PER_MTOK_INR", 1020.0),
        allowed_origins=_csv("ALLOWED_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080"),
        self_base_url=os.getenv("SELF_BASE_URL", "http://127.0.0.1:8080").rstrip("/"),
        webhook_allowed_hosts=_csv("WEBHOOK_ALLOWED_HOSTS"),
        webhook_secret=secret,
        webhook_timeout_s=_float("WEBHOOK_TIMEOUT_S", 3.0),
        rate_limit_per_min=_int("RATE_LIMIT_PER_MIN", 120),
        rate_limit_burst=_int("RATE_LIMIT_BURST", 40),
        ws_max_frame_bytes=_int("WS_MAX_FRAME_BYTES", 65536),
        demo_reset_token=os.getenv("DEMO_RESET_TOKEN", ""),
        metrics_token=os.getenv("METRICS_TOKEN", ""),
        enable_eval_hooks=_bool("ENABLE_EVAL_HOOKS", False),
        mock_speed=_float("MOCK_SPEED", 1.0),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
