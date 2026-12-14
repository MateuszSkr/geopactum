"""HTTP REST routes for game session checks, map metadata, and match history."""

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Request
from pydantic import BaseModel, Field, field_validator

from app.core.dependencies import get_session_service
from app.core.security import is_valid_identifier
from app.services.game.session_service import GameSessionService, SessionAccessError

router = APIRouter(tags=["game"])


def _validate_identifier(value: str, label: str) -> str:
    if not is_valid_identifier(value):
        raise HTTPException(status_code=400, detail=f"Invalid {label} format")
    return value


class CheckSessionRequest(BaseModel):
    """Payload for verifying a player's active session."""

    room_id: str = Field(..., min_length=1, max_length=64)
    player_id: str = Field(..., min_length=1, max_length=64)
    token: str | None = None

    @field_validator("room_id", "player_id")
    @classmethod
    def _validate_ids(cls, value: str) -> str:
        if not is_valid_identifier(value):
            raise ValueError("Identifier contains invalid characters")
        return value


def _extract_bearer_token(
    authorization: str | None,
    x_session_token: str | None,
    fallback_token: str | None = None,
    allow_query_fallback: bool = True,
) -> str | None:
    if isinstance(authorization, str) and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    if isinstance(x_session_token, str) and x_session_token.strip():
        return x_session_token.strip()
    if allow_query_fallback and isinstance(fallback_token, str) and fallback_token.strip():
        return fallback_token.strip()
    return None


def _allow_query_tokens(request: Request | None) -> bool:
    if request is None:
        return True
    app = getattr(request, "app", None)
    state = getattr(app, "state", None)
    cfg = getattr(state, "settings", None)
    return not (cfg is not None and getattr(cfg, "environment", "development") == "production")


@router.post("/game/check-session")
async def check_game_session(
    data: CheckSessionRequest,
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None),
    session_service: GameSessionService = Depends(get_session_service),
):
    """Verify whether the game exists and whether the player belongs to it."""
    token = _extract_bearer_token(authorization, x_session_token, data.token, allow_query_fallback=True)
    return await session_service.check_session(data.room_id, data.player_id, token=token)


@router.get("/game/{room_id}/history")
async def get_game_history(
    room_id: str,
    request: Request = None,
    token: str | None = None,
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None),
    session_service: GameSessionService = Depends(get_session_service),
):
    """Retrieve full history of all rounds for a completed game."""
    _validate_identifier(room_id, "room_id")
    resolved_token = _extract_bearer_token(
        authorization,
        x_session_token,
        token,
        allow_query_fallback=_allow_query_tokens(request),
    )
    if not session_service.verify_room_token(resolved_token, room_id):
        raise HTTPException(status_code=401, detail="Valid room session token required")
    try:
        return await session_service.get_game_history(room_id)
    except SessionAccessError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/game/{room_id}/history/{round_num}")
async def get_game_round_history(
    room_id: str,
    round_num: int = Path(..., ge=1, le=1000),
    request: Request = None,
    token: str | None = None,
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None),
    session_service: GameSessionService = Depends(get_session_service),
):
    """Retrieve snapshot of a specific round for a completed game."""
    _validate_identifier(room_id, "room_id")
    resolved_token = _extract_bearer_token(
        authorization,
        x_session_token,
        token,
        allow_query_fallback=_allow_query_tokens(request),
    )
    if not session_service.verify_room_token(resolved_token, room_id):
        raise HTTPException(status_code=401, detail="Valid room session token required")
    try:
        return await session_service.get_round_history(room_id, round_num)
    except SessionAccessError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
