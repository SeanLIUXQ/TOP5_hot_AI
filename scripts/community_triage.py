"""Human-in-the-Loop community issue handler: [radar-submit] & [false-positive] (PRD Phase 3)."""

from __future__ import annotations

import argparse
import re
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.radar.render import update_readme_rolling_top5
from app.radar.store import RadarStateStore

URL_RE = re.compile(r"https?://[^\s)\]>\"']+")


def handle_issue_event(
    store: RadarStateStore,
    *,
    action: str,
    title: str,
    body: str,
    issue_number: int | None = None,
    author: str | None = None,
    readme_path: Path | None = None,
) -> list[str]:
    urls = URL_RE.findall(f"{title}\n{body}")
    processed: list[str] = []

    if action == "submit":
        for url in dict.fromkeys(urls):
            store.queue_community_submission(
                url=url, title=title, submitted_by=author, issue_number=issue_number
            )
            processed.append(url)
    elif action == "false-positive":
        targets = list(dict.fromkeys(urls)) or [title.strip()]
        for target in targets:
            store.add_blacklist(target, reason=f"issue #{issue_number} false-positive")
            processed.append(target)
        if readme_path is not None:
            today = datetime.now(UTC).date()
            rolling = store.rolling_top5_by_pillar(today, days=7, limit_per_pillar=5)
            update_readme_rolling_top5(readme_path, rolling, today.isoformat())
    return processed


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Process GitHub Issue community triage actions.")
    parser.add_argument("--action", choices=["submit", "false-positive"], required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", default="")
    parser.add_argument("--issue-number", type=int, default=None)
    parser.add_argument("--author", default="community")
    parser.add_argument("--db-path", type=Path, default=settings.radar_db_path)
    parser.add_argument("--readme", type=Path, default=Path("README.md"))
    args = parser.parse_args()

    store = RadarStateStore(args.db_path)
    try:
        items = handle_issue_event(
            store,
            action=args.action,
            title=args.title,
            body=args.body,
            issue_number=args.issue_number,
            author=args.author,
            readme_path=args.readme if args.action == "false-positive" else None,
        )
        print(f"Processed ({args.action}): {items}")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
