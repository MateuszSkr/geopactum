"""FastAPI application entrypoint, lifespan management, and health endpoints."""
import asyncio
import hmac
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.logging import configure_logging, reset_request_id, set_request_id
from app.core.metrics import metrics
from app.core.rate_limit import allow_rate_limited_request, resolve_client_ip
from app.core.security import SessionTokenManager
from app.db.mongodb import MongoDBClient, create_mongodb_client, init_default_data
from app.db.redis import close_redis_client, create_redis_client
from app.managers.lobby_manager import LobbyManager
from app.managers.websocket_manager import WebSocketManager
from app.routes.game import router as game_router
from app.routes.websocket import router as websocket_router
from app.services.game.session_service import GameSessionService
from app.services.lobby.lobby_service import LobbyService
from app.services.pubsub import PubSubBroker

settings = get_settings()
configure_logging(
    level=settings.log_level,
    json_format=(settings.environment == "production"),
)
logger = logging.getLogger(__name__)


async def cleanup_expired_games_loop(
    mongodb: MongoDBClient,
    g_loop_manager: Any,
    ws_manager: WebSocketManager,
    redis_client,
    interval_seconds: int = 900,
    lobby_manager: LobbyManager | None = None,
):
    """Periodically remove expired rooms from MongoDB, Redis, and in-memory loops."""
    logger.info("Background cleanup_expired_games_loop started (interval: %ss)", interval_seconds)
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            cleaned_rooms = await mongodb.cleanup_expired_rooms()
            for room_id in cleaned_rooms:
                logger.info("Room %s expired and was cleaned up.", room_id)
                if lobby_manager is not None:
                    await lobby_manager.cleanup_room(room_id)
                if g_loop_manager is not None:
                    await g_loop_manager.stop_game(room_id)
                await ws_manager.disconnect_room(room_id)
                await redis_client.delete(f"game:{room_id}")
        except asyncio.CancelledError:
            logger.info("Background cleanup_expired_games_loop cancelled.")
            break
        except Exception:
            logger.exception("Error in cleanup_expired_games_loop")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize external clients, services, and background tasks; shut down cleanly."""
    configure_logging(
        level=settings.log_level,
        json_format=(settings.environment == "production"),
    )
    logger.info("Starting Strategic Game Backend (env=%s)...", settings.environment)

    loop = asyncio.get_running_loop()

    def asyncio_exception_handler(_loop, context):
        exc = context.get("exception")
        if exc:
            logger.error("Unhandled asyncio exception: %s", exc, exc_info=exc)
        else:
            logger.error("ASYNCIO ERROR: %s", context.get("message"))

    loop.set_exception_handler(asyncio_exception_handler)

    redis_client = None
    mongo_motor_client = None
    cleanup_task = None
    lobby_manager = None
    game_loop_manager = None
    websocket_manager = None

    try:
        redis_client = await create_redis_client(settings)
        await redis_client.ping()
        logger.info("Connected to Redis")

        mongo_motor_client, mongodb_db = await create_mongodb_client(settings)
        await mongodb_db.command("ping")
        await init_default_data(mongodb_db)
        logger.info("Connected to MongoDB")

        mongodb_client = MongoDBClient(
            mongodb_db,
            round_history_ttl_days=settings.round_history_ttl_days,
        )
        pubsub_broker = PubSubBroker(
            redis_client,
            base_retry_delay=settings.pubsub_retry_base_delay_seconds,
            max_retry_delay=settings.pubsub_retry_max_delay_seconds,
        )
        token_manager = SessionTokenManager(
            secret_key=settings.session_secret_key,
            ttl_seconds=settings.session_token_ttl_seconds,
            require_token=settings.require_session_token,
        )

        # Core game loop & mechanics services are omitted in this public showcase.
        game_service = None
        lobby_service = LobbyService(
            redis_client,
            mongodb_client,
            max_active_rooms=settings.max_active_rooms,
        )
        websocket_manager = WebSocketManager()
        game_loop_manager = None
        lobby_manager = LobbyManager(
            redis_client,
            lobby_service,
            game_service,
            game_loop_manager,
            pubsub_broker=pubsub_broker,
            game_redis_ttl_seconds=settings.game_redis_ttl_seconds,
        )
        session_service = GameSessionService(
            mongodb_client=mongodb_client,
            redis_client=redis_client,
            game_loop_manager=game_loop_manager,
            token_manager=token_manager,
        )

        app.state.settings = settings
        app.state.redis_client = redis_client
        app.state.mongo_motor_client = mongo_motor_client
        app.state.mongodb_db = mongodb_db
        app.state.mongodb_client = mongodb_client
        app.state.pubsub_broker = pubsub_broker
        app.state.token_manager = token_manager
        app.state.game_service = game_service
        app.state.lobby_service = lobby_service
        app.state.websocket_manager = websocket_manager
        app.state.game_loop_manager = game_loop_manager
        app.state.lobby_manager = lobby_manager
        app.state.session_service = session_service

        cleanup_task = asyncio.create_task(
            cleanup_expired_games_loop(
                mongodb_client,
                game_loop_manager,
                websocket_manager,
                redis_client,
                interval_seconds=settings.room_cleanup_interval_seconds,
                lobby_manager=lobby_manager,
            )
        )
        logger.info("Services and background tasks initialized")
        yield
    except Exception:
        logger.exception("Error during startup")
        raise
    finally:
        logger.info("Shutting down...")
        if cleanup_task and not cleanup_task.done():
            cleanup_task.cancel()
            try:
                await cleanup_task
            except (asyncio.CancelledError, Exception):
                pass
        if lobby_manager:
            await lobby_manager.shutdown()
        if game_loop_manager:
            await game_loop_manager.shutdown()
        if websocket_manager:
            await websocket_manager.close_all()
        if redis_client:
            await close_redis_client(redis_client)
        if mongo_motor_client:
            mongo_motor_client.close()


app = FastAPI(
    title="Geopactum API",
    description="Real-time strategic multiplayer game backend",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if settings.environment == "production" else "/docs",
    redoc_url=None if settings.environment == "production" else "/redoc",
)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    req_token = set_request_id(request_id)
    t0 = time.monotonic()
    status_code = 500
    try:
        if request.url.path.startswith(("/game/", "/map/")):
            cfg = getattr(request.app.state, "settings", settings)
            redis_client = getattr(request.app.state, "redis_client", None)
            client_ip = resolve_client_ip(request, getattr(cfg, "trusted_proxy_cidrs", None))
            allowed = await allow_rate_limited_request(
                "http:api",
                client_ip,
                cfg.http_rate_limit_window_seconds,
                cfg.http_rate_limit_max_requests,
                redis_client=redis_client,
            )
            if not allowed:
                status_code = 429
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests"},
                    headers={"X-Request-ID": request_id, "Retry-After": str(cfg.http_rate_limit_window_seconds)},
                )

        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception:
        logger.exception(
            "Unhandled HTTP error on %s %s",
            request.method,
            request.url.path,
            extra={"request_id": request_id},
        )
        raise
    finally:
        elapsed = time.monotonic() - t0
        route = request.scope.get("route")
        route_path = getattr(route, "path", None) or "__unmatched__"
        if route_path != "/metrics":
            metrics.record_http_request(request.method, route_path, status_code, elapsed)
            if status_code >= 500 or elapsed > 1.0:
                logger.warning(
                    "HTTP %s %s -> %d (%.3fs)",
                    request.method,
                    route_path,
                    status_code,
                    elapsed,
                    extra={"request_id": request_id},
                )
        reset_request_id(req_token)


# Registered after observability_middleware so CORS headers apply to 429/error responses as well.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Session-Token"],
)

if settings.allowed_hosts and settings.allowed_hosts != ["*"]:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)


app.include_router(game_router)
app.include_router(websocket_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Strategic Game Backend API",
        "version": "1.0.0",
        "status": "running",
    }


@app.get("/health")
async def health():
    """Liveness probe endpoint."""
    return {"status": "ok"}


@app.get("/ready")
async def readiness(request: Request):
    """Readiness probe verifying MongoDB and Redis connectivity."""
    mongodb_db = getattr(request.app.state, "mongodb_db", None)
    redis_client = getattr(request.app.state, "redis_client", None)
    if mongodb_db is None or redis_client is None:
        raise HTTPException(status_code=503, detail="Dependencies not initialized")
    try:
        await asyncio.gather(mongodb_db.command("ping"), redis_client.ping())
    except Exception as exc:
        logger.error("Readiness check failed: %s", exc)
        raise HTTPException(status_code=503, detail="Database or Redis unavailable") from exc
    cfg = getattr(request.app.state, "settings", settings)
    if getattr(cfg, "environment", "development") == "production":
        return {"status": "ready"}
    return {"status": "ready", "mongodb": "ok", "redis": "ok"}


@app.get("/metrics", include_in_schema=False)
async def prometheus_metrics(request: Request):
    """Prometheus exposition metrics endpoint."""
    if not settings.enable_metrics:
        raise HTTPException(status_code=404, detail="Metrics disabled")
    if settings.metrics_token:
        auth_header = request.headers.get("authorization", "")
        token_header = request.headers.get("x-metrics-token", "")
        candidate = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else token_header.strip()
        if not candidate or not hmac.compare_digest(candidate, settings.metrics_token):
            raise HTTPException(status_code=401, detail="Unauthorized metrics access")
    game_loop_manager = getattr(request.app.state, "game_loop_manager", None)
    ws_manager = getattr(request.app.state, "websocket_manager", None)
    active_games = len(game_loop_manager.services) if game_loop_manager else 0
    active_lobby_ws = (
        sum(len(conns) for conns in ws_manager.lobby_connections.values()) if ws_manager else 0
    )
    active_game_ws = (
        sum(len(conns) for conns in ws_manager.game_connections.values()) if ws_manager else 0
    )
    payload = metrics.render_prometheus(
        active_games=active_games,
        active_lobby_ws=active_lobby_ws,
        active_game_ws=active_game_ws,
    )
    return Response(content=payload, media_type="text/plain; version=0.0.4; charset=utf-8")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level=settings.log_level.lower(),
    )
