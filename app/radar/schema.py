"""Strict Output Schema v1.1 and intermediate pipeline models (PRD Section 4)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.radar.taxonomy import (
    SECONDARY_BY_PILLAR,
    AccelerationTier,
    LifecycleStage,
    PrimaryPillar,
)

UNDISCLOSED = "未披露 / 待实测"


class SignalUrls(BaseModel):
    repo: str | None = None
    paper: str | None = None
    pr_or_rfc: str | None = None
    discussion: str | None = None

    @model_validator(mode="after")
    def require_at_least_one_url(self) -> SignalUrls:
        if not any((self.repo, self.paper, self.pr_or_rfc, self.discussion)):
            raise ValueError("urls must include at least one non-empty link")
        return self


class SignalCategory(BaseModel):
    primary: PrimaryPillar
    secondary: str

    @model_validator(mode="after")
    def validate_secondary_matches_primary(self) -> SignalCategory:
        allowed = SECONDARY_BY_PILLAR[self.primary]
        if self.secondary not in allowed:
            raise ValueError(
                f"secondary '{self.secondary}' is invalid for {self.primary.value}; expected one of {allowed}"
            )
        return self


class SignalMetrics(BaseModel):
    test_context: str = UNDISCLOSED
    throughput_latency: str = UNDISCLOSED
    memory_footprint: str = UNDISCLOSED
    precision_delta: str = UNDISCLOSED
    baseline: str = UNDISCLOSED
    verification_tier: str = "论文/作者自报"


class EarlySignalMeta(BaseModel):
    sources: list[str] = Field(min_length=1)
    signal_score: float = Field(ge=0.0, le=100.0)
    star_velocity_7d: str = UNDISCLOSED
    captured_at: str
    update_reason: str = "首次入库"


class RadarItem(BaseModel):
    """Canonical Intelligence Item conforming to PRD Schema v1.1."""

    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(pattern=r"^radar-\d{8}-\d{3,}$")
    project_name: str = Field(min_length=1, max_length=160)
    lifecycle_stage: LifecycleStage
    license: str = Field(min_length=1)
    urls: SignalUrls
    category: SignalCategory
    target_hardware: list[str] = Field(min_length=1)
    acceleration_tier: AccelerationTier
    core_architecture: str = Field(min_length=10)
    metrics: SignalMetrics
    early_signal: EarlySignalMeta
    evidence_quotes: list[str] = Field(default_factory=list, alias="_evidence_quotes")

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize for public UI/API (hides internal _evidence_quotes)."""
        data = self.model_dump(mode="json", by_alias=True)
        data.pop("_evidence_quotes", None)
        return data

    def to_storage_dict(self) -> dict[str, Any]:
        """Serialize full Schema v1.1 including _evidence_quotes."""
        return self.model_dump(mode="json", by_alias=True)


class RawSignal(BaseModel):
    """Normalized raw event emitted by any upstream collector."""

    source: str  # e.g., "arxiv", "huggingface", "github_new", "github_fork", "github_rfc", "reddit", "hn", "vendor_github", "vendor_gitee", "community_submit"
    source_label: str  # human-readable label, e.g., "GitHub 新建仓库 (11 天)"
    title: str
    summary: str = ""
    raw_text: str = ""  # README, paper abstract/table, PR body, or community benchmark log
    repo_url: str | None = None
    paper_url: str | None = None
    pr_or_rfc_url: str | None = None
    discussion_url: str | None = None
    arxiv_id: str | None = None
    license_spdx: str = "未披露"
    stars: int = 0
    stars_delta_7d: int = 0
    stars_delta_24h: int = 0
    forks: int = 0
    issues_count: int = 0
    commits_7d: int = 0
    custom_commits_count: int = 0
    core_maintainer_reviews: int = 0
    repo_age_days: int | None = None
    is_fork: bool = False
    is_pr_or_rfc: bool = False
    independent_repros: int = 0
    has_code: bool = False
    file_paths: list[str] = Field(default_factory=list)
    code_snippets: list[str] = Field(default_factory=list)
    languages: dict[str, int] = Field(default_factory=dict)
    vendor_tag: str | None = None  # "芯片半导体原厂" | "系统软件团队" | None
    hardware_hints: list[str] = Field(default_factory=list)
    published_at: datetime | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class WatchlistCandidate(BaseModel):
    """Candidate in observation range (50 <= score < threshold) for quiet-day briefings."""

    entity_key: str
    project_name: str
    signal_score: float
    lifecycle_stage: LifecycleStage
    sources: list[str]
    primary_url: str
    summary: str
    reason: str = "处于观察区间，持续跟踪后续代码/实测信号"


class DailyRadarEdition(BaseModel):
    """Daily output bundle (supports both official daily drops and quiet-day watchlists)."""

    edition_date: str
    generated_at: str
    is_quiet_day: bool
    items: list[RadarItem] = Field(default_factory=list)
    upgraded_ids: list[str] = Field(default_factory=list)
    watchlist: list[WatchlistCandidate] = Field(default_factory=list)
    source_status: dict[str, str] = Field(default_factory=dict)
    llm_cost_usd: float = 0.0
    filtered_out_count: int = 0
