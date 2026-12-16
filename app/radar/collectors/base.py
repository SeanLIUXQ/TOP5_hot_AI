"""Collector base utilities: exponential backoff HTTP client and single-source fault isolation."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.radar.schema import RawSignal

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class CollectorResult:
    source_name: str
    signals: list[RawSignal] = field(default_factory=list)
    status: str = "ok"  # "ok" | "degraded" | "failed"
    error: str | None = None


class BaseCollector(ABC):
    name: str = "base"

    def __init__(self, timeout: float = 20.0, max_retries: int = 2) -> None:
        self.timeout = timeout
        self.max_retries = max_retries

    def request_with_backoff(
        self,
        client: httpx.Client,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = client.request(method, url, params=params, headers=headers, timeout=self.timeout)
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                    delay = min(2.0 ** attempt, 8.0)
                    time.sleep(delay)
                    continue
                resp.raise_for_status()
                return resp
            except (httpx.HTTPError, OSError) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(min(2.0 ** attempt, 8.0))
        assert last_exc is not None
        raise last_exc

    @abstractmethod
    def collect(self) -> list[RawSignal]:
        raise NotImplementedError


def run_collectors_isolated(
    collectors: list[BaseCollector],
) -> tuple[list[RawSignal], dict[str, str]]:
    """Run all collectors with single-source fault isolation (PRD 5.1)."""
    all_signals: list[RawSignal] = []
    source_status: dict[str, str] = {}

    for collector in collectors:
        try:
            signals = collector.collect()
            all_signals.extend(signals)
            source_status[collector.name] = f"ok ({len(signals)})"
        except Exception as exc:  # noqa: BLE001
            logger.warning("Collector %s failed (isolated): %s", collector.name, exc)
            source_status[collector.name] = f"failed: {type(exc).__name__}"

    return all_signals, source_status
