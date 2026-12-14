"""Structured logging configuration with request_id context propagation."""
import json
import logging
import sys
from contextvars import ContextVar, Token
from datetime import UTC, datetime

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)


def set_request_id(request_id: str | None) -> Token[str | None]:
    """Bind the current request_id to the active asyncio context."""
    return _request_id_ctx.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the previous request_id context value."""
    _request_id_ctx.reset(token)


def get_request_id() -> str | None:
    """Return the active request_id if set."""
    return _request_id_ctx.get()


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON for container log collectors."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        req_id = getattr(record, "request_id", None) or get_request_id()
        if req_id is not None:
            payload["request_id"] = req_id
        for attr in ("room_id", "player_id", "event_id"):
            val = getattr(record, attr, None)
            if val is not None:
                payload[attr] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO", json_format: bool = False) -> None:
    """Configure root and Uvicorn loggers with optional JSON formatting."""
    resolved_level = getattr(logging, level.upper(), logging.INFO)
    formatter: logging.Formatter = (
        JsonLogFormatter()
        if json_format
        else logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(resolved_level)
    root.handlers.clear()
    root.addHandler(handler)

    for uv_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(uv_logger_name)
        uv_logger.handlers.clear()
        uv_logger.addHandler(handler)
        uv_logger.setLevel(resolved_level)
        uv_logger.propagate = False

