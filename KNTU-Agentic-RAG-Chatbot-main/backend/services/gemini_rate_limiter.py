"""Global Gemini rate limiter.

Ported from the thesis MVP (``D:\\Thesis\\MVP\\backend\\app\\services\\rate_limiter.py``,
roadmap section 13.1) and adapted to this project's flat imports.

The Gemini API key is shared by the whole service, so this limiter is global
rather than per client: even if each of the three concurrent users behaves
reasonably, their combined traffic can exceed the key's ceiling. Both
dimensions are enforced at once, because controlling only the request count is
not enough — a document consumes a meaningful number of tokens in the PDF
itself and, usually, more again in the Markdown it produces.

    Incoming Request -> GeminiRateLimiter -> Gemini API
                              |
                    RPM window (15/60s)
                    TPM window (250000/60s)

This is an in-memory implementation, sufficient for a single instance. A second
instance would need a shared store (Redis), otherwise each would enforce its
own copy of a budget that belongs to one shared key.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import deque
from dataclasses import dataclass

import config

logger = logging.getLogger(__name__)

# The RPM and TPM ceilings are both per-minute windows.
WINDOW_SECONDS = 60

# The Gemini documentation gives roughly 258 tokens per document page.
TOKENS_PER_PAGE = 258

# The Markdown coming back usually claims a larger share of the TPM budget than
# the PDF going in. This reserve covers the output side of the estimate so the
# limiter does not systematically under-count; the real figure replaces it on
# reconcile.
OUTPUT_TOKEN_RESERVE = 2_000


def estimate_tokens(page_count: int) -> int:
    """Estimate the tokens one conversion will consume.

    Counted from the page count rather than from the file size: a scanned PDF
    is mostly compressed image data, so its byte length says almost nothing
    about how many tokens Gemini will read.
    """
    return TOKENS_PER_PAGE * max(page_count, 1) + OUTPUT_TOKEN_RESERVE


class RateLimitExceeded(Exception):
    """Raised when no capacity frees up within the request's budget."""

    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("The Gemini rate limit was reached.")


@dataclass
class Reservation:
    """One admitted request's claim on the current window."""

    timestamp: float
    tokens: int


class GeminiRateLimiter:
    """Sliding-window limiter over both the RPM and TPM ceilings."""

    def __init__(
        self,
        rpm_limit: int | None = None,
        tpm_limit: int | None = None,
        window_seconds: int = WINDOW_SECONDS,
    ) -> None:
        self._rpm_limit = rpm_limit if rpm_limit is not None else config.GEMINI_RPM_LIMIT
        self._tpm_limit = tpm_limit if tpm_limit is not None else config.GEMINI_TPM_LIMIT
        self._window = window_seconds

        # Admitted requests, oldest first. Each entry's token count is mutated
        # in place by reconcile() once Gemini reports the real usage.
        self._requests: deque[float] = deque()
        self._tokens: deque[Reservation] = deque()

        # Serialises the check-and-reserve step so two coroutines cannot both
        # see the last free slot.
        self._lock = asyncio.Lock()

    # -- window bookkeeping ---------------------------------------------------

    def _prune(self, now: float) -> None:
        cutoff = now - self._window
        while self._requests and self._requests[0] <= cutoff:
            self._requests.popleft()
        while self._tokens and self._tokens[0].timestamp <= cutoff:
            self._tokens.popleft()

    def _tokens_used(self) -> int:
        return sum(reservation.tokens for reservation in self._tokens)

    def _wait_time(self, now: float, token_cost: int) -> float:
        """Seconds until both windows can admit a request of this size."""
        waits = []

        if self._requests and len(self._requests) >= self._rpm_limit:
            waits.append(self._requests[0] + self._window - now)

        if self._tokens and self._tokens_used() + token_cost > self._tpm_limit:
            # Walk oldest-first, releasing entries that will age out, until
            # enough room is free. A large call may need several entries to
            # expire before the window can admit it.
            freed = 0
            for reservation in self._tokens:
                freed += reservation.tokens
                if self._tokens_used() - freed + token_cost <= self._tpm_limit:
                    waits.append(reservation.timestamp + self._window - now)
                    break

        return max(waits) if waits else 0.0

    # -- public API -----------------------------------------------------------

    async def acquire(self, token_cost: int, max_wait_seconds: float) -> Reservation:
        """Reserve capacity for one request, waiting for it if necessary.

        If the current window has no room, the request waits in a short queue
        instead of being sent and provoking a 429 from Google. Waiting past the
        budget raises :class:`RateLimitExceeded` with a ``Retry-After`` value.
        """
        deadline = time.monotonic() + max_wait_seconds

        if token_cost > self._tpm_limit:
            # A single call bigger than the entire per-minute budget can never
            # be made to fit by waiting. The estimate is deliberately rough, so
            # refusing a legitimate document on the strength of it would be
            # worse than admitting it and correcting the count afterwards.
            logger.warning(
                "Estimated %d tokens exceeds the %d tokens/minute budget; "
                "admitting the request and reconciling with actual usage.",
                token_cost,
                self._tpm_limit,
            )

        while True:
            async with self._lock:
                now = time.monotonic()
                self._prune(now)
                wait = self._wait_time(now, token_cost)

                if wait <= 0:
                    reservation = Reservation(timestamp=now, tokens=token_cost)
                    self._requests.append(now)
                    self._tokens.append(reservation)
                    return reservation

                remaining = deadline - now

            if remaining <= 0:
                raise RateLimitExceeded(retry_after=max(1, math.ceil(wait)))

            # Sleep for the shorter of the two: whatever the window needs, or
            # what is left of this request's budget.
            await asyncio.sleep(min(wait, remaining))

    async def reconcile(self, reservation: Reservation, actual_tokens: int | None) -> None:
        """Replace an estimate with the real usage reported by Gemini."""
        if actual_tokens is None or actual_tokens < 0:
            return

        async with self._lock:
            delta = actual_tokens - reservation.tokens
            reservation.tokens = actual_tokens
            if delta:
                logger.info(
                    "Rate limiter reconciled token usage by %+d (estimated %d, "
                    "actual %d)",
                    delta,
                    reservation.tokens - delta,
                    actual_tokens,
                )

    # -- introspection (used by logging and tests) ----------------------------

    @property
    def requests_in_window(self) -> int:
        self._prune(time.monotonic())
        return len(self._requests)

    @property
    def tokens_in_window(self) -> int:
        self._prune(time.monotonic())
        return self._tokens_used()


# One limiter for the whole process: the budget belongs to the shared API key,
# not to any individual request or user.
gemini_rate_limiter = GeminiRateLimiter()