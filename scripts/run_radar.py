"""CLI entry point for the AI Infra Early-Signal Intelligence Radar (PRD v1.1)."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from app.core.config import get_settings
from app.radar.notify import dispatch_notifications
from app.radar.pipeline import run_daily_radar_pipeline
from app.radar.render import (
    update_readme_rolling_top5,
    write_daily_archive,
    write_radar_static_site,
    write_rss_feeds,
)
from app.radar.store import RadarStateStore


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Run the AI Infra Early-Signal Intelligence Radar daily pipeline."
    )
    parser.add_argument("--mock", action="store_true", help="Run with built-in mock multi-source signals.")
    parser.add_argument("--date", type=date.fromisoformat, default=None, help="Edition date (YYYY-MM-DD).")
    parser.add_argument("--db-path", type=Path, default=settings.radar_db_path, help="SQLite state DB path.")
    parser.add_argument("--archive-dir", type=Path, default=settings.radar_archive_dir, help="Markdown archive dir.")
    parser.add_argument("--rss-dir", type=Path, default=Path("public-data/rss"), help="RSS feed output dir.")
    parser.add_argument("--site-dir", type=Path, default=None, help="Optional static GitHub Pages output dir.")
    parser.add_argument("--readme", type=Path, default=Path("README.md"), help="README.md path to update.")
    parser.add_argument("--update-readme", action="store_true", help="Update Rolling 7-Day TOP 5 in README.md.")
    parser.add_argument("--notify", action="store_true", help="Dispatch daily digest via Email & Webhooks.")
    args = parser.parse_args()

    store = RadarStateStore(args.db_path)
    try:
        edition = run_daily_radar_pipeline(
            settings,
            store,
            edition_date=args.date,
            mock=args.mock,
        )
        as_of = date.fromisoformat(edition.edition_date)
        rolling_top5 = store.rolling_top5_by_pillar(as_of, days=7, limit_per_pillar=5)

        archive_path = write_daily_archive(args.archive_dir, edition)
        rss_paths = write_rss_feeds(args.rss_dir, rolling_top5, settings.public_base_url)

        if args.site_dir is not None:
            write_radar_static_site(
                args.site_dir, edition, rolling_top5, base_url=settings.public_base_url
            )

        if args.update_readme:
            update_readme_rolling_top5(args.readme, rolling_top5, edition.edition_date)

        notify_status: dict[str, str] = {}
        if args.notify:
            notify_status = dispatch_notifications(settings, edition, rolling_top5)

        print(f"Edition: {edition.edition_date} | Quiet day: {edition.is_quiet_day}")
        print(f"Published: {len(edition.items)} | Upgraded: {len(edition.upgraded_ids)} | Watchlist: {len(edition.watchlist)} | Filtered: {edition.filtered_out_count}")
        print(f"LLM Cost: ${edition.llm_cost_usd:.4f} | Archive: {archive_path} | RSS: {len(rss_paths)} files")
        if notify_status:
            print(f"Notifications: {notify_status}")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
