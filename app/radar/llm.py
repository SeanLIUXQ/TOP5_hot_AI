"""Two-stage cost-capped OpenAI-Compatible LLM extractor with deterministic fallback (PRD 5.1)."""

from __future__ import annotations

import json
import logging
import re
from datetime import date
from typing import Any

import httpx

from app.core.config import Settings
from app.radar.schema import (
    UNDISCLOSED,
    EarlySignalMeta,
    RadarItem,
    SignalCategory,
    SignalMetrics,
    SignalUrls,
)
from app.radar.scoring import ScoreBreakdown
from app.radar.store import AlignedCluster, RadarStateStore, compute_content_hash
from app.radar.taxonomy import (
    SECONDARY_BY_PILLAR,
    TIER1_HARDWARE_FORMATS,
    AccelerationTier,
    PrimaryPillar,
)
from app.radar.verifier import downgrade_ungrounded_metrics, verify_radar_item

logger = logging.getLogger(__name__)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。\n])\s+")
THROUGHPUT_METRIC_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:tok/s|tokens?/s|t/s)|ttft[^.,;\n]{0,40}|tpot[^.,;\n]{0,40})",
    re.IGNORECASE,
)
MEMORY_METRIC_RE = re.compile(
    r"((?:peak\s+)?(?:vram|memory|footprint|内存|显存)[^.,;\n]{0,60}\d+(?:\.\d+)?\s*(?:gb|mb|%))",
    re.IGNORECASE,
)
PRECISION_METRIC_RE = re.compile(
    r"((?:wikitext-2\s+)?(?:ppl|kld|perplexity)[^.,;\n]{0,40}\d+(?:\.\d+)?|bit-exact\s+lossless|lossless)",
    re.IGNORECASE,
)
BASELINE_EXTRACT_RE = re.compile(
    r"(?:vs\.?|compared\s+to|baseline[:\s]+)\s*([A-Za-z0-9_.\-/ ]{3,50})",
    re.IGNORECASE,
)
CONTEXT_EXTRACT_RE = re.compile(
    r"((?:Llama|Qwen|DeepSeek|Mistral|Gemma)[A-Za-z0-9_.\-/]*[^.\n]{0,80}(?:context|ctx|Batch|BS)[^.\n]{0,50})",
    re.IGNORECASE,
)


def _classify_heuristic(text: str, score: ScoreBreakdown) -> tuple[PrimaryPillar, str, AccelerationTier]:
    low = text.lower()
    # Pillar 1: KV Cache & MoE
    if any(k in low for k in ("pd disaggregat", "prefill decode", "disaggregated", "pd 分离")):
        return PrimaryPillar.KV_MOE, "PD 分离", AccelerationTier.SYSTEM_SCHEDULING
    if any(k in low for k in ("moe", "mixture of experts", "expert prefetch", "expert offload", "hot expert", "cold expert")):
        return PrimaryPillar.KV_MOE, "MoE 专家调度优化", AccelerationTier.SYSTEM_SCHEDULING
    if any(k in low for k in ("nvme", "gpudirect", "storage pool", "io_uring", "ssd")):
        tier = AccelerationTier.SWEET_SPOT if any(k in low for k in ("4-bit", "int4", "nvfp4", "q4")) else AccelerationTier.SYSTEM_SCHEDULING
        return PrimaryPillar.RUNTIME_KERNEL, "存储相关推理框架", tier
    if any(k in low for k in ("kv cache", "kv offload", "kv compress", "kv quant")):
        tier = AccelerationTier.NEAR_LOSSLESS if "fp8" in low else (AccelerationTier.SWEET_SPOT if "4-bit" in low else AccelerationTier.SYSTEM_SCHEDULING)
        return PrimaryPillar.KV_MOE, "KV Cache 压缩与异构卸载", tier

    # Pillar 3: Model acceleration (lossless vs lossy tiers)
    if any(k in low for k in ("ans ", "asymmetric numeral", "huffman", "lossless weight", "bit-exact", "speculative decoding", "eagle-3", "eagle3", "mtp")):
        return PrimaryPillar.ACCELERATION, "无损加速与压缩", AccelerationTier.LOSSLESS
    if any(k in low for k in ("exl3", "stq-trellis", "trellis", "1.58-bit", "bitnet", "2.5-bit", "2-bit", "3-bit", "aqlm")):
        return PrimaryPillar.ACCELERATION, "激进压缩级量化", AccelerationTier.AGGRESSIVE
    if any(k in low for k in ("qat", "imatrix", "calibration", "distillation recovery", "pruning")):
        return PrimaryPillar.ACCELERATION, "校准与后训练恢复", AccelerationTier.RECOVERY
    if any(k in low for k in ("nvfp4", "mxfp4", "awq", "gptq", "q4_k_m", "iq4_xs", "4-bit")):
        return PrimaryPillar.ACCELERATION, "甜点级量化", AccelerationTier.SWEET_SPOT
    if any(k in low for k in ("mxfp8", "fp8", "w8a8", "kv-fp8")):
        if any(k in low for k in ("musa", "ascend", "cann", "metax", "cambricon", "gb10", "n1x")):
            return PrimaryPillar.RUNTIME_KERNEL, "AI 工作站与国产算力卡", AccelerationTier.NEAR_LOSSLESS
        return PrimaryPillar.ACCELERATION, "近无损级量化", AccelerationTier.NEAR_LOSSLESS

    # Pillar 2: Inference runtimes & kernel stacks
    if any(k in low for k in ("ascend", "cann", "musa", "moore threads", "metax", "cambricon", "hygon", "gb10", "n1x", "strix halo", "昇腾", "摩尔线程")):
        return PrimaryPillar.RUNTIME_KERNEL, "AI 工作站与国产算力卡", AccelerationTier.SYSTEM_SCHEDULING
    if any(k in low for k in ("apple silicon", "mlx", "metal", "hexagon", "snapdragon", "mobile", "uma", "on-device", "edge")):
        return PrimaryPillar.RUNTIME_KERNEL, "消费级端侧", AccelerationTier.SYSTEM_SCHEDULING
    return PrimaryPillar.RUNTIME_KERNEL, "算子优化与公共计算图", AccelerationTier.SYSTEM_SCHEDULING


def _extract_hardware_tags(cluster: AlignedCluster, text: str) -> list[str]:
    tags: list[str] = []
    for sig in cluster.signals:
        for hint in sig.hardware_hints:
            if hint and hint not in tags:
                tags.append(hint)
    low = text.lower()
    for label, kws in TIER1_HARDWARE_FORMATS.items():
        if label in ("NVFP4", "MXFP8", "EXL3", "STQ-Trellis"):
            continue
        if any(kw in low for kw in kws) and label not in tags:
            tags.append(label)
    if not tags:
        tags.append("通用 CUDA" if "cuda" in low or "gpu" in low else "通用 CPU/GPU")
    return tags[:5]


def _format_star_velocity(cluster: AlignedCluster) -> str:
    stars = max((s.stars for s in cluster.signals), default=0)
    delta = max((s.stars_delta_7d for s in cluster.signals), default=0)
    forks = max((s.forks for s in cluster.signals), default=0)
    if stars == 0 and delta == 0:
        return UNDISCLOSED
    fork_ratio = f", Fork 率 {forks / stars * 100:.1f}%" if stars > 0 else ""
    return f"+{delta} (当前 {stars} Stars / {forks} Forks{fork_ratio})"


def build_deterministic_item(
    *,
    entity_id: str,
    cluster: AlignedCluster,
    score: ScoreBreakdown,
    source_text: str,
    captured_at: str,
    update_reason: str,
) -> RadarItem:
    """Zero-cost deterministic Schema v1.1 extractor that strictly passes anti-hallucination checks."""
    primary_sig = cluster.signals[0]
    pillar, secondary, acc_tier = _classify_heuristic(source_text, score)
    hardware = _extract_hardware_tags(cluster, source_text)

    # Extract exact verbatim evidence quotes from source_text
    sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(source_text) if len(s.strip()) >= 15]
    evidence_quotes: list[str] = []
    for sent in sentences:
        if any(k in sent.lower() for k in ("tok/s", "ttft", "tpot", "vram", "gb", "ppl", "kld", "lossless", "vs ", "baseline")):
            evidence_quotes.append(sent)
        if len(evidence_quotes) >= 3:
            break

    quotes_blob = " ".join(evidence_quotes)
    t_matches = THROUGHPUT_METRIC_RE.findall(quotes_blob)
    m_matches = MEMORY_METRIC_RE.findall(quotes_blob)
    p_matches = PRECISION_METRIC_RE.findall(quotes_blob)
    b_match = BASELINE_EXTRACT_RE.search(quotes_blob)
    c_match = CONTEXT_EXTRACT_RE.search(source_text)

    max_repros = max((s.independent_repros for s in cluster.signals), default=0)
    verification_tier = (
        f"社区独立实测 ({max_repros} 名社区用户复现)" if max_repros >= 2 else "论文/作者自报"
    )

    arch_text = primary_sig.summary.strip() or primary_sig.title
    if len(arch_text) < 20:
        arch_text = f"{primary_sig.title}: {source_text[:180].strip()}"

    licenses = [s.license_spdx for s in cluster.signals if s.license_spdx and s.license_spdx != "未披露"]
    license_val = licenses[0] if licenses else ("仅论文无代码" if not cluster.repo_url else "未披露")

    item = RadarItem(
        id=entity_id,
        project_name=primary_sig.title[:140],
        lifecycle_stage=score.lifecycle_stage,
        license=license_val,
        urls=SignalUrls(
            repo=cluster.repo_url,
            paper=cluster.paper_url,
            pr_or_rfc=cluster.pr_or_rfc_url,
            discussion=cluster.discussion_url,
        ),
        category=SignalCategory(primary=pillar, secondary=secondary),
        target_hardware=hardware,
        acceleration_tier=acc_tier,
        core_architecture=arch_text[:240],
        metrics=SignalMetrics(
            test_context=c_match.group(1).strip()[:120] if c_match else UNDISCLOSED,
            throughput_latency="；".join(dict.fromkeys(m.strip() for m in t_matches))[:120] if t_matches else UNDISCLOSED,
            memory_footprint=m_matches[0].strip()[:120] if m_matches else UNDISCLOSED,
            precision_delta=" / ".join(dict.fromkeys(m.strip() for m in p_matches))[:120] if p_matches else UNDISCLOSED,
            baseline=b_match.group(1).strip()[:100] if b_match else UNDISCLOSED,
            verification_tier=verification_tier,
        ),
        early_signal=EarlySignalMeta(
            sources=list(dict.fromkeys(s.source_label for s in cluster.signals)),
            signal_score=score.total_score,
            star_velocity_7d=_format_star_velocity(cluster),
            captured_at=captured_at,
            update_reason=update_reason,
        ),
        _evidence_quotes=evidence_quotes,
    )
    ver = verify_radar_item(item, source_text)
    if not ver.ok:
        item = downgrade_ungrounded_metrics(item, ver)
    return item


class TwoStageLLMExtractor:
    """Two-stage LLM extractor: GitHub Models (free via GITHUB_TOKEN) or OpenAI-compatible, with deterministic fallback."""

    def __init__(self, settings: Settings, store: RadarStateStore) -> None:
        self.settings = settings
        self.store = store
        self._rate_limited = False

    @property
    def enabled(self) -> bool:
        return bool(self.settings.effective_llm_api_key) and not self._rate_limited

    @property
    def is_free_github_models(self) -> bool:
        return self.settings.llm_provider.strip().lower() == "github_models" and not self.settings.llm_api_key

    def _within_budget(self, today: date) -> bool:
        if self.is_free_github_models:
            return True
        if self.settings.llm_daily_budget_usd <= 0:
            return False
        spent = self.store.get_daily_llm_cost(today)
        return spent < self.settings.llm_daily_budget_usd

    def _call_chat_json(
        self,
        *,
        today: date,
        stage: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        input_cost_1m: float,
        output_cost_1m: float,
    ) -> dict[str, Any] | None:
        token = self.settings.effective_llm_api_key
        if not token or self._rate_limited or not self._within_budget(today):
            return None

        url = f"{self.settings.llm_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 429:
                    logger.warning("LLM %s hit 429 rate limit; switching remaining items to deterministic fallback.", stage)
                    self._rate_limited = True
                    return None
                resp.raise_for_status()
                data = resp.json()
            usage = data.get("usage") or {}
            p_tok = int(usage.get("prompt_tokens") or 0)
            c_tok = int(usage.get("completion_tokens") or 0)
            cost = (
                0.0
                if self.is_free_github_models
                else (p_tok / 1_000_000.0) * input_cost_1m + (c_tok / 1_000_000.0) * output_cost_1m
            )
            self.store.record_llm_usage(today, model, stage, p_tok, c_tok, cost)
            content = data["choices"][0]["message"]["content"]
            return json.loads(content)
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM %s call failed (falling back): %s", stage, exc)
            return None

    def stage1_screen(self, cluster: AlignedCluster, source_text: str, today: date) -> bool:
        """Stage 1: lightweight cheap model screens whether candidate strictly belongs to the 3 AI Infra pillars."""
        if not self.enabled or not self._within_budget(today):
            return True

        cache_key = compute_content_hash(f"s1:{cluster.canonical_key}:{source_text[:1200]}")
        cached = self.store.get_cached_llm(cache_key, "stage1")
        if cached is not None:
            return bool(cached.get("relevant", True))

        system_prompt = (
            "你是 AI Infra 底层系统专家。判断给定候选项目是否严格属于以下三大板块之一：\n"
            "1. KV Cache 相关技术与 MoE 专家调度优化\n"
            "2. 开源推理框架与底层算子栈（端侧/工作站/国产卡/存储池化/算子与编译栈）\n"
            "3. 模型加速方法（无损权重压缩/投机采样/量化/后训练恢复）\n"
            '仅返回 JSON: {"relevant": true或false, "reason": "一句话理由"}。排除纯应用层、Agent编排、套壳UI、纯预训练算法。'
        )
        result = self._call_chat_json(
            today=today,
            stage="stage1",
            model=self.settings.llm_fast_model,
            system_prompt=system_prompt,
            user_prompt=source_text[:1500],
            input_cost_1m=self.settings.llm_fast_input_cost_per_1m,
            output_cost_1m=self.settings.llm_fast_output_cost_per_1m,
        )
        if result is None:
            return True
        self.store.set_cached_llm(cache_key, "stage1", result)
        return bool(result.get("relevant", True))

    def stage2_extract(
        self,
        *,
        entity_id: str,
        cluster: AlignedCluster,
        score: ScoreBreakdown,
        source_text: str,
        captured_at: str,
        update_reason: str,
        today: date,
    ) -> RadarItem:
        """Stage 2: strong model JSON extraction + deterministic anti-hallucination check with 1 retry."""
        fallback = build_deterministic_item(
            entity_id=entity_id,
            cluster=cluster,
            score=score,
            source_text=source_text,
            captured_at=captured_at,
            update_reason=update_reason,
        )
        if not self.enabled or not self._within_budget(today):
            return fallback

        cache_key = compute_content_hash(f"s2:{cluster.canonical_key}:{source_text[:3000]}")
        cached = self.store.get_cached_llm(cache_key, "stage2")
        if cached is not None:
            try:
                return self._hydrate_and_verify(cached, fallback, source_text)
            except Exception:
                pass

        pillar_enum = [p.value for p in PrimaryPillar]
        secondary_map = {p.value: list(v) for p, v in SECONDARY_BY_PILLAR.items()}
        tier_enum = [t.value for t in AccelerationTier]

        system_prompt = (
            "你是硬核 AI Infra 情报分析师。请严格根据给定原文输出 JSON（禁止编造原文未披露的数值，缺失项写 '未披露 / 待实测'）。\n"
            f"primary 必须取自: {pillar_enum}\n"
            f"secondary 必须与 primary 对应: {json.dumps(secondary_map, ensure_ascii=False)}\n"
            f"acceleration_tier 必须取自: {tier_enum}\n"
            "输出 JSON 字段: project_name, primary, secondary, target_hardware(数组), acceleration_tier, "
            "core_architecture(100-200字中文技术机制), metrics({test_context, throughput_latency, memory_footprint, precision_delta, baseline}), "
            "_evidence_quotes(数组，必须为原文精确连续子串，覆盖 metrics 中的所有数字)。"
        )

        user_prompt = source_text[:3500]
        last_item = fallback

        for attempt in range(2):
            raw = self._call_chat_json(
                today=today,
                stage=f"stage2_try{attempt + 1}",
                model=self.settings.llm_strong_model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                input_cost_1m=self.settings.llm_strong_input_cost_per_1m,
                output_cost_1m=self.settings.llm_strong_output_cost_per_1m,
            )
            if raw is None:
                return last_item
            try:
                candidate = self._merge_llm_json(raw, fallback)
            except Exception as exc:
                logger.warning("LLM Stage 2 schema parse failed: %s", exc)
                return last_item

            ver = verify_radar_item(candidate, source_text)
            if ver.ok:
                self.store.set_cached_llm(cache_key, "stage2", raw)
                return candidate

            last_item = downgrade_ungrounded_metrics(candidate, ver)
            if attempt == 0:
                user_prompt = (
                    f"{source_text[:3000]}\n\n"
                    f"[校验失败，请修正以下问题并重新输出 JSON]：\n" + "\n".join(ver.errors)
                )

        return last_item

    @staticmethod
    def _merge_llm_json(raw: dict[str, Any], fallback: RadarItem) -> RadarItem:
        primary = PrimaryPillar(raw["primary"])
        secondary = str(raw["secondary"])
        acc_tier = AccelerationTier(raw["acceleration_tier"])
        m_raw = raw.get("metrics") or {}
        metrics = SignalMetrics(
            test_context=str(m_raw.get("test_context") or UNDISCLOSED),
            throughput_latency=str(m_raw.get("throughput_latency") or UNDISCLOSED),
            memory_footprint=str(m_raw.get("memory_footprint") or UNDISCLOSED),
            precision_delta=str(m_raw.get("precision_delta") or UNDISCLOSED),
            baseline=str(m_raw.get("baseline") or UNDISCLOSED),
            verification_tier=fallback.metrics.verification_tier,
        )
        hardware = [str(h) for h in (raw.get("target_hardware") or fallback.target_hardware) if str(h).strip()]
        quotes = [str(q) for q in (raw.get("_evidence_quotes") or []) if str(q).strip()]
        return fallback.model_copy(
            update={
                "project_name": str(raw.get("project_name") or fallback.project_name)[:140],
                "category": SignalCategory(primary=primary, secondary=secondary),
                "target_hardware": hardware or fallback.target_hardware,
                "acceleration_tier": acc_tier,
                "core_architecture": str(raw.get("core_architecture") or fallback.core_architecture),
                "metrics": metrics,
                "evidence_quotes": quotes,
            }
        )

    def _hydrate_and_verify(
        self, raw: dict[str, Any], fallback: RadarItem, source_text: str
    ) -> RadarItem:
        candidate = self._merge_llm_json(raw, fallback)
        ver = verify_radar_item(candidate, source_text)
        return candidate if ver.ok else downgrade_ungrounded_metrics(candidate, ver)
