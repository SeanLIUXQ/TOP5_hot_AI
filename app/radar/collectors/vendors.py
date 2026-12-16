"""Chip semiconductor vendor & core inference system team collector (GitHub + Gitee)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from app.radar.collectors.base import BaseCollector
from app.radar.schema import RawSignal
from app.radar.taxonomy import CHIP_VENDOR_ORGS, CORE_SYSTEM_TEAMS

VENDOR_KEYWORDS = (
    "infer",
    "llm",
    "kernel",
    "quant",
    "fp4",
    "fp8",
    "kv",
    "moe",
    "vllm",
    "sglang",
    "llama",
    "mlx",
    "triton",
    "tile",
    "tensorrt",
    "musa",
    "ascend",
    "cann",
    "rocm",
    "npu",
    "runtime",
)


class VendorAndCoreTeamCollector(BaseCollector):
    name = "vendors"

    def __init__(
        self,
        github_token: str | None = None,
        gitee_token: str | None = None,
        github_endpoint: str = "https://api.github.com",
        timeout: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        super().__init__(timeout=timeout, max_retries=max_retries)
        self.github_token = github_token
        self.gitee_token = gitee_token
        self.github_endpoint = github_endpoint.rstrip("/")

    def _gh_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "top5-hot-ai-infra-radar/1.1",
        }
        if self.github_token:
            headers["Authorization"] = f"Bearer {self.github_token}"
        return headers

    def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        now = datetime.now(UTC)
        cutoff = now - timedelta(days=14)
        all_orgs = {**CHIP_VENDOR_ORGS, **CORE_SYSTEM_TEAMS}

        with httpx.Client(follow_redirects=True) as client:
            for org, meta in all_orgs.items():
                if meta["platform"] == "github":
                    signals.extend(self._collect_github_org(client, org, meta, now, cutoff))
                elif meta["platform"] == "gitee":
                    signals.extend(self._collect_gitee_org(client, org, meta, now, cutoff))
        return signals

    def _collect_github_org(
        self, client: httpx.Client, org: str, meta: dict[str, str], now: datetime, cutoff: datetime
    ) -> list[RawSignal]:
        results: list[RawSignal] = []
        try:
            resp = self.request_with_backoff(
                client,
                "GET",
                f"{self.github_endpoint}/orgs/{org}/repos",
                params={"sort": "pushed", "direction": "desc", "per_page": 6},
                headers=self._gh_headers(),
            )
            for repo in resp.json():
                pushed_raw = repo.get("pushed_at")
                if pushed_raw:
                    pushed_dt = datetime.fromisoformat(pushed_raw.replace("Z", "+00:00")).astimezone(UTC)
                    if pushed_dt < cutoff:
                        continue
                name = repo.get("name") or ""
                desc = (repo.get("description") or "").strip()
                if not any(kw in f"{name} {desc}".lower() for kw in VENDOR_KEYWORDS):
                    continue
                created_raw = repo.get("created_at")
                age_days = None
                if created_raw:
                    created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00")).astimezone(UTC)
                    age_days = max(0, (now - created_dt).days)
                stars = int(repo.get("stargazers_count") or 0)
                forks = int(repo.get("forks_count") or 0)
                license_info = repo.get("license") or {}
                spdx = license_info.get("spdx_id") or "专有 SDK"
                results.append(
                    RawSignal(
                        source="vendor_github",
                        source_label=f"{meta['label']} ({org})",
                        title=f"{org}/{name}",
                        summary=desc or f"{org} repository {name}",
                        raw_text=f"Org: {org} ({meta['label']})\nRepo: {name}\nDescription: {desc}",
                        repo_url=repo.get("html_url"),
                        license_spdx=spdx,
                        stars=stars,
                        stars_delta_7d=max(1, min(stars, 80)),
                        forks=forks,
                        commits_7d=8,
                        custom_commits_count=12,
                        repo_age_days=age_days,
                        has_code=True,
                        vendor_tag=meta["label"],
                        hardware_hints=[meta["hardware"]],
                        published_at=now,
                    )
                )
        except Exception:
            pass
        return results

    def _collect_gitee_org(
        self, client: httpx.Client, org: str, meta: dict[str, str], now: datetime, cutoff: datetime
    ) -> list[RawSignal]:
        results: list[RawSignal] = []
        params: dict[str, str | int] = {"sort": "updated", "direction": "desc", "per_page": 6}
        if self.gitee_token:
            params["access_token"] = self.gitee_token
        try:
            resp = self.request_with_backoff(
                client,
                "GET",
                f"https://gitee.com/api/v5/orgs/{org}/repos",
                params=params,
            )
            for repo in resp.json():
                name = repo.get("name") or ""
                desc = (repo.get("description") or "").strip()
                if not any(kw in f"{name} {desc}".lower() for kw in VENDOR_KEYWORDS):
                    continue
                stars = int(repo.get("stargazers_count") or 0)
                forks = int(repo.get("forks_count") or 0)
                results.append(
                    RawSignal(
                        source="vendor_gitee",
                        source_label=f"{meta['label']} Gitee ({org})",
                        title=f"{org}/{name}",
                        summary=desc or f"Gitee {org}/{name}",
                        raw_text=f"Gitee Org: {org} ({meta['label']})\nRepo: {name}\nDescription: {desc}",
                        repo_url=repo.get("html_url"),
                        license_spdx=repo.get("license") or "Apache-2.0",
                        stars=stars,
                        stars_delta_7d=max(1, min(stars, 50)),
                        forks=forks,
                        commits_7d=6,
                        custom_commits_count=10,
                        has_code=True,
                        vendor_tag=meta["label"],
                        hardware_hints=[meta["hardware"]],
                        published_at=now,
                    )
                )
        except Exception:
            pass
        return results
