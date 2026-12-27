# app/core/rate_limit.py
from collections import defaultdict, deque
from datetime import datetime, timezone
import threading
import time
from fastapi import HTTPException, Request

from app.core.config import DAILY_API_CAP


def get_client_ip(request: Request) -> str:
    """Extract real visitor IP behind Hugging Face / reverse proxies."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_ip = forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Thread-safe per-IP sliding-window limiter + global UTC daily cap."""

    def __init__(
        self,
        analyze_per_minute: int = 5,
        chat_per_minute: int = 15,
        daily_global_cap: int = 200,
    ):
        self.analyze_per_minute = analyze_per_minute
        self.chat_per_minute = chat_per_minute
        self.daily_global_cap = daily_global_cap
        self._lock = threading.Lock()
        self._windows: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._day_key: str = self._today()
        self._daily_count: int = 0

    @staticmethod
    def _today() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _roll_day_if_needed(self) -> None:
        today = self._today()
        if today != self._day_key:
            self._day_key = today
            self._daily_count = 0

    def check_and_record(self, request: Request, bucket: str) -> None:
        """Enforce per-IP per-minute limit and global daily cap."""
        ip = get_client_ip(request)
        limit = self.analyze_per_minute if bucket == "analyze" else self.chat_per_minute
        now = time.monotonic()

        with self._lock:
            self._roll_day_if_needed()
            if self._daily_count >= self.daily_global_cap:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        "Global daily demo quota reached. Saved sample results are "
                        "still available to explore — please try live analysis again tomorrow."
                    ),
                )

            key = (ip, bucket)
            window = self._windows[key]
            while window and now - window[0] > 60.0:
                window.popleft()

            if len(window) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Too many {bucket} requests from your connection "
                        f"(limit: {limit}/minute). Please wait a moment and try again."
                    ),
                )

            window.append(now)
            self._daily_count += 1

    def get_usage(self) -> dict:
        with self._lock:
            self._roll_day_if_needed()
            return {
                "date_utc": self._day_key,
                "daily_count": self._daily_count,
                "daily_cap": self.daily_global_cap,
            }

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()
            self._day_key = self._today()
            self._daily_count = 0


rate_limiter = RateLimiter(daily_global_cap=DAILY_API_CAP)
