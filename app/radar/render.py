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


def _render_web_card(item: RadarItem, pillar_slug: str) -> str:
    esc = html.escape
    link = esc(_primary_link(item))
    stage_short = esc(item.lifecycle_stage.value.split(" (")[0])
    hw_html = "".join(f'<span class="chip">{esc(h)}</span>' for h in item.target_hardware)

    links: list[str] = []
    if item.urls.repo:
        links.append(f'<a href="{esc(item.urls.repo)}" target="_blank" rel="noopener">Repo</a>')
    if item.urls.paper:
        links.append(f'<a href="{esc(item.urls.paper)}" target="_blank" rel="noopener">arXiv</a>')
    if item.urls.pr_or_rfc:
        links.append(f'<a href="{esc(item.urls.pr_or_rfc)}" target="_blank" rel="noopener">RFC/PR</a>')
    if item.urls.discussion:
        links.append(f'<a href="{esc(item.urls.discussion)}" target="_blank" rel="noopener">实测讨论</a>')

    upgrade_html = (
        '<span class="pill pill-upgrade">Upgraded</span>'
        if "Signal Upgraded" in item.early_signal.update_reason
        else ""
    )

    return f"""
    <article class="card" data-pillar="{esc(pillar_slug)}">
      <div class="card-head">
        <div class="card-title-row">
          <a class="card-title" href="{link}" target="_blank" rel="noopener">{esc(item.project_name)}</a>
          {upgrade_html}
        </div>
        <div class="score">{item.early_signal.signal_score:.1f}</div>
      </div>
      <div class="meta-row">
        <span class="pill pill-sub">{esc(item.category.secondary)}</span>
        <span class="pill">{stage_short}</span>
        <span class="pill pill-tier">{esc(item.acceleration_tier.value)}</span>
        <span class="pill">{esc(item.license)}</span>
      </div>
      <div class="chips">{hw_html}</div>
      <p class="arch">{esc(item.core_architecture)}</p>
      <div class="metrics">
        <div><span class="mk">吞吐 / 延迟</span><span class="mv">{esc(item.metrics.throughput_latency)}</span></div>
        <div><span class="mk">显存 / 内存</span><span class="mv">{esc(item.metrics.memory_footprint)}</span></div>
        <div><span class="mk">精度变化</span><span class="mv">{esc(item.metrics.precision_delta)}</span></div>
        <div><span class="mk">基线 · {esc(item.metrics.verification_tier)}</span><span class="mv">{esc(item.metrics.test_context)} vs {esc(item.metrics.baseline)}</span></div>
      </div>
      <div class="card-foot">
        <span class="sources">{esc(' · '.join(item.early_signal.sources))} · {esc(item.early_signal.star_velocity_7d)}</span>
        <span class="links">{' '.join(links)}</span>
      </div>
    </article>"""


def render_radar_site_html(
    edition: DailyRadarEdition,
    rolling_top5: dict[PrimaryPillar, list[RadarItem]],
    *,
    repo_url: str = "https://github.com/SeanLIUXQ/TOP5_hot_AI",
) -> str:
    """Render standalone static GitHub Pages web dashboard for AI Infra Radar v1.1."""
    esc = html.escape
    sections_html: list[str] = []

    for pillar in PrimaryPillar:
        slug = PILLAR_SLUGS[pillar]
        items = rolling_top5.get(pillar) or []
        cards = "".join(_render_web_card(it, slug) for it in items)
        body = cards if cards else '<div class="empty">近 7 日暂无达到阈值的早期信号</div>'
        sections_html.append(
            f"""
            <section class="pillar-section" data-pillar="{esc(slug)}">
              <div class="section-head">
                <h2>{esc(pillar.value)}</h2>
                <span class="count">{len(items)} / 5</span>
              </div>
              <div class="grid">{body}</div>
            </section>"""
        )

    watch_items = "".join(
        f'<li><a href="{esc(c.primary_url)}" target="_blank" rel="noopener">{esc(c.project_name)}</a> '
        f'<span class="pill">{c.signal_score:.1f}</span> <span class="muted">{esc(c.reason)}</span></li>'
        for c in edition.watchlist
    )
    daily_badge = (
        f"空窗观察日 · 观察池 {len(edition.watchlist)}"
        if edition.is_quiet_day
        else f"今日新增 {len(edition.items)} · 升级 {len(edition.upgraded_ids)}"
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>TOP5_hot_AI — AI Infra 早期技术嗅探雷达</title>
  <link rel="alternate" type="application/rss+xml" title="TOP5_hot_AI RSS" href="./feed.xml">
  <style>
    :root {{ --bg:#0b1020; --surface:#12192d; --card:#172038; --border:#243152; --text:#e6edf7; --muted:#8ea0c0; --accent:#3b82f6; --accent2:#10b981; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--text); line-height:1.55; }}
    a {{ color:#7db4ff; text-decoration:none; }} a:hover {{ text-decoration:underline; }}
    .wrap {{ max-width:1180px; margin:0 auto; padding:24px 20px 56px; }}
    header {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:14px; padding-bottom:18px; border-bottom:1px solid var(--border); }}
    .brand {{ display:flex; align-items:center; gap:10px; }}
    .logo {{ background:linear-gradient(135deg,#2563eb,#06b6d4); color:#fff; font-weight:800; font-size:13px; padding:6px 10px; border-radius:8px; letter-spacing:.04em; }}
    h1 {{ margin:0; font-size:20px; font-weight:700; }}
    .top-links {{ display:flex; flex-wrap:wrap; align-items:center; gap:10px; font-size:13px; }}
    .top-links a {{ background:var(--surface); border:1px solid var(--border); padding:6px 12px; border-radius:8px; color:var(--text); }}
    .bar {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; margin:18px 0 22px; }}
    .tabs {{ display:flex; flex-wrap:wrap; gap:8px; }}
    .tab {{ background:var(--surface); border:1px solid var(--border); color:var(--muted); padding:7px 14px; border-radius:999px; font-size:13px; cursor:pointer; }}
    .tab.active {{ background:var(--accent); border-color:var(--accent); color:#fff; font-weight:600; }}
    .status {{ font-size:12px; color:var(--muted); display:flex; gap:10px; align-items:center; }}
    .pillar-section {{ margin-bottom:30px; }}
    .section-head {{ display:flex; align-items:center; justify-content:space-between; margin-bottom:12px; }}
    .section-head h2 {{ margin:0; font-size:16px; color:#f1f5f9; }}
    .count {{ font-size:12px; color:var(--muted); background:var(--surface); padding:3px 10px; border-radius:999px; border:1px solid var(--border); }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(520px,1fr)); gap:14px; }}
    @media (max-width:600px) {{ .grid {{ grid-template-columns:1fr; }} }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px; display:flex; flex-direction:column; gap:10px; }}
    .card-head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; }}
    .card-title-row {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
    .card-title {{ font-size:16px; font-weight:700; color:#fff; }}
    .score {{ background:linear-gradient(135deg,#1d4ed8,#0284c7); color:#fff; font-weight:700; font-size:13px; padding:4px 10px; border-radius:999px; white-space:nowrap; }}
    .meta-row,.chips {{ display:flex; flex-wrap:wrap; gap:6px; }}
    .pill {{ font-size:11px; padding:2px 8px; border-radius:6px; background:var(--surface); border:1px solid var(--border); color:#cbd5e1; }}
    .pill-sub {{ border-color:#334155; color:#93c5fd; }}
    .pill-tier {{ border-color:#065f46; color:#6ee7b7; }}
    .pill-upgrade {{ background:#7c2d12; border-color:#ea580c; color:#fed7aa; }}
    .chip {{ font-size:11px; padding:2px 8px; border-radius:4px; background:#1e293b; color:#e2e8f0; }}
    .arch {{ margin:0; font-size:13px; color:#cbd5e1; }}
    .metrics {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; background:var(--surface); border:1px solid var(--border); border-radius:8px; padding:10px; font-size:12px; }}
    .mk {{ display:block; color:var(--muted); font-size:11px; margin-bottom:2px; }}
    .mv {{ color:#f8fafc; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; word-break:break-word; }}
    .card-foot {{ display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; font-size:12px; color:var(--muted); padding-top:6px; border-top:1px solid rgba(36,49,82,.6); }}
    .links {{ display:flex; gap:10px; }}
    .empty {{ background:var(--surface); border:1px dashed var(--border); border-radius:10px; padding:18px; color:var(--muted); font-size:13px; }}
    .watchlist {{ background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:16px; margin-top:24px; }}
    .watchlist h3 {{ margin:0 0 10px 0; font-size:14px; }}
    .watchlist ul {{ margin:0; padding-left:18px; font-size:13px; }}
    .watchlist li {{ margin-bottom:6px; }}
    .muted {{ color:var(--muted); }}
    .hidden {{ display:none !important; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div class="brand">
        <span class="logo">RADAR v1.1</span>
        <h1>TOP5_hot_AI · AI Infra 早期技术嗅探雷达</h1>
      </div>
      <nav class="top-links">
        <a href="./feed.xml">RSS</a>
        <a href="./data/rolling-top5.json">JSON API</a>
        <a href="{esc(repo_url)}/tree/main/archives" target="_blank" rel="noopener">历史归档</a>
        <a href="{esc(repo_url)}" target="_blank" rel="noopener">GitHub</a>
      </nav>
    </header>

    <div class="bar">
      <div class="tabs" role="tablist">
        <button class="tab active" data-filter="all">全部板块</button>
        <button class="tab" data-filter="kv-moe">KV Cache &amp; MoE</button>
        <button class="tab" data-filter="runtime-kernel">推理框架 &amp; 算子栈</button>
        <button class="tab" data-filter="acceleration">模型加速方法</button>
      </div>
      <div class="status">
        <span>更新：{esc(edition.edition_date)}</span>
        <span>·</span>
        <span>{esc(daily_badge)}</span>
      </div>
    </div>

    {''.join(sections_html)}

    {f'<section class="watchlist"><h3>观察池候选（未达正式入库阈值）</h3><ul>{watch_items}</ul></section>' if watch_items else ''}
  </div>
  <script>
    document.querySelectorAll('.tab').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const f = btn.dataset.filter;
        document.querySelectorAll('.pillar-section').forEach(sec => {{
          sec.classList.toggle('hidden', f !== 'all' && sec.dataset.pillar !== f);
        }});
      }});
    }});
  </script>
</body>
</html>"""


def write_radar_static_site(
    site_dir: Path,
    edition: DailyRadarEdition,
    rolling_top5: dict[PrimaryPillar, list[RadarItem]],
    *,
    base_url: str,
) -> Path:
    """Write complete static GitHub Pages site (index.html, RSS feeds, and JSON data)."""
    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / ".nojekyll").write_text("", encoding="utf-8")

    index_path = site_dir / "index.html"
    index_path.write_text(render_radar_site_html(edition, rolling_top5), encoding="utf-8")

    # Write RSS feeds at site root (feed.xml) and site/rss/
    rss_dir = site_dir / "rss"
    write_rss_feeds(rss_dir, rolling_top5, base_url)
    (site_dir / "feed.xml").write_text((rss_dir / "feed.xml").read_text(encoding="utf-8"), encoding="utf-8")

    # Write public JSON APIs (stripping internal _evidence_quotes)
    data_dir = site_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    latest_payload = edition.model_dump(mode="json")
    for item_dict in latest_payload.get("items", []):
        item_dict.pop("_evidence_quotes", None)
        item_dict.pop("evidence_quotes", None)
    (data_dir / "latest.json").write_text(
        json.dumps(latest_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    rolling_payload = {
        "as_of": edition.edition_date,
        "pillars": {
            pillar.value: [item.to_public_dict() for item in items]
            for pillar, items in rolling_top5.items()
        },
    }
    (data_dir / "rolling-top5.json").write_text(
        json.dumps(rolling_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return index_path
