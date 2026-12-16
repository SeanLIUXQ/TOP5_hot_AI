"""End-to-end AI Infra Early-Signal Radar pipeline (PRD v1.1)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.core.config import Settings
from app.radar.collectors.arxiv import ArxivCollector
from app.radar.collectors.base import BaseCollector, run_collectors_isolated
from app.radar.collectors.community import CommunityBenchmarkCollector
from app.radar.collectors.github_signals import GitHubEarlySignalCollector
from app.radar.collectors.huggingface import HuggingFaceCollector
from app.radar.collectors.mock_signals import MockRadarCollector
from app.radar.collectors.vendors import VendorAndCoreTeamCollector
from app.radar.filters import evaluate_cluster_filter
from app.radar.llm import TwoStageLLMExtractor
from app.radar.schema import DailyRadarEdition, RadarItem, RawSignal, WatchlistCandidate
from app.radar.scoring import score_cluster
from app.radar.store import RadarStateStore, align_raw_signals, compute_content_hash


def build_default_collectors(settings: Settings, mock: bool = False) -> list[BaseCollector]:
    if mock:
        return [MockRadarCollector()]
    return [
        ArxivCollector(timeout=settings.http_timeout_seconds, max_retries=settings.http_max_retries),
        HuggingFaceCollector(timeout=settings.http_timeout_seconds, max_retries=settings.http_max_retries),
        GitHubEarlySignalCollector(
            token=settings.github_token,
            rest_endpoint=settings.github_rest_endpoint,
            timeout=settings.http_timeout_seconds,
            max_retries=settings.http_max_retries,
        ),
        CommunityBenchmarkCollector(
            reddit_client_id=settings.reddit_client_id,
            reddit_client_secret=settings.reddit_client_secret,
            user_agent=settings.reddit_user_agent,
            timeout=settings.http_timeout_seconds,
            max_retries=settings.http_max_retries,
        ),
        VendorAndCoreTeamCollector(
            github_token=settings.github_token,
            gitee_token=settings.gitee_token,
            github_endpoint=settings.github_rest_endpoint,
            timeout=settings.http_timeout_seconds,
            max_retries=settings.http_max_retries,
        ),
    ]


def run_daily_radar_pipeline(
    settings: Settings,
    store: RadarStateStore,
    *,
    edition_date: date | None = None,
    mock: bool = False,
    collectors: list[BaseCollector] | None = None,
) -> DailyRadarEdition:
    """Execute ingestion -> alignment -> static filter -> bimodal scoring -> 2-stage LLM -> state machine."""
    today = edition_date or datetime.now(UTC).date()
    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    active_collectors = collectors if collectors is not None else build_default_collectors(settings, mock=mock)
    raw_signals, source_status = run_collectors_isolated(active_collectors)

    # Inject pending community [radar-submit] items as high-priority signals
    pending_subs = store.consume_pending_submissions()
    for sub in pending_subs:
        url = sub["url"]
        raw_signals.append(
            RawSignal(
                source="community_submit",
                source_label=f"社区提报 (#{sub.get('issue_number') or 'manual'})",
                title=sub.get("title") or url.rstrip("/").split("/")[-1],
                summary=f"社区提报早期黑马链接: {url}",
                raw_text=f"Community submission: {sub.get('title') or ''} {url}",
                repo_url=url if "github.com" in url or "gitee.com" in url else None,
                paper_url=url if "arxiv.org" in url else None,
                discussion_url=url if not any(d in url for d in ("github.com", "gitee.com", "arxiv.org")) else None,
                has_code=("github.com" in url or "gitee.com" in url),
                published_at=datetime.now(UTC),
            )
        )

    clusters = align_raw_signals(raw_signals)
    extractor = TwoStageLLMExtractor(settings, store)

    filtered_out = 0
    stage1_candidates: list[tuple] = []

    for cluster in clusters:
        if store.is_blacklisted(cluster.canonical_key, cluster.repo_url, cluster.arxiv_id):
            filtered_out += 1
            continue

        filt = evaluate_cluster_filter(cluster)
        if not filt.passed:
            filtered_out += 1
            continue

        score = score_cluster(
            cluster,
            has_substantial_low_level_code=filt.has_substantial_low_level_code,
            code_threshold=settings.radar_code_threshold,
            paper_threshold=settings.radar_paper_threshold,
        )
        if score.total_score < settings.radar_stage1_threshold:
            filtered_out += 1
            continue

        source_text = "\n\n".join(
            f"[{s.source_label}] {s.title}\n{s.summary}\n{s.raw_text}" for s in cluster.signals
        )
        stage1_candidates.append((cluster, score, source_text))

    # Sort descending by score so highest-potential signals get Stage 2 capacity first
    stage1_candidates.sort(key=lambda x: x[1].total_score, reverse=True)

    published_items: list[RadarItem] = []
    upgraded_ids: list[str] = []
    watchlist: list[WatchlistCandidate] = []
    stage2_used = 0

    for cluster, score, source_text in stage1_candidates:
        if not extractor.stage1_screen(cluster, source_text, today):
            filtered_out += 1
            continue

        existing = store.find_entity(cluster.canonical_key, cluster.repo_url, cluster.arxiv_id)
        if not score.meets_threshold:
            primary_url = (
                cluster.repo_url
                or cluster.paper_url
                or cluster.pr_or_rfc_url
                or cluster.discussion_url
                or ""
            )
            watchlist.append(
                WatchlistCandidate(
                    entity_key=cluster.canonical_key,
                    project_name=cluster.signals[0].title[:120],
                    signal_score=score.total_score,
                    lifecycle_stage=score.lifecycle_stage,
                    sources=list(dict.fromkeys(s.source_label for s in cluster.signals)),
                    primary_url=primary_url,
                    summary=cluster.signals[0].summary[:200],
                    reason=(
                        "触发异常风控转人工审核"
                        if score.needs_manual_review
                        else f"得分 {score.total_score:.1f} < 阈值 {score.threshold:.0f}，进入观察池"
                    ),
                )
            )
            continue

        should_publish, is_upgrade, update_reason = store.evaluate_state_transition(
            existing,
            score.lifecycle_stage,
            score.total_score,
            upgrade_delta=settings.radar_upgrade_delta,
        )
        if not should_publish:
            continue

        if stage2_used >= settings.radar_stage2_daily_cap:
            break
        stage2_used += 1

        entity_id = existing["entity_id"] if existing is not None else store.next_entity_id(today)
        item = extractor.stage2_extract(
            entity_id=entity_id,
            cluster=cluster,
            score=score,
            source_text=source_text,
            captured_at=now_iso,
            update_reason=update_reason,
            today=today,
        )
        initial_stars = max((s.stars for s in cluster.signals), default=0)
        store.upsert_entity(
            item=item,
            canonical_key=cluster.canonical_key,
            edition_date=today,
            content_hash=compute_content_hash(source_text),
            initial_stars=initial_stars,
            needs_manual_review=score.needs_manual_review,
            is_upgrade=is_upgrade,
        )
        published_items.append(item)
        if is_upgrade:
            upgraded_ids.append(item.id)

    edition = DailyRadarEdition(
        edition_date=today.isoformat(),
        generated_at=now_iso,
        is_quiet_day=(len(published_items) == 0),
        items=published_items,
        upgraded_ids=upgraded_ids,
        watchlist=watchlist[:10],
        source_status=source_status,
        llm_cost_usd=round(store.get_daily_llm_cost(today), 4),
        filtered_out_count=filtered_out,
    )
    store.save_edition(today, edition.is_quiet_day, edition.model_dump_json(by_alias=True))
    return edition
