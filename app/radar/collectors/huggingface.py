"""HuggingFace Daily Papers and core quantization/kernel organization collector."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import httpx

from app.radar.collectors.arxiv import INFRA_KEYWORDS
from app.radar.collectors.base import BaseCollector
from app.radar.schema import RawSignal

HF_DAILY_PAPERS_URL = "https://huggingface.co/api/daily_papers"
HF_MODELS_URL = "https://huggingface.co/api/models"
GITHUB_LINK_RE = re.compile(r"https?://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
KERNEL_ORGS = ("mlx-community", "unsloth", "kernels-community")


class HuggingFaceCollector(BaseCollector):
    name = "huggingface"

    def __init__(self, timeout: float = 20.0, max_retries: int = 2) -> None:
        super().__init__(timeout=timeout, max_retries=max_retries)

    def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        with httpx.Client(follow_redirects=True) as client:
            # 1. Daily Papers
            try:
                resp = self.request_with_backoff(client, "GET", HF_DAILY_PAPERS_URL)
                for item in resp.json()[:30]:
                    paper = item.get("paper") or {}
                    title = (paper.get("title") or item.get("title") or "").strip()
                    summary = (paper.get("summary") or "").strip()
                    if not title or not any(kw in f"{title} {summary}".lower() for kw in INFRA_KEYWORDS):
                        continue
                    arxiv_id = paper.get("id")
                    paper_url = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else None
                    gh_match = GITHUB_LINK_RE.search(summary)
                    repo_url = gh_match.group(0).rstrip(".,);") if gh_match else None
                    signals.append(
                        RawSignal(
                            source="huggingface",
                            source_label="HuggingFace Daily Papers",
                            title=title,
                            summary=summary[:500],
                            raw_text=f"Title: {title}\nSummary: {summary}",
                            repo_url=repo_url,
                            paper_url=paper_url,
                            arxiv_id=arxiv_id,
                            license_spdx="仅论文无代码" if not repo_url else "待核查",
                            has_code=bool(repo_url),
                            published_at=datetime.now(UTC),
                        )
                    )
            except Exception:
                pass

            # 2. Core quantization / kernel orgs
            for org in KERNEL_ORGS:
                try:
                    resp = self.request_with_backoff(
                        client,
                        "GET",
                        HF_MODELS_URL,
                        params={"author": org, "sort": "lastModified", "direction": -1, "limit": 5},
                    )
                    for model in resp.json():
                        model_id = model.get("id") or ""
                        tags = model.get("tags") or []
                        text = f"{model_id} {' '.join(tags)}".lower()
                        if not any(k in text for k in ("fp4", "nvfp4", "fp8", "mxfp", "exl3", "mlx", "gguf", "awq", "bitnet", "kernel")):
                            continue
                        signals.append(
                            RawSignal(
                                source="huggingface",
                                source_label=f"HuggingFace ({org})",
                                title=model_id,
                                summary=f"HuggingFace {org} release: {', '.join(tags[:8])}",
                                raw_text=f"Model: {model_id}\nTags: {', '.join(tags)}",
                                discussion_url=f"https://huggingface.co/{model_id}",
                                license_spdx="待核查",
                                has_code=False,
                                hardware_hints=["Apple Silicon / MLX"] if "mlx" in org else [],
                                published_at=datetime.now(UTC),
                            )
                        )
                except Exception:
                    continue

        return signals
