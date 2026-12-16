"""Hardcore community benchmark collectors: Reddit (r/LocalLLaMA etc.) & Hacker News (Algolia API)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import httpx

from app.radar.collectors.base import BaseCollector
from app.radar.schema import RawSignal

SUBREDDITS = ("LocalLLaMA", "LocalLLM", "unsloth", "MachineLearning")
BENCHMARK_CUES_RE = re.compile(
    r"\b(?:tok/s|tokens?/s|t/s|ttft|tpot|vram|ppl|kld|perplexity|kl divergence|"
    r"gb10|nvfp4|mxfp8|exl3|kv cache|moe|offload|triton|mlx|speculative)\b",
    re.IGNORECASE,
)
GITHUB_LINK_RE = re.compile(r"https?://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
ARXIV_LINK_RE = re.compile(r"https?://arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})")
HN_SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"


class CommunityBenchmarkCollector(BaseCollector):
    name = "community"

    def __init__(
        self,
        reddit_client_id: str | None = None,
        reddit_client_secret: str | None = None,
        user_agent: str = "top5-hot-ai-infra-radar/1.1",
        timeout: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        super().__init__(timeout=timeout, max_retries=max_retries)
        self.reddit_client_id = reddit_client_id
        self.reddit_client_secret = reddit_client_secret
        self.user_agent = user_agent

    def _get_reddit_token(self, client: httpx.Client) -> str | None:
        if not (self.reddit_client_id and self.reddit_client_secret):
            return None
        try:
            resp = client.post(
                "https://www.reddit.com/api/v1/access_token",
                auth=(self.reddit_client_id, self.reddit_client_secret),
                data={"grant_type": "client_credentials"},
                headers={"User-Agent": self.user_agent},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json().get("access_token")
        except Exception:
            return None

    def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        with httpx.Client(follow_redirects=True) as client:
            signals.extend(self._collect_reddit(client))
            signals.extend(self._collect_hn(client))
        return signals

    def _collect_reddit(self, client: httpx.Client) -> list[RawSignal]:
        results: list[RawSignal] = []
        token = self._get_reddit_token(client)
        base = "https://oauth.reddit.com" if token else "https://www.reddit.com"
        headers = {"User-Agent": self.user_agent}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        for sub in SUBREDDITS:
            try:
                resp = self.request_with_backoff(
                    client,
                    "GET",
                    f"{base}/r/{sub}/hot.json",
                    params={"limit": 20},
                    headers=headers,
                )
                children = resp.json().get("data", {}).get("children", [])
                for child in children:
                    post = child.get("data") or {}
                    title = (post.get("title") or "").strip()
                    selftext = (post.get("selftext") or "").strip()
                    url = post.get("url") or ""
                    combined = f"{title}\n{selftext}\n{url}"
                    if not BENCHMARK_CUES_RE.search(combined):
                        continue
                    score = int(post.get("score") or 0)
                    num_comments = int(post.get("num_comments") or 0)
                    if score < 15 and num_comments < 5:
                        continue

                    gh_match = GITHUB_LINK_RE.search(combined)
                    arxiv_match = ARXIV_LINK_RE.search(combined)
                    permalink = f"https://www.reddit.com{post.get('permalink', '')}"
                    repro_estimate = 2 if (num_comments >= 15 and ("tok/s" in combined.lower() or "vram" in combined.lower())) else 1

                    results.append(
                        RawSignal(
                            source="reddit",
                            source_label=f"r/{sub} 实测帖",
                            title=title,
                            summary=(selftext or title)[:500],
                            raw_text=f"Subreddit: r/{sub}\nTitle: {title}\nBody:\n{selftext[:2500]}",
                            repo_url=gh_match.group(0).rstrip(".,);") if gh_match else None,
                            paper_url=f"https://arxiv.org/abs/{arxiv_match.group(1)}" if arxiv_match else None,
                            arxiv_id=arxiv_match.group(1) if arxiv_match else None,
                            discussion_url=permalink,
                            independent_repros=repro_estimate,
                            has_code=bool(gh_match),
                            published_at=datetime.now(UTC),
                        )
                    )
            except Exception:
                continue
        return results

    def _collect_hn(self, client: httpx.Client) -> list[RawSignal]:
        results: list[RawSignal] = []
        queries = ('"Show HN" inference OR quantization OR "kv cache" OR triton', '"tok/s" llm OR gpu OR npu')
        seen: set[str] = set()
        for q in queries:
            try:
                resp = self.request_with_backoff(
                    client,
                    "GET",
                    HN_SEARCH_URL,
                    params={"query": q, "tags": "story", "hitsPerPage": 15},
                )
                for hit in resp.json().get("hits", []):
                    oid = hit.get("objectID") or ""
                    if oid in seen:
                        continue
                    seen.add(oid)
                    title = (hit.get("title") or "").strip()
                    url = hit.get("url") or ""
                    story_text = hit.get("story_text") or ""
                    points = int(hit.get("points") or 0)
                    if points < 20:
                        continue
                    combined = f"{title} {url} {story_text}"
                    if not BENCHMARK_CUES_RE.search(combined):
                        continue
                    gh_match = GITHUB_LINK_RE.search(combined)
                    arxiv_match = ARXIV_LINK_RE.search(combined)
                    results.append(
                        RawSignal(
                            source="hn",
                            source_label="Hacker News 技术帖",
                            title=title,
                            summary=(story_text or title)[:500],
                            raw_text=f"HN Title: {title}\nURL: {url}\nText: {story_text[:2000]}",
                            repo_url=gh_match.group(0).rstrip(".,);") if gh_match else None,
                            paper_url=f"https://arxiv.org/abs/{arxiv_match.group(1)}" if arxiv_match else None,
                            arxiv_id=arxiv_match.group(1) if arxiv_match else None,
                            discussion_url=f"https://news.ycombinator.com/item?id={oid}",
                            independent_repros=1 if points >= 80 else 0,
                            has_code=bool(gh_match),
                            published_at=datetime.now(UTC),
                        )
                    )
            except Exception:
                continue
        return results
