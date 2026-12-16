"""SQLite state store for cross-source entity alignment, lifecycle state machine, LLM budget & cache, and HITL."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.radar.schema import RadarItem, RawSignal
from app.radar.taxonomy import LIFECYCLE_ORDER, LifecycleStage, PrimaryPillar

ARXIV_ID_RE = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?")
GITHUB_REPO_RE = re.compile(r"https?://(?:www\.)?github\.com/([^/\s#?]+/[^/\s#?]+)", re.IGNORECASE)
GITEE_REPO_RE = re.compile(r"https?://(?:www\.)?gitee\.com/([^/\s#?]+/[^/\s#?]+)", re.IGNORECASE)
NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_repo_url(url: str | None) -> str | None:
    if not url:
        return None
    for pattern, host in ((GITHUB_REPO_RE, "github.com"), (GITEE_REPO_RE, "gitee.com")):
        m = pattern.search(url.strip())
        if m:
            slug = m.group(1).removesuffix(".git").rstrip("/").lower()
            return f"https://{host}/{slug}"
    return url.strip().rstrip("/").lower()


def extract_arxiv_id(url_or_text: str | None) -> str | None:
    if not url_or_text:
        return None
    m = ARXIV_ID_RE.search(url_or_text)
    return m.group(1) if m else None


def normalize_title(title: str) -> str:
    tokens = [t for t in NON_ALNUM_RE.split(title.lower()) if len(t) > 1]
    return " ".join(tokens[:10])


def title_similarity(a: str, b: str) -> float:
    sa = set(normalize_title(a).split())
    sb = set(normalize_title(b).split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()[:24]


@dataclass(slots=True)
class AlignedCluster:
    """Merged multi-source signals representing one canonical technical entity."""

    canonical_key: str
    signals: list[RawSignal]
    repo_url: str | None = None
    paper_url: str | None = None
    pr_or_rfc_url: str | None = None
    discussion_url: str | None = None
    arxiv_id: str | None = None


def align_raw_signals(signals: list[RawSignal]) -> list[AlignedCluster]:
    """Cross-source entity alignment via normalized repo URL, arXiv ID, and title similarity."""
    clusters: list[AlignedCluster] = []

    for sig in signals:
        norm_repo = normalize_repo_url(sig.repo_url)
        arxiv_id = sig.arxiv_id or extract_arxiv_id(sig.paper_url) or extract_arxiv_id(sig.raw_text)
        matched: AlignedCluster | None = None

        for cluster in clusters:
            if norm_repo and cluster.repo_url and norm_repo == cluster.repo_url:
                matched = cluster
                break
            if arxiv_id and cluster.arxiv_id and arxiv_id == cluster.arxiv_id:
                matched = cluster
                break
            if sig.pr_or_rfc_url and cluster.pr_or_rfc_url and sig.pr_or_rfc_url == cluster.pr_or_rfc_url:
                matched = cluster
                break
            if any(title_similarity(sig.title, existing.title) >= 0.72 for existing in cluster.signals):
                matched = cluster
                break

        if matched is None:
            key = norm_repo or (f"arxiv:{arxiv_id}" if arxiv_id else None) or sig.pr_or_rfc_url or f"title:{normalize_title(sig.title)}"
            matched = AlignedCluster(
                canonical_key=key,
                signals=[sig],
                repo_url=norm_repo,
                paper_url=sig.paper_url,
                pr_or_rfc_url=sig.pr_or_rfc_url,
                discussion_url=sig.discussion_url,
                arxiv_id=arxiv_id,
            )
            clusters.append(matched)
        else:
            matched.signals.append(sig)
            if norm_repo and not matched.repo_url:
                matched.repo_url = norm_repo
            if sig.paper_url and not matched.paper_url:
                matched.paper_url = sig.paper_url
            if sig.pr_or_rfc_url and not matched.pr_or_rfc_url:
                matched.pr_or_rfc_url = sig.pr_or_rfc_url
            if sig.discussion_url and not matched.discussion_url:
                matched.discussion_url = sig.discussion_url
            if arxiv_id and not matched.arxiv_id:
                matched.arxiv_id = arxiv_id

    return clusters


class RadarStateStore:
    """Lightweight SQLite store for entity lifecycle, rolling TOP 5, LLM budget, and HITL."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        if str(db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS radar_entities (
                entity_id TEXT PRIMARY KEY,
                canonical_key TEXT UNIQUE NOT NULL,
                project_name TEXT NOT NULL,
                repo_url TEXT,
                arxiv_id TEXT,
                pr_or_rfc_url TEXT,
                highest_stage TEXT NOT NULL,
                last_score REAL NOT NULL DEFAULT 0.0,
                revision INTEGER NOT NULL DEFAULT 1,
                primary_pillar TEXT NOT NULL,
                secondary_category TEXT NOT NULL,
                content_hash TEXT,
                latest_item_json TEXT NOT NULL,
                is_blacklisted INTEGER NOT NULL DEFAULT 0,
                blacklist_reason TEXT,
                needs_manual_review INTEGER NOT NULL DEFAULT 0,
                first_seen_date TEXT NOT NULL,
                last_updated_date TEXT NOT NULL,
                initial_stars INTEGER NOT NULL DEFAULT 0,
                t30_stars INTEGER,
                t30_checked_at TEXT,
                t30_pr_merged INTEGER
            );

            CREATE TABLE IF NOT EXISTS radar_editions (
                edition_date TEXT PRIMARY KEY,
                generated_at TEXT NOT NULL,
                is_quiet_day INTEGER NOT NULL,
                edition_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS llm_usage (
                usage_date TEXT NOT NULL,
                model TEXT NOT NULL,
                stage TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                cost_usd REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS llm_cache (
                content_hash TEXT PRIMARY KEY,
                stage TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS community_submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                title TEXT,
                submitted_by TEXT,
                issue_number INTEGER,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS blacklist_keys (
                canonical_key TEXT PRIMARY KEY,
                reason TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def is_blacklisted(
        self, canonical_key: str, repo_url: str | None = None, arxiv_id: str | None = None
    ) -> bool:
        keys = [k for k in (canonical_key, normalize_repo_url(repo_url), f"arxiv:{arxiv_id}" if arxiv_id else None) if k]
        if not keys:
            return False
        placeholders = ",".join("?" for _ in keys)
        row = self.conn.execute(
            f"SELECT 1 FROM blacklist_keys WHERE canonical_key IN ({placeholders}) LIMIT 1",
            keys,
        ).fetchone()
        if row:
            return True
        row2 = self.conn.execute(
            f"SELECT 1 FROM radar_entities WHERE is_blacklisted = 1 AND canonical_key IN ({placeholders}) LIMIT 1",
            keys,
        ).fetchone()
        return row2 is not None

    def add_blacklist(self, canonical_key: str, reason: str = "false-positive") -> None:
        now = datetime.now(UTC).isoformat()
        norm = normalize_repo_url(canonical_key) or canonical_key.strip().lower()
        self.conn.execute(
            "INSERT OR REPLACE INTO blacklist_keys (canonical_key, reason, created_at) VALUES (?, ?, ?)",
            (norm, reason, now),
        )
        self.conn.execute(
            "UPDATE radar_entities SET is_blacklisted = 1, blacklist_reason = ? WHERE canonical_key = ? OR repo_url = ?",
            (reason, norm, norm),
        )
        self.conn.commit()

    def find_entity(
        self, canonical_key: str, repo_url: str | None = None, arxiv_id: str | None = None
    ) -> sqlite3.Row | None:
        norm_repo = normalize_repo_url(repo_url)
        row = self.conn.execute(
            "SELECT * FROM radar_entities WHERE canonical_key = ? LIMIT 1",
            (canonical_key,),
        ).fetchone()
        if row:
            return row
        if norm_repo:
            row = self.conn.execute(
                "SELECT * FROM radar_entities WHERE repo_url = ? LIMIT 1", (norm_repo,)
            ).fetchone()
            if row:
                return row
        if arxiv_id:
            row = self.conn.execute(
                "SELECT * FROM radar_entities WHERE arxiv_id = ? LIMIT 1", (arxiv_id,)
            ).fetchone()
            if row:
                return row
        return None

    def next_entity_id(self, edition_date: date) -> str:
        prefix = f"radar-{edition_date.strftime('%Y%m%d')}-"
        row = self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM radar_entities WHERE entity_id LIKE ?",
            (f"{prefix}%",),
        ).fetchone()
        seq = (row["cnt"] if row else 0) + 1
        return f"{prefix}{seq:03d}"

    def evaluate_state_transition(
        self,
        existing: sqlite3.Row | None,
        new_stage: LifecycleStage,
        new_score: float,
        upgrade_delta: float = 10.0,
    ) -> tuple[bool, bool, str]:
        """Return (should_publish, is_upgrade, update_reason)."""
        if existing is None:
            return True, False, "首次入库"

        prev_stage = LifecycleStage(existing["highest_stage"])
        prev_score = float(existing["last_score"])
        prev_rank = LIFECYCLE_ORDER[prev_stage]
        new_rank = LIFECYCLE_ORDER[new_stage]

        if new_rank > prev_rank and (new_score - prev_score) >= upgrade_delta:
            rev = int(existing["revision"]) + 1
            return (
                True,
                True,
                f"[Signal Upgraded v{rev}] {prev_stage.value} -> {new_stage.value} (分值 +{new_score - prev_score:.1f})",
            )
        return False, False, "已入库无里程碑跃迁"

    def upsert_entity(
        self,
        item: RadarItem,
        canonical_key: str,
        edition_date: date,
        content_hash: str,
        initial_stars: int = 0,
        needs_manual_review: bool = False,
        is_upgrade: bool = False,
    ) -> None:
        existing = self.find_entity(
            canonical_key,
            repo_url=item.urls.repo,
            arxiv_id=extract_arxiv_id(item.urls.paper),
        )
        norm_repo = normalize_repo_url(item.urls.repo)
        arxiv_id = extract_arxiv_id(item.urls.paper)
        item_json = json.dumps(item.to_storage_dict(), ensure_ascii=False)
        today_str = edition_date.isoformat()

        if existing is None:
            self.conn.execute(
                """
                INSERT INTO radar_entities (
                    entity_id, canonical_key, project_name, repo_url, arxiv_id, pr_or_rfc_url,
                    highest_stage, last_score, revision, primary_pillar, secondary_category,
                    content_hash, latest_item_json, is_blacklisted, needs_manual_review,
                    first_seen_date, last_updated_date, initial_stars
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    item.id,
                    canonical_key,
                    item.project_name,
                    norm_repo,
                    arxiv_id,
                    item.urls.pr_or_rfc,
                    item.lifecycle_stage.value,
                    item.early_signal.signal_score,
                    item.category.primary.value,
                    item.category.secondary,
                    content_hash,
                    item_json,
                    1 if needs_manual_review else 0,
                    today_str,
                    today_str,
                    initial_stars,
                ),
            )
        else:
            prev_stage = LifecycleStage(existing["highest_stage"])
            best_stage = (
                item.lifecycle_stage
                if LIFECYCLE_ORDER[item.lifecycle_stage] >= LIFECYCLE_ORDER[prev_stage]
                else prev_stage
            )
            revision = int(existing["revision"]) + (1 if is_upgrade else 0)
            self.conn.execute(
                """
                UPDATE radar_entities
                SET project_name = ?, repo_url = COALESCE(?, repo_url),
                    arxiv_id = COALESCE(?, arxiv_id), pr_or_rfc_url = COALESCE(?, pr_or_rfc_url),
                    highest_stage = ?, last_score = ?, revision = ?,
                    primary_pillar = ?, secondary_category = ?,
                    content_hash = ?, latest_item_json = ?,
                    needs_manual_review = ?, last_updated_date = ?
                WHERE entity_id = ?
                """,
                (
                    item.project_name,
                    norm_repo,
                    arxiv_id,
                    item.urls.pr_or_rfc,
                    best_stage.value,
                    item.early_signal.signal_score,
                    revision,
                    item.category.primary.value,
                    item.category.secondary,
                    content_hash,
                    item_json,
                    1 if needs_manual_review else 0,
                    today_str,
                    existing["entity_id"],
                ),
            )
        self.conn.commit()

    def rolling_top5_by_pillar(
        self, as_of: date, days: int = 7, limit_per_pillar: int = 5
    ) -> dict[PrimaryPillar, list[RadarItem]]:
        cutoff = (as_of - timedelta(days=days)).isoformat()
        result: dict[PrimaryPillar, list[RadarItem]] = {pillar: [] for pillar in PrimaryPillar}
        for pillar in PrimaryPillar:
            rows = self.conn.execute(
                """
                SELECT latest_item_json FROM radar_entities
                WHERE is_blacklisted = 0
                  AND needs_manual_review = 0
                  AND primary_pillar = ?
                  AND last_updated_date >= ?
                ORDER BY last_score DESC, last_updated_date DESC
                LIMIT ?
                """,
                (pillar.value, cutoff, limit_per_pillar),
            ).fetchall()
            result[pillar] = [RadarItem.model_validate_json(r["latest_item_json"]) for r in rows]
        return result

    def save_edition(self, edition_date: date, is_quiet_day: bool, edition_json: str) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO radar_editions (edition_date, generated_at, is_quiet_day, edition_json)
            VALUES (?, ?, ?, ?)
            """,
            (edition_date.isoformat(), datetime.now(UTC).isoformat(), 1 if is_quiet_day else 0, edition_json),
        )
        self.conn.commit()

    def get_latest_edition_json(self) -> str | None:
        row = self.conn.execute(
            "SELECT edition_json FROM radar_editions ORDER BY edition_date DESC LIMIT 1"
        ).fetchone()
        return row["edition_json"] if row else None

    # --- LLM cost budget & content-hash cache ---

    def get_daily_llm_cost(self, usage_date: date) -> float:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0.0) AS total FROM llm_usage WHERE usage_date = ?",
            (usage_date.isoformat(),),
        ).fetchone()
        return float(row["total"]) if row else 0.0

    def record_llm_usage(
        self,
        usage_date: date,
        model: str,
        stage: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO llm_usage (usage_date, model, stage, prompt_tokens, completion_tokens, cost_usd, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                usage_date.isoformat(),
                model,
                stage,
                prompt_tokens,
                completion_tokens,
                cost_usd,
                datetime.now(UTC).isoformat(),
            ),
        )
        self.conn.commit()

    def get_cached_llm(self, content_hash: str, stage: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT response_json FROM llm_cache WHERE content_hash = ? AND stage = ?",
            (content_hash, stage),
        ).fetchone()
        if not row:
            return None
        return json.loads(row["response_json"])

    def set_cached_llm(self, content_hash: str, stage: str, response: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO llm_cache (content_hash, stage, response_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (content_hash, stage, json.dumps(response, ensure_ascii=False), datetime.now(UTC).isoformat()),
        )
        self.conn.commit()

    # --- Community HITL submissions ---

    def queue_community_submission(
        self, url: str, title: str | None = None, submitted_by: str | None = None, issue_number: int | None = None
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO community_submissions (url, title, submitted_by, issue_number, status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (url.strip(), title, submitted_by, issue_number, datetime.now(UTC).isoformat()),
        )
        self.conn.commit()

    def consume_pending_submissions(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM community_submissions WHERE status = 'pending' ORDER BY id ASC"
        ).fetchall()
        if rows:
            ids = [r["id"] for r in rows]
            placeholders = ",".join("?" for _ in ids)
            self.conn.execute(
                f"UPDATE community_submissions SET status = 'processed' WHERE id IN ({placeholders})",
                ids,
            )
            self.conn.commit()
        return [dict(r) for r in rows]

    # --- T+30 Retrospective tracking ---

    def entities_due_for_t30(self, as_of: date) -> list[sqlite3.Row]:
        cutoff = (as_of - timedelta(days=30)).isoformat()
        return self.conn.execute(
            """
            SELECT * FROM radar_entities
            WHERE is_blacklisted = 0
              AND first_seen_date <= ?
              AND t30_checked_at IS NULL
            ORDER BY first_seen_date ASC
            """,
            (cutoff,),
        ).fetchall()

    def record_t30_outcome(
        self, entity_id: str, t30_stars: int | None, pr_merged: bool | None
    ) -> None:
        self.conn.execute(
            """
            UPDATE radar_entities
            SET t30_stars = ?, t30_pr_merged = ?, t30_checked_at = ?
            WHERE entity_id = ?
            """,
            (
                t30_stars,
                None if pr_merged is None else (1 if pr_merged else 0),
                datetime.now(UTC).isoformat(),
                entity_id,
            ),
        )
        self.conn.commit()
