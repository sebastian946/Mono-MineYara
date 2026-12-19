"""Limits against abuse: guessing passwords, mass sign-ups and running up the bill of the agent.

- Login and register limits live in memory, per server process: enough against a single
  attacker on one instance, and they reset on restart.
- The daily agent limits (per account and for the whole service) are counted in the database
  (crud.count_agent_usage), so they hold across instances and restarts, and the global one
  also counts accounts that were deleted.
- `agent_slot` caps how many agent calls run at once, so a few accounts cannot hold every
  server thread for minutes and starve everyone else.
"""

import ipaddress
import threading
import time
from collections import defaultdict, deque
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException, Request, status

from db import crud
from routes.auth import SessionDep
from settings.settings import settings

# Every this many events, keys nobody has used for a whole window are dropped, so the
# limiters cannot grow without bound with random emails or addresses.
SWEEP_EVERY = 1000


class SlidingWindowLimiter:
    """Counts events per key within a moving time window."""

    def __init__(self, max_events: int, window_seconds: float):
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._hits_since_sweep = 0

    def _prune(self, key: str, now: float) -> int:
        events = self._events.get(key)
        if events is None:
            return 0
        while events and events[0] <= now - self.window_seconds:
            events.popleft()
        if not events:
            del self._events[key]
            return 0
        return len(events)

    def count(self, key: str) -> int:
        with self._lock:
            return self._prune(key, time.monotonic())

    def is_blocked(self, key: str) -> bool:
        return self.count(key) >= self.max_events

    def hit(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now)
            self._events[key].append(now)
            self._hits_since_sweep += 1
            if self._hits_since_sweep >= SWEEP_EVERY:
                self._hits_since_sweep = 0
                for other in list(self._events):
                    self._prune(other, now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            self._hits_since_sweep = 0


window = settings.LOGIN_WINDOW_MINUTES * 60
# Failed logins per email, and per email and address: once an email is blocked, only the
# addresses that failed on it stay blocked, so an attacker cannot lock its owner out.
login_failures = SlidingWindowLimiter(settings.LOGIN_MAX_FAILURES, window)
login_failures_from = SlidingWindowLimiter(1, window)
# Failures per address are allowed more room, since several people can share one address.
login_failures_by_ip = SlidingWindowLimiter(settings.LOGIN_MAX_FAILURES * 4, window)
registrations = SlidingWindowLimiter(settings.REGISTER_MAX_PER_HOUR, 3600)
# Reset codes requested per email and per address, and wrong codes tried per address (each
# code also dies after PASSWORD_RESET_MAX_ATTEMPTS wrong guesses).
reset_requests = SlidingWindowLimiter(settings.PASSWORD_RESET_REQUESTS_PER_HOUR, 3600)
reset_requests_by_ip = SlidingWindowLimiter(settings.PASSWORD_RESET_REQUESTS_PER_HOUR * 4, 3600)
reset_failures_by_ip = SlidingWindowLimiter(settings.PASSWORD_RESET_MAX_ATTEMPTS * 4, window)


def client_ip(request: Request) -> str:
    """The caller's address, as the key of the per-address limits.

    Behind the PaaS proxy uvicorn runs with --proxy-headers, which sets it from X-Forwarded-For
    (start.sh trusts only private networks); the header is not read here, so a client cannot
    choose its own key. An IPv6 client usually controls a whole /64, so that is the key.
    """
    host = request.client.host if request.client else "unknown"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return host


def too_many(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)


def login_is_blocked(email: str, ip: str) -> bool:
    if login_failures_by_ip.is_blocked(ip):
        return True
    # A blocked email still accepts attempts from addresses that have not failed on it.
    return login_failures.is_blocked(email) and login_failures_from.is_blocked(f"{email}|{ip}")


def record_login_failure(email: str, ip: str) -> None:
    login_failures.hit(email)
    login_failures_from.hit(f"{email}|{ip}")
    login_failures_by_ip.hit(ip)


def record_login_success(email: str) -> None:
    login_failures.reset(email)


def check_agent_quota(session: SessionDep, user_id: int) -> None:
    """Raise when the account, or the whole service, has used up its agent calls for 24 hours."""
    if crud.count_agent_usage(session, user_id) >= settings.DAILY_AGENT_LIMIT:
        raise too_many("Daily limit of assistant requests reached. Please try again tomorrow.")
    if crud.count_agent_usage(session, None) >= settings.GLOBAL_DAILY_AGENT_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The assistant is not taking more requests today. Please try again later.",
        )


_running: dict[int, int] = defaultdict(int)
_running_lock = threading.Lock()


@contextmanager
def agent_slot(user_id: int) -> Iterator[None]:
    """Hold one of the agent's places while a call runs; 429 for the account or 503 for the
    service when none is free (the client retries later instead of waiting on a busy server)."""
    with _running_lock:
        if _running[user_id] >= settings.AGENT_CONCURRENCY_PER_ACCOUNT:
            raise too_many("Yara is already working on another request of yours. Wait for it to finish.")
        if sum(_running.values()) >= settings.AGENT_CONCURRENCY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The assistant is busy right now. Please try again in a minute.",
            )
        _running[user_id] += 1
    try:
        yield
    finally:
        with _running_lock:
            _running[user_id] -= 1
            if _running[user_id] <= 0:
                del _running[user_id]
