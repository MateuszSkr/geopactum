"""Signed session token management for lobby/game authentication using stdlib HS256 JWT."""
import base64
import hashlib
import hmac
import json
import logging
import re
from datetime import UTC, datetime, timedelta

logger = logging.getLogger(__name__)

_ALGORITHM = "HS256"
_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def is_valid_identifier(value: str | None) -> bool:
    """Return True if value is a non-empty safe identifier (1..64 alnum/underscore/hyphen chars)."""
    return bool(value and _ID_RE.match(value))


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment.encode("ascii") + padding.encode("ascii"))


class SessionTokenManager:
    """Issues and verifies HS256 JWT session tokens bound to a room_id and player_id."""

    def __init__(self, secret_key: str, ttl_seconds: int = 86400, require_token: bool = False):
        self.secret_key = secret_key
        self._secret_bytes = secret_key.encode("utf-8")
        self.ttl_seconds = ttl_seconds
        self.require_token = require_token

    def issue_token(self, room_id: str, player_id: str) -> str:
        """Create a signed HS256 JWT bound to the player and room."""
        now = datetime.now(UTC)
        header = {"alg": _ALGORITHM, "typ": "JWT"}
        payload = {
            "sub": player_id,
            "room_id": room_id,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=self.ttl_seconds)).timestamp()),
        }
        header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        signature = hmac.new(self._secret_bytes, signing_input, hashlib.sha256).digest()
        return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"

    def _decode_and_verify(self, token: str) -> dict | None:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed JWT structure")
        header_b64, payload_b64, sig_b64 = parts

        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        if not isinstance(header, dict) or header.get("alg") != _ALGORITHM:
            raise ValueError("Unsupported JWT algorithm")

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(self._secret_bytes, signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid JWT signature")

        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Invalid JWT payload")

        exp = payload.get("exp")
        if not isinstance(exp, (int, float)) or isinstance(exp, bool):
            raise ValueError("Missing or invalid exp claim")
        if datetime.now(UTC).timestamp() >= float(exp):
            raise ValueError("JWT expired")

        return payload

    def verify_token(self, token: str | None, room_id: str, player_id: str) -> bool:
        """Verify token signature, expiration, and room/player binding."""
        if not token:
            return not self.require_token

        try:
            payload = self._decode_and_verify(token)
        except Exception as exc:
            logger.warning("Invalid session token for room %s player %s: %s", room_id, player_id, exc)
            return False

        return payload.get("sub") == player_id and payload.get("room_id") == room_id

    def verify_room_token(self, token: str | None, room_id: str) -> bool:
        """Verify token signature, expiration, and room_id binding (for room-level history)."""
        if not token:
            return not self.require_token

        try:
            payload = self._decode_and_verify(token)
        except Exception as exc:
            logger.warning("Invalid room token for room %s: %s", room_id, exc)
            return False

        return payload.get("room_id") == room_id and bool(payload.get("sub"))
