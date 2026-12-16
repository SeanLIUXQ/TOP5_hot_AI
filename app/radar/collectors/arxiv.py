"""arXiv early-signal collector (cs.DC, cs.AR, cs.LG, cs.PF + cs.CL inference-system cross-cuts)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import httpx

from app.radar.collectors.base import BaseCollector
from app.radar.schema import RawSignal

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}
GITHUB_LINK_RE = re.compile(r"https?://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
ARXIV_ID_RE = re.compile(r"(\d{4}\.\d{4,5})")

INFRA_KEYWORDS = (
    "kv cache",
    "kv-cache",
    "prefill",
    "disaggregat",
    "moe",
    "mixture of experts",
    "expert offload",
    "quantization",
    "fp4",
    "fp8",
    "nvfp4",
    "mxfp8",
    "speculative decoding",
    "triton",
    "cutlass",
    "flashattention",
    "kernel",
    "inference engine",
    "llm serving",
    "nvme",
    "offload",
    "token/s",
    "tok/s",
    "ttft",
    "tpot",
)


class ArxivCollector(BaseCollector):
    name = "arxiv"

    def __init__(self, max_results: int = 40, timeout: float = 20.0, max_retries: int = 2) -> None:
        super().__init__(timeout=timeout, max_retries=max_retries)
        self.max_results = max_results

    def collect(self) -> list[RawSignal]:
        query = (
            "(cat:cs.DC OR cat:cs.AR OR cat:cs.PF OR cat:cs.LG OR cat:cs.CL) "
            'AND (all:"kv cache" OR all:"llm serving" OR all:"speculative decoding" '
            'OR all:"quantization" OR all:"mixture of experts" OR all:"inference engine" '
            'OR all:"flashattention" OR all:"gpu kernel")'
        )
        params = {
            "search_query": query,
            "start": 0,
            "max_results": self.max_results,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        with httpx.Client(follow_redirects=True) as client:
            resp = self.request_with_backoff(client, "GET", ARXIV_API_URL, params=params)
        return self.parse_feed(resp.text)

    @classmethod
    def parse_feed(cls, xml_text: str) -> list[RawSignal]:
        root = ET.fromstring(xml_text)
        signals: list[RawSignal] = []

        for entry in root.findall("atom:entry", ATOM_NS):
            title = " ".join((entry.findtext("atom:title", default="", namespaces=ATOM_NS)).split())
            summary = " ".join((entry.findtext("atom:summary", default="", namespaces=ATOM_NS)).split())
            entry_id = entry.findtext("atom:id", default="", namespaces=ATOM_NS).strip()
            published_raw = entry.findtext("atom:published", default="", namespaces=ATOM_NS).strip()
            categories = [c.attrib.get("term", "") for c in entry.findall("atom:category", ATOM_NS)]

            combined_lower = f"{title} {summary}".lower()
            # Filter cs.CL-only papers unless they explicitly match inference-system terms
            if not any(kw in combined_lower for kw in INFRA_KEYWORDS):
                continue

            arxiv_match = ARXIV_ID_RE.search(entry_id)
            arxiv_id = arxiv_match.group(1) if arxiv_match else None
            paper_url = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else entry_id

            gh_match = GITHUB_LINK_RE.search(summary)
            repo_url = gh_match.group(0).rstrip(".,);") if gh_match else None

            published_at: datetime | None = None
            if published_raw:
                try:
                    published_at = datetime.fromisoformat(published_raw.replace("Z", "+00:00")).astimezone(UTC)
                except ValueError:
                    published_at = None

            primary_cat = categories[0] if categories else "arXiv"
            signals.append(
                RawSignal(
                    source="arxiv",
                    source_label=f"arXiv {primary_cat}",
                    title=title,
                    summary=summary[:500],
                    raw_text=f"Title: {title}\nCategories: {', '.join(categories)}\nAbstract: {summary}",
                    repo_url=repo_url,
                    paper_url=paper_url,
                    arxiv_id=arxiv_id,
                    license_spdx="仅论文无代码" if not repo_url else "待核查",
                    has_code=bool(repo_url),
                    published_at=published_at,
                    extra={"categories": categories},
                )
            )
        return signals
