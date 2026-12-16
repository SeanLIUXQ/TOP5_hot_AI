"""Comprehensive tests for AI Infra Early-Signal Intelligence Radar (PRD v1.1)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.radar.collectors.arxiv import ArxivCollector
from app.radar.collectors.base import BaseCollector, run_collectors_isolated
from app.radar.filters import evaluate_cluster_filter, strip_vendored_paths
from app.radar.notify import dispatch_notifications, send_email_digest
from app.radar.pipeline import run_daily_radar_pipeline
from app.radar.render import (
    render_daily_archive,
    render_daily_email_html,
    render_item_card,
    update_readme_rolling_top5,
    write_daily_archive,
    write_radar_static_site,
    write_rss_feeds,
)
from app.radar.schema import (
    UNDISCLOSED,
    EarlySignalMeta,
    RadarItem,
    RawSignal,
    SignalCategory,
    SignalMetrics,
    SignalUrls,
)
from app.radar.scoring import score_cluster
from app.radar.store import RadarStateStore, align_raw_signals
from app.radar.taxonomy import AccelerationTier, LifecycleStage, PrimaryPillar
from app.radar.verifier import downgrade_ungrounded_metrics, verify_radar_item
from scripts.community_triage import handle_issue_event
from scripts.retrospective_t30 import run_t30_retrospective


class _FailingCollector(BaseCollector):
    name = "failing_source"

    def collect(self) -> list[RawSignal]:
        raise RuntimeError("429 Too Many Requests")


class _EmptyCollector(BaseCollector):
    name = "empty_source"

    def collect(self) -> list[RawSignal]:
        return []


def test_vendoring_stripping_and_python_dsl_whitelist() -> None:
    stripped = strip_vendored_paths(
        ["third_party/llama.cpp/ggml.c", "vendor/cutlass/gemm.cu", "kernels/my_op.py", "csrc/fast.cu"]
    )
    assert stripped == ["kernels/my_op.py", "csrc/fast.cu"]

    # Vendoring fake MUST be blocked
    fake_sig = RawSignal(
        source="github_new",
        source_label="GitHub 新建仓库",
        title="fake-wrapper",
        summary="Fast wrapper around llama.cpp",
        raw_text="Calls third_party/llama.cpp",
        repo_url="https://github.com/noise/fake-wrapper",
        file_paths=["third_party/llama.cpp/llama.cpp", "README.md", "run.sh"],
        has_code=True,
    )
    dec_fake = evaluate_cluster_filter(align_raw_signals([fake_sig])[0])
    assert not dec_fake.passed
    assert "Vendoring" in dec_fake.reason

    # Python @triton.jit DSL MUST be whitelisted (not false-positive filtered)
    triton_sig = RawSignal(
        source="github_new",
        source_label="GitHub 新建仓库",
        title="triton-fp4-kv",
        summary="Pure Python Triton FP4 KV cache kernel",
        raw_text="Uses @triton.jit for fused FP4 attention",
        repo_url="https://github.com/good/triton-fp4-kv",
        file_paths=["triton_fp4/kernel.py", "README.md"],
        code_snippets=["@triton.jit\ndef fp4_attn_kernel(): pass"],
        has_code=True,
    )
    dec_triton = evaluate_cluster_filter(align_raw_signals([triton_sig])[0])
    assert dec_triton.passed
    assert dec_triton.has_substantial_low_level_code

    # Zombie fork MUST be blocked
    zombie_sig = RawSignal(
        source="github_fork",
        source_label="活跃 Fork",
        title="llama.cpp-cn-readme",
        summary="Translated README",
        raw_text="Updated README.md only",
        repo_url="https://github.com/noise/llama.cpp-cn",
        file_paths=["README.md", ".github/workflows/ci.yml", "LICENSE"],
        is_fork=True,
        has_code=True,
    )
    dec_zombie = evaluate_cluster_filter(align_raw_signals([zombie_sig])[0])
    assert not dec_zombie.passed
    assert "僵尸 Fork" in dec_zombie.reason


def test_bimodal_scoring_and_risk_penalties() -> None:
    # Paper-only mode requires >= 72
    paper_sig = RawSignal(
        source="arxiv",
        source_label="arXiv cs.AR",
        title="NVFP4 PD Disaggregation on GB10",
        summary="Joint NVFP4 and PD disaggregation on GB10.",
        raw_text=(
            "Evaluated on Llama-3.1-70B (Batch=8, 64k context, NVIDIA GB10): "
            "88.4 tok/s vs vLLM FP16 baseline, VRAM 30GB, KLD 0.005."
        ),
        paper_url="https://arxiv.org/abs/2612.11111",
        arxiv_id="2612.11111",
        has_code=False,
    )
    paper_score = score_cluster(align_raw_signals([paper_sig])[0], has_substantial_low_level_code=False)
    assert paper_score.mode == "paper_only"
    assert paper_score.threshold == 72.0
    assert paper_score.meets_threshold

    # Abnormal star spike penalty (-50 + manual review)
    spike_sig = RawSignal(
        source="github_new",
        source_label="GitHub 新建仓库",
        title="suspicious-10x-llm",
        summary="10x faster LLM engine",
        raw_text="10x faster than everything!",
        repo_url="https://github.com/spam/suspicious-10x-llm",
        stars=400,
        stars_delta_7d=400,
        stars_delta_24h=350,
        forks=0,
        issues_count=0,
        commits_7d=1,
        has_code=True,
    )
    spike_score = score_cluster(align_raw_signals([spike_sig])[0], has_substantial_low_level_code=False)
    assert spike_score.needs_manual_review
    assert spike_score.p_risk == 50.0
    assert not spike_score.meets_threshold


def test_deterministic_anti_hallucination_verifier() -> None:
    source_text = (
        "Table 2: On Llama-70B (BS=1, 128k ctx), ZeroKV achieves 42.5 tok/s decode "
        "and cuts peak VRAM from 48.0GB to 14.2GB."
    )
    item = RadarItem(
        id="radar-20261215-001",
        project_name="ZeroKV",
        lifecycle_stage=LifecycleStage.PROTOTYPE,
        license="Apache-2.0",
        urls=SignalUrls(repo="https://github.com/example/zerokv"),
        category=SignalCategory(
            primary=PrimaryPillar.RUNTIME_KERNEL,
            secondary="存储相关推理框架",
        ),
        target_hardware=["NVIDIA GB10"],
        acceleration_tier=AccelerationTier.SWEET_SPOT,
        core_architecture="通过自定义 GPUDirect Storage 零拷贝流水线实现 KV Cache 卸载。",
        metrics=SignalMetrics(
            test_context="Llama-70B, BS=1, 128k",
            throughput_latency="42.5 tok/s",
            memory_footprint="48.0GB -> 14.2GB",
            precision_delta="PPL +0.01 (hallucinated!)",
            baseline="vLLM FP16",
            verification_tier="论文/作者自报",
        ),
        early_signal=EarlySignalMeta(
            sources=["GitHub 新建仓库"],
            signal_score=85.0,
            captured_at="2026-12-15T10:00:00Z",
        ),
        _evidence_quotes=[source_text],
    )
    ver = verify_radar_item(item, source_text)
    assert not ver.ok
    assert "precision_delta" in ver.ungrounded_fields

    fixed = downgrade_ungrounded_metrics(item, ver)
    assert fixed.metrics.throughput_latency == "42.5 tok/s"
    assert fixed.metrics.precision_delta == UNDISCLOSED
    assert verify_radar_item(fixed, source_text).ok


def test_single_source_fault_isolation_and_arxiv_parser() -> None:
    signals, status = run_collectors_isolated([_FailingCollector(), _EmptyCollector()])
    assert signals == []
    assert status["failing_source"].startswith("failed:")
    assert status["empty_source"] == "ok (0)"

    sample_atom = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2612.01234v1</id>
        <title>ZeroKV: NVMe KV Cache Offload</title>
        <summary>Code at https://github.com/example/zerokv achieves 42.5 tok/s.</summary>
        <published>2026-12-15T00:00:00Z</published>
        <category term="cs.DC"/>
      </entry>
    </feed>"""
    parsed = ArxivCollector.parse_feed(sample_atom)
    assert len(parsed) == 1
    assert parsed[0].arxiv_id == "2612.01234"
    assert parsed[0].repo_url == "https://github.com/example/zerokv"


def test_end_to_end_pipeline_upgrade_quiet_day_readme_rss_and_email(tmp_path: Path) -> None:
    db_path = tmp_path / "radar_state.db"
    archive_dir = tmp_path / "archives"
    rss_dir = tmp_path / "rss"
    readme_path = tmp_path / "README.md"
    readme_path.write_text("# TOP5\n\n<!-- RADAR:TOP5:START -->\nold\n<!-- RADAR:TOP5:END -->\n", encoding="utf-8")

    settings = Settings(
        radar_db_path=db_path,
        radar_archive_dir=archive_dir,
        llm_api_key=None,
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_user="bot@example.com",
        smtp_password="secret",
        email_from="bot@example.com",
        email_to="user@example.com",
    )
    store = RadarStateStore(db_path)
    try:
        # Day 1: Mock full multi-source run
        d1 = date(2026, 12, 15)
        edition = run_daily_radar_pipeline(settings, store, edition_date=d1, mock=True)
        assert not edition.is_quiet_day
        assert len(edition.items) >= 5
        assert edition.filtered_out_count >= 2  # wrapper UI + vendoring fake filtered out

        # Cross-source alignment merged ZeroKV GitHub + Reddit into 1 item with Community-Verified
        zerokv = next(i for i in edition.items if "ZeroKV" in i.project_name)
        assert zerokv.lifecycle_stage == LifecycleStage.COMMUNITY_VERIFIED
        assert zerokv.urls.discussion is not None
        assert "42.5" in zerokv.metrics.throughput_latency
        assert "ZeroKV-NVMe-Engine" in render_item_card(zerokv)

        # Dual-layer rendering: README Rolling TOP 5 + daily archive + RSS + Email HTML
        rolling = store.rolling_top5_by_pillar(d1, days=7, limit_per_pillar=5)
        update_readme_rolling_top5(readme_path, rolling, d1.isoformat())
        readme_text = readme_path.read_text(encoding="utf-8")
        assert "近 7 日三大板块滚动 TOP 5" in readme_text
        assert "ZeroKV-NVMe-Engine" in readme_text

        md_path = write_daily_archive(archive_dir, edition)
        assert md_path.exists()
        feeds = write_rss_feeds(rss_dir, rolling, "https://example.com")
        assert len(feeds) == 4  # feed.xml + 3 pillar feeds

        html_body = render_daily_email_html(edition, rolling)
        assert "ZeroKV-NVMe-Engine" in html_body

        site_dir = tmp_path / "site"
        index_html = write_radar_static_site(
            site_dir, edition, rolling, base_url="https://seanliuxq.github.io/TOP5_hot_AI"
        )
        assert index_html.exists()
        assert (site_dir / "feed.xml").exists()
        assert (site_dir / "data" / "rolling-top5.json").exists()
        assert "ZeroKV-NVMe-Engine" in index_html.read_text(encoding="utf-8")

        # Verify SMTP email dispatch (mocked smtplib.SMTP)
        with patch("app.radar.notify.smtplib.SMTP") as mock_smtp:
            smtp_instance = MagicMock()
            mock_smtp.return_value.__enter__.return_value = smtp_instance
            status = send_email_digest(settings, edition, rolling)
            assert status == "sent (1 recipients)"
            smtp_instance.starttls.assert_called_once()
            smtp_instance.login.assert_called_once_with("bot@example.com", "secret")
            smtp_instance.send_message.assert_called_once()

        # Verify fault-isolated multi-channel dispatch
        with patch("app.radar.notify.smtplib.SMTP", side_effect=OSError("network down")):
            results = dispatch_notifications(settings, edition, rolling)
            assert results["email"].startswith("failed:")
            assert results["feishu"] == "skipped"

        # Day 2: Quiet day (empty collectors) -> Watchlist Briefing
        d2 = date(2026, 12, 16)
        quiet_ed = run_daily_radar_pipeline(
            settings, store, edition_date=d2, collectors=[_EmptyCollector()]
        )
        assert quiet_ed.is_quiet_day
        assert "观察池简报" in render_daily_archive(quiet_ed)

        # Milestone Upgrade State Machine: Paper-Only -> Community-Verified (+>=10)
        paper_row = store.find_entity("arxiv:2612.09981", arxiv_id="2612.09981")
        assert paper_row is not None
        should_pub, is_up, reason = store.evaluate_state_transition(
            paper_row, LifecycleStage.COMMUNITY_VERIFIED, float(paper_row["last_score"]) + 12.0
        )
        assert should_pub and is_up and "Signal Upgraded" in reason

        # Community HITL triage: [radar-submit] & [false-positive]
        submitted = handle_issue_event(
            store,
            action="submit",
            title="[radar-submit] New kernel",
            body="Check https://github.com/example/new-kernel",
            issue_number=42,
        )
        assert submitted == ["https://github.com/example/new-kernel"]
        assert len(store.consume_pending_submissions()) == 1

        blacklisted = handle_issue_event(
            store,
            action="false-positive",
            title="[false-positive] ZeroKV",
            body="https://github.com/example/zerokv-nvme",
            issue_number=43,
            readme_path=readme_path,
        )
        assert blacklisted == ["https://github.com/example/zerokv-nvme"]
        assert store.is_blacklisted("https://github.com/example/zerokv-nvme")
        assert "ZeroKV-NVMe-Engine" not in readme_path.read_text(encoding="utf-8")

        # T+30 Retrospective report
        t30_path = run_t30_retrospective(
            store, as_of=date(2027, 1, 20), output_dir=archive_dir / "retrospectives", dry_run=True
        )
        assert t30_path.exists()
        assert "T+30 复盘报表" in t30_path.read_text(encoding="utf-8")
    finally:
        store.close()


def test_radar_fastapi_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "api_radar.db"
    monkeypatch.setenv("RADAR_DB_PATH", str(db_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    store = RadarStateStore(settings.radar_db_path)
    try:
        run_daily_radar_pipeline(settings, store, edition_date=datetime.now(UTC).date(), mock=True)
    finally:
        store.close()

    app = create_app(restore_on_startup=False)
    with TestClient(app) as client:
        r1 = client.get("/api/v1/radar/latest")
        assert r1.status_code == 200
        payload = r1.json()
        assert len(payload["items"]) >= 5
        assert "_evidence_quotes" not in payload["items"][0]

        r2 = client.get("/api/v1/radar/rolling-top5")
        assert r2.status_code == 200
        assert len(r2.json()["pillars"]) == 3

        r3 = client.get("/api/v1/radar/feed.xml")
        assert r3.status_code == 200
        assert "<rss" in r3.text
    get_settings.cache_clear()


def test_github_models_token_reuse_and_429_deterministic_fallback(tmp_path: Path) -> None:
    from app.radar.llm import TwoStageLLMExtractor

    # 1. github_models reuses GITHUB_TOKEN when LLM_API_KEY is unset
    s_gh = Settings(
        radar_db_path=tmp_path / "gh.db",
        llm_provider="github_models",
        github_token="ghs_builtin_actions_token",
        llm_api_key=None,
    )
    assert s_gh.effective_llm_api_key == "ghs_builtin_actions_token"

    # 2. deterministic mode disables LLM even when GITHUB_TOKEN is present
    s_det = Settings(
        radar_db_path=tmp_path / "det.db",
        llm_provider="deterministic",
        github_token="ghs_builtin_actions_token",
        llm_api_key="sk-ignored",
    )
    assert s_det.effective_llm_api_key is None

    # 3. 429 rate-limit triggers circuit breaker and falls back to deterministic extraction
    store = RadarStateStore(tmp_path / "cb.db")
    try:
        extractor = TwoStageLLMExtractor(s_gh, store)
        assert extractor.enabled and extractor.is_free_github_models

        mock_resp = MagicMock()
        mock_resp.status_code = 429
        with patch("app.radar.llm.httpx.Client") as mock_client_cls:
            mock_client_cls.return_value.__enter__.return_value.post.return_value = mock_resp
            sig = RawSignal(
                source="github_new",
                source_label="GitHub 新建仓库",
                title="ZeroKV-Test",
                summary="NVMe KV cache engine",
                raw_text="Achieves 42.5 tok/s on Llama-70B.",
                repo_url="https://github.com/example/zerokv-test",
                has_code=True,
            )
            cluster = align_raw_signals([sig])[0]
            # Stage 1 gets 429 -> returns True (does not drop) and trips circuit breaker
            assert extractor.stage1_screen(cluster, sig.raw_text, date(2026, 12, 16)) is True
            assert not extractor.enabled
    finally:
        store.close()


def test_settings_ignores_empty_github_action_secret_strings(monkeypatch) -> None:
    monkeypatch.setenv("SMTP_PORT", "")
    monkeypatch.setenv("SMTP_USE_TLS", "")
    monkeypatch.setenv("SMTP_USE_SSL", "")
    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", "")
    s = Settings()
    assert s.smtp_port == 587
    assert s.smtp_use_tls is True
    assert s.smtp_use_ssl is False
    assert s.llm_daily_budget_usd == 0.50


