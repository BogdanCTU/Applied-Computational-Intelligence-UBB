"""Base collector class providing HTTP retries, local caching, and resumable state."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from application.config import DatasetConfig
from utilities.io_utils import read_json, read_jsonl, write_json, write_jsonl
from utilities.logging_utils import setup_logger


class BaseCollector(ABC):
    """Abstract base class for modular, resumable, cached C# dataset collectors."""

    source_name: str = "unknown"

    def __init__(
        self,
        raw_dir: Path,
        config: DatasetConfig | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.raw_dir = raw_dir
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.config = config or DatasetConfig()
        self.logger = logger or setup_logger(f"collector.{self.source_name}")
        self.records_path = self.raw_dir / "records.jsonl"
        self.stats_path = self.raw_dir / "collection_stats.json"
        self.state_path = self.raw_dir / "state.json"
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": "CISE-CSharp-BugDetector/1.0 (Academic Research)"}
        )

    def request_with_retry(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        stream: bool = False,
        timeout: Optional[int] = None,
    ) -> requests.Response:
        """Perform an HTTP GET with exponential backoff and polite error reporting."""
        last_exc: Exception | None = None
        req_timeout = timeout or self.config.request_timeout_seconds
        for attempt in range(1, self.config.max_retries + 1):
            try:
                response = self.session.get(
                    url,
                    params=params,
                    headers=headers,
                    stream=stream,
                    timeout=req_timeout,
                )
                if response.status_code in {429, 502, 503, 504}:
                    wait_s = min(30.0, 2.0**attempt)
                    self.logger.warning(
                        f"[{self.source_name}] HTTP {response.status_code} for {url}; "
                        f"retrying in {wait_s:.1f}s (attempt {attempt}/{self.config.max_retries})."
                    )
                    time.sleep(wait_s)
                    continue
                response.raise_for_status()
                return response
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < self.config.max_retries:
                    wait_s = min(20.0, 1.5**attempt)
                    self.logger.warning(
                        f"[{self.source_name}] Network error on {url}: {exc}. "
                        f"Retrying in {wait_s:.1f}s..."
                    )
                    time.sleep(wait_s)
        raise ConnectionError(
            f"[{self.source_name}] Failed to fetch {url} after {self.config.max_retries} attempts: {last_exc}"
        )

    def load_cached_records(self) -> List[Dict[str, Any]]:
        """Load previously collected records from local JSONL cache."""
        if not self.records_path.exists():
            return []
        return read_jsonl(self.records_path)

    def save_results(
        self,
        records: List[Dict[str, Any]],
        stats: Dict[str, Any],
    ) -> None:
        """Persist collected records and collection metadata atomically."""
        write_jsonl(self.records_path, records)
        write_json(self.stats_path, stats)

    def load_state(self) -> Dict[str, Any]:
        """Load resumable checkpoint state if present."""
        if self.state_path.exists():
            return read_json(self.state_path)
        return {}

    def save_state(self, state: Dict[str, Any]) -> None:
        """Persist resumable checkpoint state atomically."""
        write_json(self.state_path, state)

    @abstractmethod
    def collect(
        self,
        limit: Optional[int] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        """Collect samples and return summary dictionary with status and record count."""
        raise NotImplementedError
