"""Fine-grained static noise filter with Vendoring stripping and Python Kernel DSL whitelist (PRD 2.3)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.radar.store import AlignedCluster

VENDOR_PREFIXES = (
    "third_party/",
    "third-party/",
    "vendor/",
    "vendors/",
    "external/",
    "extern/",
    "deps/",
    "submodules/",
    "3rdparty/",
)

LOW_LEVEL_EXTS = (".cu", ".cuh", ".cpp", ".cc", ".cxx", ".c", ".metal", ".rs", ".mlir", ".mu", ".hip", ".ptx", ".zig", ".wgsl")
DOC_CI_EXTS = (".md", ".rst", ".txt", ".yml", ".yaml", ".json", ".toml", ".lock", ".png", ".jpg", ".svg")
FRONTEND_EXTS = (".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".html")

PYTHON_DSL_RE = re.compile(
    r"@triton\.jit|triton\.language|import\s+tilelang|@tilelang\.jit|mlx\.core|"
    r"torch\.library\.custom_op|cupy\.RawKernel|torch\.utils\.cpp_extension|"
    r"thunderkittens|cutlass|kv_transfer|gpudirect|rdma_kv|nvshmem",
    re.IGNORECASE,
)

AWESOME_DOC_RE = re.compile(
    r"\b(?:awesome[-\s]|curated\s+list|prompt\s+collection|prompts?\s+library|"
    r"interview\s+notes?|cheatsheet|cheat\s+sheet|reading\s+list|study\s+notes?)\b|"
    r"面试笔记|提示词合集|资源合集",
    re.IGNORECASE,
)

WRAPPER_UI_RE = re.compile(
    r"\b(?:chat(?:bot)?\s+(?:ui|webui|frontend|client|interface)|"
    r"(?:next\.?js|react|vue|gradio|streamlit)\s+(?:wrapper|chat|ui|frontend)|"
    r"openai\s+api\s+(?:client|wrapper|ui)|ollama\s+(?:gui|webui|chat\s+ui))\b",
    re.IGNORECASE,
)


@dataclass(slots=True)
class FilterDecision:
    passed: bool
    reason: str
    has_substantial_low_level_code: bool = False
    authored_files_count: int = 0


def strip_vendored_paths(file_paths: list[str]) -> list[str]:
    """Exclude third_party/, vendor/, external/, submodules/, and nested upstream copies."""
    authored: list[str] = []
    for raw in file_paths:
        norm = raw.replace("\\", "/").lstrip("./").lower()
        if any(norm.startswith(prefix) or f"/{prefix}" in norm for prefix in VENDOR_PREFIXES):
            continue
        authored.append(raw)
    return authored


def has_python_kernel_dsl(text: str, snippets: list[str]) -> bool:
    combined = "\n".join([text, *snippets])
    return bool(PYTHON_DSL_RE.search(combined))


def evaluate_cluster_filter(cluster: AlignedCluster) -> FilterDecision:
    """Apply PRD 2.3 pre-filtering rules without false positives on Python kernel DSLs."""
    titles = " ".join(s.title for s in cluster.signals)
    summaries = " ".join(s.summary for s in cluster.signals)
    raw_texts = "\n".join(s.raw_text for s in cluster.signals)
    snippets = [snip for s in cluster.signals for snip in s.code_snippets]
    all_files = [fp for s in cluster.signals for fp in s.file_paths]
    combined_meta = f"{titles} {summaries}"

    # 1. Pure collections / awesome lists / prompt collections / static docs
    if AWESOME_DOC_RE.search(combined_meta):
        return FilterDecision(passed=False, reason="黑名单：纯集合/Awesome/Prompt/文档类项目")

    # 2. Strip vendored third-party code before inspecting authored code
    authored_files = strip_vendored_paths(all_files)
    dsl_whitelisted = has_python_kernel_dsl(raw_texts, snippets)
    has_native_files = any(fp.lower().endswith(LOW_LEVEL_EXTS) for fp in authored_files)
    has_substantial_code = has_native_files or dsl_whitelisted

    # Check if repo had files, but ALL low-level files were inside third_party/vendor (vendoring bypass attempt)
    if all_files and not has_substantial_code:
        had_vendored_native = any(fp.lower().endswith(LOW_LEVEL_EXTS) for fp in all_files)
        authored_non_doc = [
            fp
            for fp in authored_files
            if not fp.lower().endswith(DOC_CI_EXTS)
            and not fp.lower().startswith(".github/")
            and "license" not in fp.lower()
        ]
        if had_vendored_native and not any(fp.lower().endswith((".py", ".go", ".java")) for fp in authored_non_doc):
            return FilterDecision(
                passed=False,
                reason="黑名单：剥离 Vendoring 第三方底层代码后无实质原创实现",
            )

    # 3. Zombie fork check: fork whose diff only touches docs / CI / translations / license
    is_fork_only = all(s.is_fork for s in cluster.signals)
    if is_fork_only and authored_files:
        meaningful_diff = [
            fp
            for fp in authored_files
            if not fp.lower().endswith(DOC_CI_EXTS)
            and not fp.lower().startswith((".github/", "docs/", "i18n/", "locales/"))
            and "license" not in fp.lower()
        ]
        if not meaningful_diff:
            return FilterDecision(passed=False, reason="黑名单：僵尸 Fork（仅修改文档/CI/翻译/许可证）")

    # 4. Pure wrapper UI check (unless Python kernel DSL or native kernel code is present)
    if not has_substantial_code:
        if WRAPPER_UI_RE.search(combined_meta):
            return FilterDecision(passed=False, reason="黑名单：纯套壳前端/聊天 UI 项目")
        if authored_files:
            frontend_count = sum(1 for fp in authored_files if fp.lower().endswith(FRONTEND_EXTS))
            if frontend_count > 0 and frontend_count >= len(authored_files) * 0.6:
                return FilterDecision(passed=False, reason="黑名单：仓库主体为前端 UI 框架且无底层算子实现")

    # 5. If repo has no file list (e.g. GitHub Search metadata only), infer substantial code from language/keywords
    if not all_files and not has_substantial_code:
        langs = {k.lower() for s in cluster.signals for k in s.languages}
        if langs & {"c", "c++", "cuda", "rust", "metal", "mlir", "zig", "assembly"}:
            has_substantial_code = True

    return FilterDecision(
        passed=True,
        reason="通过静态预过滤",
        has_substantial_low_level_code=has_substantial_code,
        authored_files_count=len(authored_files),
    )
