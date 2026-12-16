"""T+30 day retrospective evaluator: tracks 30-day Star growth multiples & upstream PR merge rates (PRD Phase 3)."""

from __future__ import annotations

import argparse
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.radar.store import RadarStateStore


def _fetch_github_stars(repo_url: str, token: str | None) -> int | None:
    if "github.com/" not in repo_url:
        return None
    slug = repo_url.split("github.com/", 1)[1].strip("/").removesuffix(".git")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "top5-hot-ai-infra-radar/1.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"https://api.github.com/repos/{slug}", headers=headers)
            resp.raise_for_status()
            return int(resp.json().get("stargazers_count") or 0)
    except Exception:
        return None


def _fetch_pr_merged(pr_url: str, token: str | None) -> bool | None:
    if "github.com/" not in pr_url or "/pull/" not in pr_url:
        return None
    rest = pr_url.split("github.com/", 1)[1].strip("/")
    parts = rest.split("/")
    if len(parts) < 4:
        return None
    owner, repo, _, number = parts[0], parts[1], parts[2], parts[3]
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "top5-hot-ai-infra-radar/1.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}", headers=headers)
            resp.raise_for_status()
            return bool(resp.json().get("merged"))
    except Exception:
        return None


def run_t30_retrospective(
    store: RadarStateStore,
    *,
    as_of: date,
    output_dir: Path,
    github_token: str | None = None,
    dry_run: bool = False,
) -> Path:
    due_rows = store.entities_due_for_t30(as_of)
    lines = [
        f"# AI Infra 早期黑马 T+30 复盘报表（{as_of.strftime('%Y-%m')}）",
        "",
        "| 项目 | 首次捕获日期 | 初始 Stars | T+30 Stars | 增长倍数 | 上游 PR 合并 |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
    ]
    checked = 0
    for row in due_rows:
        init_stars = int(row["initial_stars"] or 0)
        t30_stars = None if dry_run else (_fetch_github_stars(row["repo_url"], github_token) if row["repo_url"] else None)
        pr_merged = None if dry_run else (_fetch_pr_merged(row["pr_or_rfc_url"], github_token) if row["pr_or_rfc_url"] else None)
        if not dry_run:
            store.record_t30_outcome(row["entity_id"], t30_stars, pr_merged)
        checked += 1
        multiple = f"{t30_stars / max(init_stars, 1):.2f}x" if t30_stars is not None else "N/A"
        merged_str = "已合并" if pr_merged is True else ("未合并" if pr_merged is False else "N/A")
        lines.append(
            f"| {row['project_name']} | {row['first_seen_date']} | {init_stars} | {t30_stars if t30_stars is not None else 'N/A'} | {multiple} | {merged_str} |"
        )

    if checked == 0:
        lines.append("| _本月暂无满 30 天的待回溯项目_ | - | - | - | - | - |")

    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"{as_of.strftime('%Y-%m')}.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Run T+30 retrospective tracker.")
    parser.add_argument("--date", type=date.fromisoformat, default=datetime.now(UTC).date())
    parser.add_argument("--db-path", type=Path, default=settings.radar_db_path)
    parser.add_argument("--output-dir", type=Path, default=settings.radar_archive_dir / "retrospectives")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    store = RadarStateStore(args.db_path)
    try:
        path = run_t30_retrospective(
            store,
            as_of=args.date,
            output_dir=args.output_dir,
            github_token=settings.github_token,
            dry_run=args.dry_run,
        )
        print(f"Retrospective report written to {path}")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
