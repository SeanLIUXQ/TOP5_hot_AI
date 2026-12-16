"""Dual-layer rendering: PRD 4.3 Markdown cards, Rolling 7-Day TOP 5 README, daily archives, RSS, and HTML Email."""

from __future__ import annotations

import html
import json
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path

from app.radar.schema import DailyRadarEdition, RadarItem
from app.radar.taxonomy import PILLAR_SHORT_TITLES, PILLAR_SLUGS, PrimaryPillar

README_START_MARKER = "<!-- RADAR:TOP5:START -->"
README_END_MARKER = "<!-- RADAR:TOP5:END -->"


def _primary_link(item: RadarItem) -> str:
    return (
        item.urls.repo
        or item.urls.paper
        or item.urls.pr_or_rfc
        or item.urls.discussion
        or "#"
    )


def render_item_card(item: RadarItem) -> str:
    """Render single intelligence card matching PRD Section 4.3."""
    link = _primary_link(item)
    hw_badges = " ".join(f"`{h}`" for h in item.target_hardware)
    extra_links: list[str] = []
    if item.urls.paper and item.urls.paper != link:
        extra_links.append(f"[arXiv 论文]({item.urls.paper})")
    if item.urls.pr_or_rfc and item.urls.pr_or_rfc != link:
        extra_links.append(f"[上游 RFC/PR]({item.urls.pr_or_rfc})")
    if item.urls.discussion and item.urls.discussion != link:
        extra_links.append(f"[社区复现讨论]({item.urls.discussion})")
    assoc = f"；关联 {' 与 '.join(extra_links)}" if extra_links else ""

    stage_short = item.lifecycle_stage.value.split(" (")[0]
    pillar_short = item.category.primary.value.split("：")[-1]
    upgrade_badge = " `[Signal Upgraded]`" if "Signal Upgraded" in item.early_signal.update_reason else ""

    lines = [
        f"> **[{item.project_name}]({link})**{upgrade_badge} | 潜力分：**{item.early_signal.signal_score:.1f}** | 状态：`{stage_short}` | 协议：`{item.license}`  ",
        f"> * **所属板块**：{pillar_short} / {item.category.secondary}  ",
        f"> * **适配硬件**：{hw_badges} | **加速分级**：`{item.acceleration_tier.value}`  ",
        f"> * **核心原理**：{item.core_architecture}  ",
        f"> * **实测指标**（`{item.metrics.test_context}` 对比 `{item.metrics.baseline}` | **可信度：{item.metrics.verification_tier}**）：吞吐/延迟 `{item.metrics.throughput_latency}`，显存/内存 `{item.metrics.memory_footprint}`；精度变化 `{item.metrics.precision_delta}`。  ",
        f"> * **早期信号**：{' / '.join(item.early_signal.sources)}（7日增速：{item.early_signal.star_velocity_7d}）{assoc}。",
    ]
    return "\n".join(lines)


def render_daily_archive(edition: DailyRadarEdition) -> str:
    """Render daily Markdown archive: official Daily Radar Signal or quiet-day Watchlist Briefing."""
    lines: list[str] = []
    if edition.is_quiet_day:
        lines.append(f"# AI Infra 观察池简报（{edition.edition_date}）")
        lines.append("")
        lines.append(
            "> 今日全网无达到正式入库阈值（代码态 ≥ 65 / 纯论文态 ≥ 72）的硬核底层突破。坚持「宁缺毋滥」原则，以下仅列出处于观察区间的候选信号，不计入正式榜单。"
        )
        lines.append("")
        if not edition.watchlist:
            lines.append("- 今日暂无处于观察区间的候选信号。")
        else:
            for cand in edition.watchlist:
                link_part = f"[{cand.project_name}]({cand.primary_url})" if cand.primary_url else cand.project_name
                lines.append(
                    f"- **{link_part}** | 潜力分 `{cand.signal_score:.1f}` | `{cand.lifecycle_stage.value}` | {cand.reason}"
                )
                if cand.summary:
                    lines.append(f"  - {cand.summary}")
    else:
        lines.append(f"# AI Infra 每日增量嗅探快报（{edition.edition_date}）")
        lines.append("")
        lines.append(
            f"今日捕获 **{len(edition.items)}** 条达标早期信号（其中里程碑升级 **{len(edition.upgraded_ids)}** 条），已静态过滤噪音项目 {edition.filtered_out_count} 条。"
        )
        lines.append("")
        for item in edition.items:
            lines.append(render_item_card(item))
            lines.append("")

        if edition.watchlist:
            lines.append("## 观察池候选（未达正式阈值）")
            lines.append("")
            for cand in edition.watchlist[:5]:
                link_part = f"[{cand.project_name}]({cand.primary_url})" if cand.primary_url else cand.project_name
                lines.append(f"- **{link_part}**（`{cand.signal_score:.1f}`）— {cand.reason}")

    lines.append("")
    lines.append("---")
    src_summary = ", ".join(f"{k}: {v}" for k, v in edition.source_status.items())
    lines.append(f"_Generated at {edition.generated_at} | Sources: {src_summary} | LLM Cost: ${edition.llm_cost_usd:.4f}_")
    return "\n".join(lines).strip() + "\n"


def render_rolling_top5_section(
    rolling_top5: dict[PrimaryPillar, list[RadarItem]], edition_date: str
) -> str:
    """Render the Rolling 7-Day TOP 5 across the 3 Core Pillars for README.md."""
    lines = [
        f"## 近 7 日三大板块滚动 TOP 5（更新日期：{edition_date}）",
        "",
        "> 坚持「宁缺毋滥」机制：仅收录通过静态降噪、分模态潜力评分阈值与原文证据校验的早期 AI Infra 信号。",
        "",
    ]
    for pillar in PrimaryPillar:
        items = rolling_top5.get(pillar) or []
        lines.append(f"### {pillar.value}")
        lines.append("")
        if not items:
            lines.append("_近 7 日该板块暂无达到阈值的早期信号。_")
            lines.append("")
            continue
        for idx, item in enumerate(items, start=1):
            lines.append(f"#### #{idx} {item.project_name}")
            lines.append("")
            lines.append(render_item_card(item))
            lines.append("")
    return "\n".join(lines).strip()


def update_readme_rolling_top5(
    readme_path: Path,
    rolling_top5: dict[PrimaryPillar, list[RadarItem]],
    edition_date: str,
) -> None:
    """Inject or replace the Rolling 7-Day TOP 5 section between markers in README.md."""
    block = f"{README_START_MARKER}\n{render_rolling_top5_section(rolling_top5, edition_date)}\n{README_END_MARKER}"
    if readme_path.exists():
        content = readme_path.read_text(encoding="utf-8")
        if README_START_MARKER in content and README_END_MARKER in content:
            before = content.split(README_START_MARKER, 1)[0]
            after = content.split(README_END_MARKER, 1)[1]
            readme_path.write_text(f"{before}{block}{after}", encoding="utf-8")
            return
        readme_path.write_text(f"{content.rstrip()}\n\n{block}\n", encoding="utf-8")
    else:
        readme_path.write_text(f"# TOP5_hot_AI — AI Infra 早期技术嗅探雷达\n\n{block}\n", encoding="utf-8")


def write_daily_archive(archive_dir: Path, edition: DailyRadarEdition) -> Path:
    """Persist daily Markdown & public JSON archive to archives/YYYY-MM/YYYY-MM-DD.{md,json}."""
    month_dir = archive_dir / edition.edition_date[:7]
    month_dir.mkdir(parents=True, exist_ok=True)
    md_path = month_dir / f"{edition.edition_date}.md"
    json_path = month_dir / f"{edition.edition_date}.json"

    md_path.write_text(render_daily_archive(edition), encoding="utf-8")
    public_payload = edition.model_dump(mode="json")
    for item_dict in public_payload.get("items", []):
        item_dict.pop("_evidence_quotes", None)
        item_dict.pop("evidence_quotes", None)
    json_path.write_text(json.dumps(public_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return md_path


def build_rss_xml(items: list[RadarItem], *, title: str, link: str, description: str) -> str:
    """Build valid RSS 2.0 XML for all signals or a specific pillar."""
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = title
    ET.SubElement(channel, "link").text = link
    ET.SubElement(channel, "description").text = description
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(datetime.now(UTC))

    for item in items:
        entry = ET.SubElement(channel, "item")
        ET.SubElement(entry, "title").text = (
            f"[{item.early_signal.signal_score:.1f}] {item.project_name} ({item.category.secondary})"
        )
        ET.SubElement(entry, "link").text = _primary_link(item)
        ET.SubElement(entry, "guid", isPermaLink="false").text = item.id
        ET.SubElement(entry, "category").text = item.category.primary.value
        ET.SubElement(entry, "description").text = (
            f"{item.core_architecture} | 硬件: {', '.join(item.target_hardware)} | "
            f"加速分级: {item.acceleration_tier.value} | "
            f"吞吐/延迟: {item.metrics.throughput_latency} | 显存: {item.metrics.memory_footprint} | "
            f"精度: {item.metrics.precision_delta} ({item.metrics.verification_tier})"
        )
        try:
            pub_dt = datetime.fromisoformat(item.early_signal.captured_at.replace("Z", "+00:00"))
        except ValueError:
            pub_dt = datetime.now(UTC)
        ET.SubElement(entry, "pubDate").text = format_datetime(pub_dt)

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")


def write_rss_feeds(
    output_dir: Path,
    rolling_top5: dict[PrimaryPillar, list[RadarItem]],
    base_url: str,
) -> list[Path]:
    """Generate full feed.xml plus per-pillar RSS feeds."""
    output_dir.mkdir(parents=True, exist_ok=True)
    all_items = sorted(
        [item for items in rolling_top5.values() for item in items],
        key=lambda x: x.early_signal.signal_score,
        reverse=True,
    )
    written: list[Path] = []
    main_feed = output_dir / "feed.xml"
    main_feed.write_text(
        build_rss_xml(
            all_items,
            title="TOP5_hot_AI — AI Infra 早期技术嗅探雷达",
            link=base_url,
            description="专注 KV Cache/MoE 调度、开源推理引擎与底层算子栈、无损/有损分级模型加速的早期情报雷达。",
        ),
        encoding="utf-8",
    )
    written.append(main_feed)

    for pillar in PrimaryPillar:
        slug = PILLAR_SLUGS[pillar]
        p_path = output_dir / f"feed-{slug}.xml"
        p_path.write_text(
            build_rss_xml(
                rolling_top5.get(pillar) or [],
                title=f"TOP5_hot_AI — {PILLAR_SHORT_TITLES[pillar]}",
                link=base_url,
                description=pillar.value,
            ),
            encoding="utf-8",
        )
        written.append(p_path)
    return written


def render_daily_email_html(
    edition: DailyRadarEdition,
    rolling_top5: dict[PrimaryPillar, list[RadarItem]],
) -> str:
    """Render clean, responsive HTML email body for SMTP daily digest."""
    esc = html.escape
    header_title = (
        f"AI Infra 观察池简报 ({edition.edition_date})"
        if edition.is_quiet_day
        else f"AI Infra 每日增量嗅探快报 ({edition.edition_date})"
    )

    cards_html: list[str] = []
    if edition.is_quiet_day:
        cards_html.append(
            "<p style='color:#475569;font-size:14px;'>今日全网无达到正式入库阈值（代码态 ≥ 65 / 纯论文态 ≥ 72）的硬核突破，以下为观察池候选：</p>"
        )
        if edition.watchlist:
            items_li = "".join(
                f"<li style='margin-bottom:8px;'><a href='{esc(c.primary_url)}' style='color:#0f172a;font-weight:600;'>{esc(c.project_name)}</a> "
                f"<code>{c.signal_score:.1f}</code> — {esc(c.reason)}</li>"
                for c in edition.watchlist
            )
            cards_html.append(f"<ul style='padding-left:20px;'>{items_li}</ul>")
        else:
            cards_html.append("<p>今日暂无观察池候选。</p>")
    else:
        for item in edition.items:
            link = esc(_primary_link(item))
            hw = " ".join(
                f"<span style='background:#e2e8f0;color:#0f172a;padding:2px 6px;border-radius:4px;font-size:12px;margin-right:4px;'>{esc(h)}</span>"
                for h in item.target_hardware
            )
            cards_html.append(
                f"""
                <div style="border:1px solid #cbd5e1;border-left:4px solid #2563eb;border-radius:6px;padding:14px;margin-bottom:14px;background:#ffffff;">
                  <div style="font-size:16px;font-weight:700;margin-bottom:6px;">
                    <a href="{link}" style="color:#1d4ed8;text-decoration:none;">{esc(item.project_name)}</a>
                    <span style="float:right;background:#1e293b;color:#f8fafc;padding:2px 8px;border-radius:12px;font-size:12px;">潜力分 {item.early_signal.signal_score:.1f}</span>
                  </div>
                  <div style="font-size:12px;color:#475569;margin-bottom:8px;">
                    {esc(item.category.primary.value)} / <b>{esc(item.category.secondary)}</b> · {esc(item.lifecycle_stage.value)} · {esc(item.license)} · 分级：<b>{esc(item.acceleration_tier.value)}</b>
                  </div>
                  <div style="margin-bottom:8px;">{hw}</div>
                  <p style="font-size:13px;color:#1e293b;margin:0 0 8px 0;line-height:1.5;">{esc(item.core_architecture)}</p>
                  <div style="background:#f8fafc;border-radius:4px;padding:8px 10px;font-size:12px;color:#334155;">
                    <b>实测指标</b>（{esc(item.metrics.verification_tier)} | {esc(item.metrics.test_context)} vs {esc(item.metrics.baseline)}）<br>
                    吞吐/延迟：<code>{esc(item.metrics.throughput_latency)}</code> · 显存：<code>{esc(item.metrics.memory_footprint)}</code> · 精度：<code>{esc(item.metrics.precision_delta)}</code>
                  </div>
                </div>
                """
            )

    top5_summary = []
    for pillar in PrimaryPillar:
        p_items = rolling_top5.get(pillar) or []
        if not p_items:
            continue
        li = "".join(
            f"<li><a href='{esc(_primary_link(it))}' style='color:#1d4ed8;'>{esc(it.project_name)}</a> ({it.early_signal.signal_score:.1f})</li>"
            for it in p_items[:3]
        )
        top5_summary.append(f"<h4 style='margin:10px 0 4px 0;font-size:13px;color:#0f172a;'>{esc(PILLAR_SHORT_TITLES[pillar])}</h4><ol style='margin:0;padding-left:20px;font-size:12px;'>{li}</ol>")

    return f"""<!doctype html>
<html>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:#f1f5f9;padding:20px;color:#0f172a;">
  <div style="max-width:720px;margin:0 auto;background:#ffffff;border-radius:8px;padding:22px;border:1px solid #e2e8f0;">
    <h2 style="margin:0 0 4px 0;color:#0f172a;">{esc(header_title)}</h2>
    <p style="margin:0 0 16px 0;font-size:12px;color:#64748b;">TOP5_hot_AI · AI Infra 早期技术嗅探雷达 v1.1 · LLM 成本 ${edition.llm_cost_usd:.4f}</p>
    {''.join(cards_html)}
    <hr style="border:none;border-top:1px solid #e2e8f0;margin:18px 0;">
    <h3 style="margin:0 0 8px 0;font-size:14px;color:#0f172a;">近 7 日滚动 TOP 榜速览</h3>
    {''.join(top5_summary) or '<p style="font-size:12px;color:#64748b;">暂无滚动榜单记录。</p>'}
  </div>
</body>
</html>"""
