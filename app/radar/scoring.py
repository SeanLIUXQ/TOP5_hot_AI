"""Bimodal early-potential scoring engine (PRD Section 2.2)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from app.radar.store import AlignedCluster
from app.radar.taxonomy import (
    TIER1_HARDWARE_FORMATS,
    TIER2_KERNEL_SCHEDULING,
    LifecycleStage,
)

THROUGHPUT_VRAM_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*(?:tok/s|tokens?/s|t/s|gb/s|ms)\b|\b(?:ttft|tpot|vram|dram)\b)",
    re.IGNORECASE,
)
PRECISION_RE = re.compile(
    r"(?:\b(?:kld|kl\s+divergence|ppl|perplexity|wikitext|mmlu|gsm8k|lossless|bit-exact)\b)",
    re.IGNORECASE,
)
BASELINE_RE = re.compile(
    r"(?:\bvs\.?\b|\bbaseline\b|\bcompared\s+to\b|对比|基线)",
    re.IGNORECASE,
)
CONTEXT_RE = re.compile(
    r"(?:\b(?:batch|bs\s*=|context|ctx|\d+k\b|\d+b\b|llama|qwen|deepseek|rtx|gb10|m4|a100|h100|h200)\b)",
    re.IGNORECASE,
)
HYPE_CLAIM_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?x\s*(?:faster|speedup)\b|提速\s*\d+\s*倍|\b10x\b|\b100x\b)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class ScoreBreakdown:
    mode: str  # "code" | "paper_only"
    total_score: float
    s_velocity: float
    s_tech: float
    s_evidence: float
    p_risk: float
    threshold: float
    meets_threshold: bool
    needs_manual_review: bool = False
    lifecycle_stage: LifecycleStage = LifecycleStage.PAPER_ONLY
    matched_tier1: list[str] = field(default_factory=list)
    matched_tier2: list[str] = field(default_factory=list)
    risk_reasons: list[str] = field(default_factory=list)


def determine_lifecycle_stage(cluster: AlignedCluster) -> LifecycleStage:
    has_code = any(s.has_code for s in cluster.signals) or bool(cluster.repo_url)
    is_rfc_only = all(s.is_pr_or_rfc for s in cluster.signals)
    max_repros = max((s.independent_repros for s in cluster.signals), default=0)

    if max_repros >= 2 and has_code:
        return LifecycleStage.COMMUNITY_VERIFIED
    if is_rfc_only and not any(s.source in {"github_new", "github_fork", "vendor_github", "vendor_gitee"} for s in cluster.signals):
        return LifecycleStage.RFC_PR
    if has_code:
        return LifecycleStage.PROTOTYPE
    return LifecycleStage.PAPER_ONLY


def score_cluster(
    cluster: AlignedCluster,
    *,
    has_substantial_low_level_code: bool,
    code_threshold: float = 65.0,
    paper_threshold: float = 72.0,
) -> ScoreBreakdown:
    """Compute PRD 2.2 bimodal early-potential score in [0, 100]."""
    stage = determine_lifecycle_stage(cluster)
    has_code_mode = stage != LifecycleStage.PAPER_ONLY

    combined_text = "\n".join(
        f"{s.title}\n{s.summary}\n{s.raw_text}\n{' '.join(s.hardware_hints)}"
        for s in cluster.signals
    ).lower()

    # --- 1. S_velocity (only used in code-available mode) ---
    stars = max((s.stars for s in cluster.signals), default=0)
    delta_star_7d = max((s.stars_delta_7d for s in cluster.signals), default=0)
    stars_delta_24h = max((s.stars_delta_24h for s in cluster.signals), default=0)
    forks = max((s.forks for s in cluster.signals), default=0)
    issues = max((s.issues_count for s in cluster.signals), default=0)
    commits_7d = max((s.commits_7d for s in cluster.signals), default=0)
    custom_commits = max((s.custom_commits_count for s in cluster.signals), default=0)
    maintainer_reviews = max((s.core_maintainer_reviews for s in cluster.signals), default=0)
    ages = [s.repo_age_days for s in cluster.signals if s.repo_age_days is not None]
    min_age = min(ages) if ages else None
    is_pr_or_rfc = any(s.is_pr_or_rfc for s in cluster.signals)

    delta_eng_7d = commits_7d + 0.5 * issues + 2.0 * maintainer_reviews

    # B_ratio (0~15)
    b_ratio = 0.0
    if (20 <= stars < 1000 and stars > 0 and (forks / stars) > 0.15) or maintainer_reviews >= 3:
        b_ratio = 15.0
    elif stars >= 10 and forks > 0 and (forks / stars) > 0.10:
        b_ratio = 8.0

    # B_fresh (0~15)
    b_fresh = 15.0 if ((min_age is not None and min_age <= 14) or custom_commits > 10) else 0.0

    # Large established repo decay (alpha_scale = 0.35 if total stars > 5000, unless independent PR/RFC)
    alpha_scale = 0.35 if (stars > 5000 and not is_pr_or_rfc) else 1.0

    raw_velocity = (
        15.0 * math.log1p(max(delta_star_7d, 0))
        + 15.0 * math.log1p(max(delta_eng_7d, 0.0))
        + b_ratio
        + b_fresh
    )
    s_velocity = round(alpha_scale * min(100.0, raw_velocity), 2)

    # --- 2. S_tech (0~100) ---
    matched_t1 = [
        label
        for label, keywords in TIER1_HARDWARE_FORMATS.items()
        if any(kw in combined_text for kw in keywords)
    ]
    matched_t2 = [
        label
        for label, keywords in TIER2_KERNEL_SCHEDULING.items()
        if any(kw in combined_text for kw in keywords)
    ]
    t1_pts = min(40.0, len(matched_t1) * 20.0)
    t2_pts = min(40.0, len(matched_t2) * 20.0)
    t3_pts = 20.0 if has_substantial_low_level_code else 0.0
    if has_code_mode:
        s_tech = min(100.0, t1_pts + t2_pts + t3_pts)
    else:
        # Paper-only pre-prints have no repo code (Tier-3=0); map [0, 80] -> [0, 100]
        s_tech = min(100.0, (t1_pts + t2_pts) * 1.25)

    # --- 3. S_evidence (0~100) ---
    has_throughput_vram = bool(THROUGHPUT_VRAM_RE.search(combined_text))
    has_precision = bool(PRECISION_RE.search(combined_text))
    has_baseline = bool(BASELINE_RE.search(combined_text))
    has_context = len(set(CONTEXT_RE.findall(combined_text))) >= 2
    max_repros = max((s.independent_repros for s in cluster.signals), default=0)

    ev_basic = (25.0 if has_throughput_vram else 0.0) + (20.0 if has_precision else 0.0)
    ev_baseline = (10.0 if has_baseline else 0.0) + (10.0 if has_context else 0.0)
    ev_repro = 35.0 if max_repros >= 2 else (15.0 if max_repros == 1 else 0.0)
    if has_code_mode:
        s_evidence = min(100.0, ev_basic + ev_baseline + ev_repro)
    else:
        # Paper-only pre-prints cannot have code repro yet; map [0, 65] -> [0, 100]
        s_evidence = min(100.0, round((ev_basic + ev_baseline) * (100.0 / 65.0) + ev_repro, 2))

    # --- 4. P_risk (0~50) ---
    p_risk = 0.0
    risk_reasons: list[str] = []
    needs_manual_review = False

    # Black-box hype penalty (-30)
    if HYPE_CLAIM_RE.search(combined_text) and not has_baseline and not has_context and not has_substantial_low_level_code:
        p_risk += 30.0
        risk_reasons.append("黑盒营销宣称（无对比基线与测试上下文，扣 30 分）")

    # Abnormal star spike penalty (-50 + manual review)
    if stars_delta_24h >= 200 and forks == 0 and issues == 0 and commits_7d <= 1:
        p_risk += 50.0
        needs_manual_review = True
        risk_reasons.append("异常 Star 曲线（24h 暴增但零 Fork/零 Issue/单次提交，扣 50 分并转人工审核）")

    p_risk = min(50.0, p_risk)

    # --- 5. Bimodal total ---
    if has_code_mode:
        total = 0.35 * s_velocity + 0.35 * s_tech + 0.30 * s_evidence - p_risk
        threshold = code_threshold
        mode = "code"
    else:
        total = 0.55 * s_tech + 0.45 * s_evidence - p_risk
        threshold = paper_threshold
        mode = "paper_only"

    total = round(max(0.0, min(100.0, total)), 1)
    return ScoreBreakdown(
        mode=mode,
        total_score=total,
        s_velocity=s_velocity,
        s_tech=s_tech,
        s_evidence=s_evidence,
        p_risk=p_risk,
        threshold=threshold,
        meets_threshold=(total >= threshold and not needs_manual_review),
        needs_manual_review=needs_manual_review,
        lifecycle_stage=stage,
        matched_tier1=matched_t1,
        matched_tier2=matched_t2,
        risk_reasons=risk_reasons,
    )
