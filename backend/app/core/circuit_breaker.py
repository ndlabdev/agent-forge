"""Async circuit breaker for LLM provider calls."""

import asyncio
import enum
import logging
import time

logger = logging.getLogger(__name__)


class CircuitOpenError(Exception):
    """Raised when the circuit is open and requests are rejected."""

    def __init__(self, provider: str, retry_after: float):
        self.provider = provider
        self.retry_after = retry_after
        super().__init__(
            f"Circuit open for '{provider}' — retry in {retry_after:.0f}s"
        )


class _State(enum.Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class _CircuitState:
    __slots__ = ("state", "failure_count", "opened_at")

    def __init__(self) -> None:
        self.state = _State.CLOSED
        self.failure_count = 0
        self.opened_at = 0.0


class CircuitBreaker:
    """Per-key async circuit breaker.

    Usage::

        cb = CircuitBreaker()

        async with cb(key="openai"):
            result = await openai_call(...)
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._circuits: dict[str, _CircuitState] = {}
        self._lock = asyncio.Lock()

    def _get(self, key: str) -> _CircuitState:
        if key not in self._circuits:
            self._circuits[key] = _CircuitState()
        return self._circuits[key]

    async def _before(self, key: str) -> None:
        async with self._lock:
            cs = self._get(key)
            now = time.monotonic()

            if cs.state == _State.CLOSED:
                return

            if cs.state == _State.OPEN:
                elapsed = now - cs.opened_at
                if elapsed >= self.recovery_timeout:
                    cs.state = _State.HALF_OPEN
                    logger.info("Circuit %s → HALF_OPEN", key)
                    return
                raise CircuitOpenError(key, self.recovery_timeout - elapsed)

            # HALF_OPEN — allow the probe request through
            return

    async def record_success(self, key: str) -> None:
        async with self._lock:
            cs = self._get(key)
            cs.failure_count = 0
            if cs.state != _State.CLOSED:
                logger.info("Circuit %s → CLOSED", key)
                cs.state = _State.CLOSED

    async def record_failure(self, key: str) -> None:
        async with self._lock:
            cs = self._get(key)
            cs.failure_count += 1

            if cs.state == _State.HALF_OPEN:
                cs.state = _State.OPEN
                cs.opened_at = time.monotonic()
                logger.warning("Circuit %s → OPEN (half-open probe failed)", key)
                return

            if cs.failure_count >= self.failure_threshold:
                cs.state = _State.OPEN
                cs.opened_at = time.monotonic()
                logger.warning(
                    "Circuit %s → OPEN after %d failures", key, cs.failure_count
                )

    def __call__(self, key: str) -> "_CircuitContext":
        return _CircuitContext(self, key)


class _CircuitContext:
    """Async context manager returned by ``CircuitBreaker(key=...)``."""

    __slots__ = ("_cb", "_key")

    def __init__(self, cb: CircuitBreaker, key: str) -> None:
        self._cb = cb
        self._key = key

    async def __aenter__(self) -> None:
        await self._cb._before(self._key)

    async def __aexit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: object) -> bool:
        if exc_type is None:
            await self._cb.record_success(self._key)
        else:
            await self._cb.record_failure(self._key)
        return False  # don't suppress the exception


# Global singleton — shared across all adapters
circuit_breaker = CircuitBreaker()
