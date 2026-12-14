"""Lightweight zero-dependency Prometheus metrics registry for Geopactum backend."""
import os
import resource
import threading
import time
from collections import defaultdict

_LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
_MAX_HTTP_METRIC_KEYS = 2048
_MAX_WS_REJECTION_KEYS = 128


def _get_process_rss_bytes() -> int:
    """Read resident set size in bytes on Linux (/proc/self/statm) or fallback to getrusage."""
    try:
        with open("/proc/self/statm", "r", encoding="utf-8") as fh:
            parts = fh.read().split()
            if len(parts) >= 2:
                return int(parts[1]) * os.sysconf("SC_PAGE_SIZE")
    except Exception:
        pass
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return int(usage.ru_maxrss) * 1024


class MetricsRegistry:
    """Thread-safe Prometheus text-format metrics collector."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._http_requests: dict[tuple[str, str, str], int] = defaultdict(int)
        self._http_route_duration_sum: dict[tuple[str, str], float] = defaultdict(float)
        self._http_route_duration_count: dict[tuple[str, str], int] = defaultdict(int)
        self._http_duration_buckets: dict[float, int] = {b: 0 for b in _LATENCY_BUCKETS}
        self._http_duration_count: int = 0
        self._http_duration_sum: float = 0.0
        self._round_duration_buckets: dict[float, int] = {b: 0 for b in _LATENCY_BUCKETS}
        self._round_duration_count: int = 0
        self._round_duration_sum: float = 0.0
        self._pubsub_errors: int = 0
        self._games_started: int = 0
        self._games_finished: int = 0
        self._games_abandoned: int = 0
        self._games_crashed: int = 0
        self._rate_limit_fallbacks: int = 0
        self._db_write_errors: int = 0
        self._ws_rejections: dict[str, int] = defaultdict(int)
        self._started_at: float = time.time()

    def record_http_request(self, method: str, path: str, status_code: int, duration_seconds: float) -> None:
        duration = max(0.0, duration_seconds)
        with self._lock:
            key = (method, path, str(status_code))
            if key not in self._http_requests and len(self._http_requests) >= _MAX_HTTP_METRIC_KEYS:
                key = (method, "__overflow__", str(status_code))
            self._http_requests[key] += 1

            route_key = (method, key[1])
            self._http_route_duration_sum[route_key] += duration
            self._http_route_duration_count[route_key] += 1

            self._http_duration_count += 1
            self._http_duration_sum += duration
            for bound in _LATENCY_BUCKETS:
                if duration <= bound:
                    self._http_duration_buckets[bound] += 1

    def record_round_duration(self, duration_seconds: float) -> None:
        duration = max(0.0, duration_seconds)
        with self._lock:
            self._round_duration_count += 1
            self._round_duration_sum += duration
            for bound in _LATENCY_BUCKETS:
                if duration <= bound:
                    self._round_duration_buckets[bound] += 1

    def inc_pubsub_error(self) -> None:
        with self._lock:
            self._pubsub_errors += 1

    def inc_game_started(self) -> None:
        with self._lock:
            self._games_started += 1

    def inc_game_finished(self) -> None:
        with self._lock:
            self._games_finished += 1

    def inc_game_abandoned(self) -> None:
        with self._lock:
            self._games_abandoned += 1

    def inc_game_crashed(self) -> None:
        with self._lock:
            self._games_crashed += 1

    def inc_rate_limit_fallback(self) -> None:
        with self._lock:
            self._rate_limit_fallbacks += 1

    def inc_db_write_error(self) -> None:
        with self._lock:
            self._db_write_errors += 1

    def inc_ws_rejection(self, reason: str) -> None:
        with self._lock:
            key = reason if (reason in self._ws_rejections or len(self._ws_rejections) < _MAX_WS_REJECTION_KEYS) else "__overflow__"
            self._ws_rejections[key] += 1

    def render_prometheus(
        self,
        active_games: int = 0,
        active_lobby_ws: int = 0,
        active_game_ws: int = 0,
    ) -> str:
        lines: list[str] = []
        rss_bytes = _get_process_rss_bytes()
        cpu_seconds = time.process_time()
        with self._lock:
            lines.append("# HELP geopactum_uptime_seconds Process uptime in seconds.")
            lines.append("# TYPE geopactum_uptime_seconds gauge")
            lines.append(f"geopactum_uptime_seconds {max(0.0, time.time() - self._started_at):.3f}")

            lines.append("# HELP geopactum_process_resident_memory_bytes Resident memory size in bytes.")
            lines.append("# TYPE geopactum_process_resident_memory_bytes gauge")
            lines.append(f"geopactum_process_resident_memory_bytes {rss_bytes}")

            lines.append("# HELP geopactum_process_cpu_seconds_total Total user and system CPU time spent in seconds.")
            lines.append("# TYPE geopactum_process_cpu_seconds_total counter")
            lines.append(f"geopactum_process_cpu_seconds_total {cpu_seconds:.6f}")

            lines.append("# HELP geopactum_active_games Number of active game loops in this worker.")
            lines.append("# TYPE geopactum_active_games gauge")
            lines.append(f"geopactum_active_games {active_games}")

            lines.append("# HELP geopactum_games_started_total Total number of matches started.")
            lines.append("# TYPE geopactum_games_started_total counter")
            lines.append(f"geopactum_games_started_total {self._games_started}")

            lines.append("# HELP geopactum_games_finished_total Total number of matches completed normally.")
            lines.append("# TYPE geopactum_games_finished_total counter")
            lines.append(f"geopactum_games_finished_total {self._games_finished}")

            lines.append("# HELP geopactum_games_abandoned_total Total number of matches abandoned during setup.")
            lines.append("# TYPE geopactum_games_abandoned_total counter")
            lines.append(f"geopactum_games_abandoned_total {self._games_abandoned}")

            lines.append("# HELP geopactum_games_crashed_total Total number of matches terminated by an unexpected error.")
            lines.append("# TYPE geopactum_games_crashed_total counter")
            lines.append(f"geopactum_games_crashed_total {self._games_crashed}")

            lines.append("# HELP geopactum_rate_limit_fallbacks_total Rate-limiter fallbacks to local memory due to Redis errors.")
            lines.append("# TYPE geopactum_rate_limit_fallbacks_total counter")
            lines.append(f"geopactum_rate_limit_fallbacks_total {self._rate_limit_fallbacks}")

            lines.append("# HELP geopactum_db_write_errors_total Failed background MongoDB round state writes after retries.")
            lines.append("# TYPE geopactum_db_write_errors_total counter")
            lines.append(f"geopactum_db_write_errors_total {self._db_write_errors}")

            lines.append("# HELP geopactum_active_ws_connections Active WebSocket connections by channel.")
            lines.append("# TYPE geopactum_active_ws_connections gauge")
            lines.append(f'geopactum_active_ws_connections{{channel="lobby"}} {active_lobby_ws}')
            lines.append(f'geopactum_active_ws_connections{{channel="game"}} {active_game_ws}')

            lines.append("# HELP geopactum_pubsub_publish_errors_total Failed Redis Pub/Sub publish calls.")
            lines.append("# TYPE geopactum_pubsub_publish_errors_total counter")
            lines.append(f"geopactum_pubsub_publish_errors_total {self._pubsub_errors}")

            lines.append("# HELP geopactum_ws_rejected_total Rejected WebSocket connections by reason.")
            lines.append("# TYPE geopactum_ws_rejected_total counter")
            for reason, count in sorted(self._ws_rejections.items()):
                safe_reason = reason.replace('"', '\\"')
                lines.append(f'geopactum_ws_rejected_total{{reason="{safe_reason}"}} {count}')

            lines.append("# HELP geopactum_http_requests_total Total HTTP requests processed.")
            lines.append("# TYPE geopactum_http_requests_total counter")
            for (method, path, status), count in sorted(self._http_requests.items()):
                lines.append(
                    f'geopactum_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
                )

            lines.append("# HELP geopactum_http_route_duration_seconds_sum Total HTTP request duration per route.")
            lines.append("# TYPE geopactum_http_route_duration_seconds_sum counter")
            for (method, path), total in sorted(self._http_route_duration_sum.items()):
                lines.append(
                    f'geopactum_http_route_duration_seconds_sum{{method="{method}",path="{path}"}} {total:.6f}'
                )

            lines.append("# HELP geopactum_http_route_duration_seconds_count Total HTTP request count per route.")
            lines.append("# TYPE geopactum_http_route_duration_seconds_count counter")
            for (method, path), count in sorted(self._http_route_duration_count.items()):
                lines.append(
                    f'geopactum_http_route_duration_seconds_count{{method="{method}",path="{path}"}} {count}'
                )

            lines.append("# HELP geopactum_http_request_duration_seconds HTTP request latency histogram.")
            lines.append("# TYPE geopactum_http_request_duration_seconds histogram")
            for bound in _LATENCY_BUCKETS:
                lines.append(
                    f'geopactum_http_request_duration_seconds_bucket{{le="{bound}"}} {self._http_duration_buckets[bound]}'
                )
            lines.append(f'geopactum_http_request_duration_seconds_bucket{{le="+Inf"}} {self._http_duration_count}')
            lines.append(f"geopactum_http_request_duration_seconds_sum {self._http_duration_sum:.6f}")
            lines.append(f"geopactum_http_request_duration_seconds_count {self._http_duration_count}")

            lines.append("# HELP geopactum_round_processing_duration_seconds Turn resolution duration histogram.")
            lines.append("# TYPE geopactum_round_processing_duration_seconds histogram")
            for bound in _LATENCY_BUCKETS:
                lines.append(
                    f'geopactum_round_processing_duration_seconds_bucket{{le="{bound}"}} {self._round_duration_buckets[bound]}'
                )
            lines.append(f'geopactum_round_processing_duration_seconds_bucket{{le="+Inf"}} {self._round_duration_count}')
            lines.append(f"geopactum_round_processing_duration_seconds_sum {self._round_duration_sum:.6f}")
            lines.append(f"geopactum_round_processing_duration_seconds_count {self._round_duration_count}")

        return "\n".join(lines) + "\n"


metrics = MetricsRegistry()

