"""Centralized application configuration validated via Pydantic."""
import logging
import os
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

load_dotenv()

logger = logging.getLogger(__name__)

_DEFAULT_INSECURE_SECRET = "dev-insecure-change-me-in-production"


class Settings(BaseModel):
    """Validated runtime settings loaded from environment variables."""

    environment: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"

    # MongoDB
    mongodb_url: str = Field(default="mongodb://localhost:27017", min_length=1)
    mongodb_db: str = Field(default="strategy_game", min_length=1)
    mongodb_server_selection_timeout_ms: int = Field(default=5000, ge=500)
    mongodb_connect_timeout_ms: int = Field(default=5000, ge=500)
    mongodb_socket_timeout_ms: int = Field(default=10000, ge=1000)
    mongodb_max_pool_size: int = Field(default=50, ge=5)
    mongodb_min_pool_size: int = Field(default=5, ge=0)

    # Redis
    redis_url: str = Field(default="redis://localhost:6379", min_length=1)
    redis_socket_timeout_seconds: float = Field(default=5.0, gt=0)
    redis_socket_connect_timeout_seconds: float = Field(default=5.0, gt=0)
    redis_health_check_interval_seconds: int = Field(default=30, ge=0)

    # CORS & Networking
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    allowed_hosts: list[str] = Field(default_factory=lambda: ["*"])
    trusted_proxy_cidrs: list[str] = Field(
        default_factory=lambda: ["127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
    )

    # Session Security & Limits
    session_secret_key: str = Field(default=_DEFAULT_INSECURE_SECRET, min_length=8)
    session_token_ttl_seconds: int = Field(default=86400, ge=60)
    require_session_token: bool = False
    max_active_rooms: int = Field(default=100, ge=1)
    http_rate_limit_window_seconds: int = Field(default=60, ge=1)
    http_rate_limit_max_requests: int = Field(default=120, ge=1)
    lobby_rate_limit_window_seconds: int = Field(default=60, ge=1)
    lobby_rate_limit_max_connections: int = Field(default=30, ge=1)
    game_rate_limit_window_seconds: int = Field(default=60, ge=1)
    game_rate_limit_max_connections: int = Field(default=60, ge=1)
    ws_max_message_bytes: int = Field(default=65536, ge=1024)
    ws_max_messages_per_second: int = Field(default=20, ge=1)

    # Game & Background Tasks
    game_total_rounds: int = Field(default=90, ge=1)
    game_round_duration_seconds: int = Field(default=20, ge=1)
    game_end_round_grace_seconds: float = Field(default=2.5, ge=0.5)
    game_region_selection_seconds: int = Field(default=20, ge=1)
    game_redis_ttl_seconds: int = Field(default=3600, ge=60)
    room_cleanup_interval_seconds: int = Field(default=120, ge=10)
    round_history_ttl_days: int = Field(default=1, ge=1)
    pubsub_retry_base_delay_seconds: float = Field(default=0.25, gt=0)
    pubsub_retry_max_delay_seconds: float = Field(default=5.0, gt=0)

    # Observability
    enable_metrics: bool = True
    metrics_token: str = ""

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        valid = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if normalized not in valid:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(valid)}, got '{value}'")
        return normalized

    @field_validator("cors_origins", "allowed_hosts", "trusted_proxy_cidrs", mode="before")
    @classmethod
    def _parse_comma_list(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("allowed_hosts")
    @classmethod
    def _validate_allowed_hosts(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("ALLOWED_HOSTS cannot be empty")
        return value

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def _validate_trusted_proxy_cidrs(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("TRUSTED_PROXY_CIDRS cannot be empty")
        return value

    @field_validator("mongodb_url")
    @classmethod
    def _validate_mongo_url(cls, value: str) -> str:
        if not value.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("MONGODB_URL must start with 'mongodb://' or 'mongodb+srv://'")
        return value

    @field_validator("redis_url")
    @classmethod
    def _validate_redis_url(cls, value: str) -> str:
        if not value.startswith(("redis://", "rediss://", "unix://")):
            raise ValueError("REDIS_URL must start with 'redis://', 'rediss://', or 'unix://'")
        return value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build and cache validated application settings from environment variables."""
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    settings = Settings(
        environment=env,
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        mongodb_url=os.getenv("MONGODB_URL", "mongodb://localhost:27017"),
        mongodb_db=os.getenv("MONGODB_DB", "strategy_game"),
        mongodb_server_selection_timeout_ms=int(os.getenv("MONGODB_SERVER_SELECTION_TIMEOUT_MS", "5000")),
        mongodb_connect_timeout_ms=int(os.getenv("MONGODB_CONNECT_TIMEOUT_MS", "5000")),
        mongodb_socket_timeout_ms=int(os.getenv("MONGODB_SOCKET_TIMEOUT_MS", "10000")),
        mongodb_max_pool_size=int(os.getenv("MONGODB_MAX_POOL_SIZE", "50")),
        mongodb_min_pool_size=int(os.getenv("MONGODB_MIN_POOL_SIZE", "5")),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379"),
        redis_socket_timeout_seconds=float(os.getenv("REDIS_SOCKET_TIMEOUT_SECONDS", "5.0")),
        redis_socket_connect_timeout_seconds=float(os.getenv("REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS", "5.0")),
        redis_health_check_interval_seconds=int(os.getenv("REDIS_HEALTH_CHECK_INTERVAL_SECONDS", "30")),
        cors_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000"),
        allowed_hosts=os.getenv("ALLOWED_HOSTS", "*"),
        trusted_proxy_cidrs=os.getenv(
            "TRUSTED_PROXY_CIDRS",
            "127.0.0.1/32,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16",
        ),
        session_secret_key=os.getenv("SESSION_SECRET_KEY", _DEFAULT_INSECURE_SECRET),
        session_token_ttl_seconds=int(os.getenv("SESSION_TOKEN_TTL_SECONDS", "86400")),
        require_session_token=_env_bool("REQUIRE_SESSION_TOKEN", env == "production"),
        max_active_rooms=int(os.getenv("MAX_ACTIVE_ROOMS", "100")),
        http_rate_limit_window_seconds=int(os.getenv("HTTP_RATE_LIMIT_WINDOW_SECONDS", "60")),
        http_rate_limit_max_requests=int(os.getenv("HTTP_RATE_LIMIT_MAX_REQUESTS", "120")),
        lobby_rate_limit_window_seconds=int(os.getenv("LOBBY_RATE_LIMIT_WINDOW_SECONDS", "60")),
        lobby_rate_limit_max_connections=int(os.getenv("LOBBY_RATE_LIMIT_MAX_CONNECTIONS", "30")),
        game_rate_limit_window_seconds=int(os.getenv("GAME_RATE_LIMIT_WINDOW_SECONDS", "60")),
        game_rate_limit_max_connections=int(os.getenv("GAME_RATE_LIMIT_MAX_CONNECTIONS", "60")),
        ws_max_message_bytes=int(os.getenv("WS_MAX_MESSAGE_BYTES", "65536")),
        ws_max_messages_per_second=int(os.getenv("WS_MAX_MESSAGES_PER_SECOND", "20")),
        game_total_rounds=int(os.getenv("GAME_TOTAL_ROUNDS", "90")),
        game_round_duration_seconds=int(os.getenv("GAME_ROUND_DURATION_SECONDS", "20")),
        game_end_round_grace_seconds=float(os.getenv("GAME_END_ROUND_GRACE_SECONDS", "2.5")),
        game_region_selection_seconds=int(os.getenv("GAME_REGION_SELECTION_SECONDS", "20")),
        game_redis_ttl_seconds=int(os.getenv("GAME_REDIS_TTL_SECONDS", "3600")),
        room_cleanup_interval_seconds=int(os.getenv("ROOM_CLEANUP_INTERVAL_SECONDS", "120")),
        round_history_ttl_days=int(os.getenv("ROUND_HISTORY_TTL_DAYS", "1")),
        pubsub_retry_base_delay_seconds=float(os.getenv("PUBSUB_RETRY_BASE_DELAY_SECONDS", "0.25")),
        pubsub_retry_max_delay_seconds=float(os.getenv("PUBSUB_RETRY_MAX_DELAY_SECONDS", "5.0")),
        enable_metrics=_env_bool("ENABLE_METRICS", True),
        metrics_token=os.getenv("METRICS_TOKEN", "").strip(),
    )

    if settings.session_secret_key == _DEFAULT_INSECURE_SECRET:
        if settings.environment == "production":
            raise ValueError("SESSION_SECRET_KEY must be set to a strong secret in production")
        logger.warning("Using default development SESSION_SECRET_KEY; set SESSION_SECRET_KEY in production.")
    elif settings.environment == "production" and len(settings.session_secret_key) < 32:
        raise ValueError("SESSION_SECRET_KEY must be at least 32 characters in production")

    if settings.environment == "production" and (not settings.cors_origins or "*" in settings.cors_origins):
        raise ValueError("CORS_ORIGINS cannot be empty or contain '*' in production; restrict origins explicitly.")

    if settings.environment == "production":
        if "*" in settings.allowed_hosts:
            logger.warning("ALLOWED_HOSTS contains '*' in production; restrict host headers explicitly.")
        if settings.enable_metrics and not settings.metrics_token:
            logger.warning("METRICS_TOKEN is empty in production; /metrics endpoint has no bearer token.")

    return settings

