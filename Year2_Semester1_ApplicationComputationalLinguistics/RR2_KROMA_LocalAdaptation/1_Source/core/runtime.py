"""In-process metrics listener and timing decorator."""

from __future__ import annotations

import time
from functools import wraps
from typing import Any, Callable, Dict


class MetricsListener:
    """Collects token counters and stage execution timings for one pipeline run."""

    def __init__(self) -> None:
        self.api: Dict[str, int] = {
            "input_token": 0,
            "output_token": 0,
            "token_count": 0,
            "api_call_cnt": 0,
        }
        self.timings: Dict[str, float] = {
            "offline_refinement": 0.0,
            "online_refinement": 0.0,
        }

    def add_api(self, metrics: Dict[str, Any]) -> None:
        in_tok = int(metrics.get("input_token", 0) or 0)
        out_tok = int(metrics.get("output_token", 0) or 0)
        self.api["input_token"] += in_tok
        self.api["output_token"] += out_tok
        self.api["token_count"] += int(metrics.get("token_count", in_tok + out_tok) or 0)
        self.api["api_call_cnt"] += int(metrics.get("api_call_cnt", metrics.get("api_calls", 0)) or 0)

    def add_timing(self, bucket: str, seconds: float) -> None:
        self.timings[bucket] = self.timings.get(bucket, 0.0) + float(seconds)


def timed(listener: MetricsListener, bucket: str) -> Callable[..., Any]:
    """Decorator recording wall-clock duration of `fn` onto `listener`."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            started = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                listener.add_timing(bucket, time.perf_counter() - started)

        return wrapper

    return decorator
