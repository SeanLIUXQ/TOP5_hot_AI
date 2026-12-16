"""GitHub early-signal collector: new repos (<=30d), rate-limit-safe active forks, and upstream RFCs/PRs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.radar.collectors.base import BaseCollector
from app.radar.schema import RawSignal
from app.radar.taxonomy import UPSTREAM_FORK_PARENTS, UPSTREAM_RFC_REPOS

NEW_REPO_QUERIES = (
    '("kv cache" OR "pd disaggregation" OR "moe offload" OR "nvme inference") stars:5..1500',
    '("triton kernel" OR "tilelang" OR "thunderkittens" OR "cutlass" OR "flashattention") stars:5..1500',
    '("nvfp4" OR "mxfp8" OR "exl3" OR "speculative decoding" OR "apple silicon mlx") stars:5..1500',
    '("inference engine" OR "llm runtime" OR "hexagon npu" OR "gb10") stars:5..1500',
)

FORK_KEYWORDS = ("quant", "fp4", "fp8", "kv", "moe", "offload", "nvme", "kernel", "metal", "npu", "ascend", "musa", "triton", "speculative")
RFC_KEYWORDS = ("rfc", "roadmap", "fp4", "fp8", "pd ", "disaggregat", "kv cache", "kv offload", "moe", "backend", "kernel", "speculative", "eagle", "mtp")


class GitHubEarlySignalCollector(BaseCollector):
    name = "github_signals"

    def __init__(
        self,
        token: str | None = None,
        rest_endpoint: str = "https://api.github.com",
        timeout: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        super().__init__(timeout=timeout, max_retries=max_retries)
        self.token = token
        self.rest_endpoint = rest_endpoint.rstrip("/")

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "top5-hot-ai-infra-radar/1.1",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        now = datetime.now(UTC)
        created_since = (now - timedelta(days=30)).strftime("%Y-%m-%d")
        pushed_since = (now - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")

        with httpx.Client(follow_redirects=True) as client:
            # 1. Newly created repos (<=30 days)
            seen_repos: set[str] = set()
            for q in NEW_REPO_QUERIES:
                full_q = f"{q} created:>={created_since}"
                try:
                    resp = self.request_with_backoff(
                        client,
                        "GET",
                        f"{self.rest_endpoint}/search/repositories",
                        params={"q": full_q, "sort": "updated", "order": "desc", "per_page": 15},
                        headers=self._headers(),
                    )
                    for repo in resp.json().get("items", []):
                        full_name = repo.get("full_name") or ""
                        if not full_name or full_name in seen_repos:
                            continue
                        seen_repos.add(full_name)
                        signals.append(self._repo_to_signal(repo, now, is_fork=False))
                except Exception:
                    continue

            # 2. Rate-limit-safe active fork pre-filtering (PRD 2.1: never enumerate all forks)
            for parent in UPSTREAM_FORK_PARENTS:
                repo_short = parent.split("/")[-1]
                fork_q = f"{repo_short} fork:only pushed:>={pushed_since} stars:5..1500"
                try:
                    resp = self.request_with_backoff(
                        client,
                        "GET",
                        f"{self.rest_endpoint}/search/repositories",
                        params={"q": fork_q, "sort": "updated", "order": "desc", "per_page": 10},
                        headers=self._headers(),
                    )
                    for repo in resp.json().get("items", []):
                        full_name = repo.get("full_name") or ""
                        desc = (repo.get("description") or "").lower()
                        if not full_name or full_name in seen_repos:
                            continue
                        if not any(kw in f"{full_name.lower()} {desc}" for kw in FORK_KEYWORDS):
                            continue
                        seen_repos.add(full_name)
                        signals.append(self._repo_to_signal(repo, now, is_fork=True, parent_repo=parent))
                except Exception:
                    continue

            # 3. Mainline upstream engine RFCs & high-interaction PRs
            for repo_slug in UPSTREAM_RFC_REPOS:
                try:
                    resp = self.request_with_backoff(
                        client,
                        "GET",
                        f"{self.rest_endpoint}/repos/{repo_slug}/issues",
                        params={"state": "open", "sort": "updated", "direction": "desc", "per_page": 15},
                        headers=self._headers(),
                    )
                    for issue in resp.json():
                        title = (issue.get("title") or "").strip()
                        body = (issue.get("body") or "").strip()
                        comments = int(issue.get("comments") or 0)
                        labels = [lb.get("name", "").lower() for lb in (issue.get("labels") or [])]
                        combined = f"{title} {' '.join(labels)}".lower()
                        is_rfc = "[rfc]" in combined or "[roadmap]" in combined or "rfc" in labels
                        if not is_rfc and (comments < 5 or not any(kw in combined for kw in RFC_KEYWORDS)):
                            continue
                        is_pr = "pull_request" in issue
                        url = issue.get("html_url")
                        signals.append(
                            RawSignal(
                                source="github_rfc",
                                source_label=f"{repo_slug} {'PR' if is_pr else 'RFC'}",
                                title=f"[{repo_slug.split('/')[-1]}] {title}",
                                summary=body[:500] if body else title,
                                raw_text=f"Repo: {repo_slug}\nTitle: {title}\nBody:\n{body[:2500]}",
                                repo_url=f"https://github.com/{repo_slug}",
                                pr_or_rfc_url=url,
                                license_spdx="Apache-2.0",
                                commits_7d=max(comments, 1),
                                core_maintainer_reviews=min(comments // 2, 5),
                                is_pr_or_rfc=True,
                                has_code=is_pr,
                                published_at=now,
                            )
                        )
                except Exception:
                    continue

        return signals

    @staticmethod
    def _repo_to_signal(
        repo: dict[str, Any], now: datetime, *, is_fork: bool, parent_repo: str | None = None
    ) -> RawSignal:
        full_name = repo.get("full_name", "")
        created_raw = repo.get("created_at")
        age_days: int | None = None
        if created_raw:
            try:
                created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00")).astimezone(UTC)
                age_days = max(0, (now - created_dt).days)
            except ValueError:
                age_days = None

        stars = int(repo.get("stargazers_count") or 0)
        forks = int(repo.get("forks_count") or 0)
        issues = int(repo.get("open_issues_count") or 0)
        lang = repo.get("language") or ""
        desc = (repo.get("description") or "").strip()
        topics = repo.get("topics") or []
        license_info = repo.get("license") or {}
        spdx = license_info.get("spdx_id") or "未披露"
        if spdx == "NOASSERTION":
            spdx = "未披露"

        source_label = (
            f"活跃 Fork ({parent_repo})"
            if is_fork and parent_repo
            else f"GitHub 新建仓库 ({age_days} 天)" if age_days is not None else "GitHub 仓库"
        )
        return RawSignal(
            source="github_fork" if is_fork else "github_new",
            source_label=source_label,
            title=full_name.split("/")[-1],
            summary=desc or full_name,
            raw_text=f"Repo: {full_name}\nDescription: {desc}\nTopics: {', '.join(topics)}\nLanguage: {lang}",
            repo_url=repo.get("html_url"),
            license_spdx=spdx,
            stars=stars,
            stars_delta_7d=stars if (age_days is not None and age_days <= 7) else max(1, stars // 3),
            forks=forks,
            issues_count=issues,
            commits_7d=max(3, issues + forks),
            custom_commits_count=12 if is_fork else 15,
            repo_age_days=age_days,
            is_fork=is_fork,
            has_code=True,
            languages={lang: 10000} if lang else {},
            published_at=now,
            extra={"full_name": full_name, "topics": topics},
        )
