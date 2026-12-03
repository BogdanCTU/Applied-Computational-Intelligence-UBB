"""Helper decorators for retries and timing."""

from functools import wraps
import time

import requests

TRANSIENT_ERROR_NAMES = {
    "APIConnectionError",
    "APITimeoutError",
    "RateLimitError",
    "InternalServerError",
    "ServiceUnavailableError",
    "OllamaTransientError",
}


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError, OSError, requests.Timeout, requests.ConnectionError)):
        return True
    return type(exc).__name__ in TRANSIENT_ERROR_NAMES


def retry(attempts: int = 3, backoff: float = 0.5):
    """Retry a function when a temporary provider error happens."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            delay = backoff
            for attempt in range(attempts):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    if not _is_transient(exc) or attempt == attempts - 1:
                        raise
                    time.sleep(delay)
                    delay *= 2

        return wrapper

    return decorator


def timed(listener, bucket: str):
    """Measure how long a function takes and record it in the metrics listener."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            started = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                listener.add_timing(bucket, time.perf_counter() - started)

        return wrapper

    return decorator
