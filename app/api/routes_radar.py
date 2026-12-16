"""FastAPI JSON & RSS endpoints for the AI Infra Early-Signal Intelligence Radar."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Response

from app.core.config import get_settings
from app.radar.render import build_rss_xml
from app.radar.store import RadarStateStore
from app.radar.taxonomy import PrimaryPillar

router = APIRouter(prefix="/api/v1/radar", tags=["radar"])


def _open_store() -> RadarStateStore:
    settings = get_settings()
    return RadarStateStore(settings.radar_db_path)


@router.get("/latest")
def get_latest_radar_edition() -> dict:
    store = _open_store()
    try:
        raw = store.get_latest_edition_json()
        if not raw:
            return {"edition_date": None, "is_quiet_day": True, "items": [], "watchlist": []}
        data = json.loads(raw)
        for item in data.get("items", []):
            item.pop("_evidence_quotes", None)
            item.pop("evidence_quotes", None)
        return data
    finally:
        store.close()


@router.get("/rolling-top5")
def get_rolling_top5() -> dict:
    store = _open_store()
    try:
        today = datetime.now(UTC).date()
        rolling = store.rolling_top5_by_pillar(today, days=7, limit_per_pillar=5)
        return {
            "as_of": today.isoformat(),
            "pillars": {
                pillar.value: [item.to_public_dict() for item in items]
                for pillar, items in rolling.items()
            },
        }
    finally:
        store.close()


@router.get("/feed.xml")
def get_radar_rss() -> Response:
    settings = get_settings()
    store = _open_store()
    try:
        today = datetime.now(UTC).date()
        rolling = store.rolling_top5_by_pillar(today, days=7, limit_per_pillar=5)
        all_items = [item for pillar in PrimaryPillar for item in rolling.get(pillar, [])]
        xml_text = build_rss_xml(
            all_items,
            title="TOP5_hot_AI — AI Infra 早期技术嗅探雷达",
            link=settings.public_base_url,
            description="AI Infra 早期技术情报雷达 RSS 订阅源",
        )
        return Response(content=xml_text, media_type="application/rss+xml; charset=utf-8")
    finally:
        store.close()
