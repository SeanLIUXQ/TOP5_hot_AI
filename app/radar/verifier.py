"""Deterministic anti-hallucination verifier for Schema v1.1 metrics and _evidence_quotes (PRD 4 & 5.1)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.radar.schema import UNDISCLOSED, RadarItem

NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
WHITESPACE_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    return WHITESPACE_RE.sub(" ", text).strip().lower()


def _extract_numbers(text: str) -> set[str]:
    nums: set[str] = set()
    for raw in NUMBER_RE.findall(text):
        nums.add(raw)
        # Normalize trailing zeros like 48.0 -> 48
        if "." in raw:
            stripped = raw.rstrip("0").rstrip(".")
            if stripped:
                nums.add(stripped)
    return nums


@dataclass(slots=True)
class VerificationResult:
    ok: bool
    verified_quotes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    ungrounded_fields: list[str] = field(default_factory=list)


def verify_radar_item(item: RadarItem, source_text: str) -> VerificationResult:
    """Verify every _evidence_quotes entry is a true substring of source_text and all metric numbers trace to quotes."""
    norm_source = _norm(source_text)
    verified_quotes: list[str] = []
    errors: list[str] = []

    for idx, quote in enumerate(item.evidence_quotes):
        nq = _norm(quote)
        if not nq:
            continue
        if nq in norm_source:
            verified_quotes.append(quote)
        else:
            errors.append(f"_evidence_quotes[{idx}] 不是原文的精确子串: {quote[:80]!r}")

    quotes_blob = " ".join(verified_quotes)
    quote_numbers = _extract_numbers(quotes_blob)
    ungrounded_fields: list[str] = []

    metric_fields = (
        ("throughput_latency", item.metrics.throughput_latency),
        ("memory_footprint", item.metrics.memory_footprint),
        ("precision_delta", item.metrics.precision_delta),
    )

    for field_name, value in metric_fields:
        if not value or value == UNDISCLOSED:
            continue
        claimed_nums = _extract_numbers(value)
        if not claimed_nums:
            continue
        if not verified_quotes:
            ungrounded_fields.append(field_name)
            errors.append(f"metrics.{field_name} 包含数值 {sorted(claimed_nums)} 但无有效原文 _evidence_quotes 支撑")
            continue
        missing = [n for n in NUMBER_RE.findall(value) if n not in quote_numbers and n.rstrip("0").rstrip(".") not in quote_numbers]
        if missing:
            ungrounded_fields.append(field_name)
            errors.append(
                f"metrics.{field_name} 中的数值 {missing} 未出现在已核验的 _evidence_quotes 中（疑似幻觉或基线错配）"
            )

    return VerificationResult(
        ok=(len(errors) == 0),
        verified_quotes=verified_quotes,
        errors=errors,
        ungrounded_fields=ungrounded_fields,
    )


def downgrade_ungrounded_metrics(item: RadarItem, result: VerificationResult) -> RadarItem:
    """Deterministically downgrade any ungrounded metric fields to '未披露 / 待实测'."""
    updated_metrics = item.metrics.model_copy()
    for field_name in result.ungrounded_fields:
        if hasattr(updated_metrics, field_name):
            setattr(updated_metrics, field_name, UNDISCLOSED)

    return item.model_copy(
        update={
            "metrics": updated_metrics,
            "evidence_quotes": result.verified_quotes,
        }
    )
