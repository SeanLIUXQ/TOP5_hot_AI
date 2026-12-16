"""Strict AI Infra Radar taxonomy, hardware dictionaries, and vendor registries (PRD v1.1)."""

from __future__ import annotations

from enum import StrEnum


class PrimaryPillar(StrEnum):
    KV_MOE = "板块一：KV Cache 相关技术与 MoE 专家调度优化"
    RUNTIME_KERNEL = "板块二：开源推理框架与底层算子栈"
    ACCELERATION = "板块三：模型加速方法"


PILLAR_SLUGS: dict[PrimaryPillar, str] = {
    PrimaryPillar.KV_MOE: "kv-moe",
    PrimaryPillar.RUNTIME_KERNEL: "runtime-kernel",
    PrimaryPillar.ACCELERATION: "acceleration",
}

PILLAR_SHORT_TITLES: dict[PrimaryPillar, str] = {
    PrimaryPillar.KV_MOE: "KV Cache 与 MoE 专家调度优化",
    PrimaryPillar.RUNTIME_KERNEL: "开源推理框架与底层算子栈",
    PrimaryPillar.ACCELERATION: "模型加速方法（无损 / 有损分级）",
}

SECONDARY_BY_PILLAR: dict[PrimaryPillar, tuple[str, ...]] = {
    PrimaryPillar.KV_MOE: (
        "PD 分离",
        "KV Cache 压缩与异构卸载",
        "MoE 专家调度优化",
    ),
    PrimaryPillar.RUNTIME_KERNEL: (
        "消费级端侧",
        "AI 工作站与国产算力卡",
        "存储相关推理框架",
        "算子优化与公共计算图",
    ),
    PrimaryPillar.ACCELERATION: (
        "无损加速与压缩",
        "近无损级量化",
        "甜点级量化",
        "激进压缩级量化",
        "校准与后训练恢复",
    ),
}

ALL_SECONDARY_CATEGORIES: frozenset[str] = frozenset(
    sub for subs in SECONDARY_BY_PILLAR.values() for sub in subs
)


class LifecycleStage(StrEnum):
    PAPER_ONLY = "论文早期 (Paper-Only)"
    RFC_PR = "上游提案 (RFC/PR)"
    PROTOTYPE = "开源原型 (Prototype)"
    COMMUNITY_VERIFIED = "社区已复现 (Community-Verified)"


LIFECYCLE_ORDER: dict[LifecycleStage, int] = {
    LifecycleStage.PAPER_ONLY: 1,
    LifecycleStage.RFC_PR: 2,
    LifecycleStage.PROTOTYPE: 3,
    LifecycleStage.COMMUNITY_VERIFIED: 4,
}


class AccelerationTier(StrEnum):
    LOSSLESS = "无损"
    NEAR_LOSSLESS = "近无损"
    SWEET_SPOT = "甜点级"
    AGGRESSIVE = "激进压缩"
    RECOVERY = "后训练恢复"
    SYSTEM_SCHEDULING = "系统调度优化 (不改变数值精度)"


class VerificationTier(StrEnum):
    SELF_REPORTED = "论文/作者自报"
    COMMUNITY_VERIFIED = "社区独立实测"


# Tier-1 high-priority hardware & new quantization/precision formats (up to 40 pts)
TIER1_HARDWARE_FORMATS: dict[str, tuple[str, ...]] = {
    "NVIDIA GB10": ("gb10", "dgx spark", "project digits"),
    "NVIDIA N1X/N1": ("n1x", "nvidia n1", "grace blackwell"),
    "Apple Silicon / MLX": ("apple silicon", "mlx", "metal", "m3 ultra", "m4 max", "m4 ultra", "m5"),
    "骁龙 Hexagon NPU": ("hexagon", "qualcomm npu", "snapdragon", "qnn", "kleidiai"),
    "AMD Strix Halo / ROCm": ("strix halo", "rocm", "gfx1151", "rdna", "cdna", "mi300", "mi325"),
    "昇腾 Ascend": ("ascend", "cann", "昇腾", "910b", "910c", "mindie"),
    "摩尔线程 MUSA": ("moore threads", "musa", "摩尔线程", "mtt s4000"),
    "沐曦 MetaX": ("metax", "maca", "沐曦"),
    "寒武纪 Cambricon": ("cambricon", "mlu", "寒武纪", "magicmind"),
    "海光 DCU": ("hygon", "dcu", "海光"),
    "国产算力卡": ("力擎", "后摩", "天数智芯", "iluvatar", "壁仞", "biren", "燧原", "enflame", "昆仑芯", "kunlunxin"),
    "NVFP4": ("nvfp4", "fp4", "mxfp4"),
    "MXFP8": ("mxfp8", "fp8", "e4m3", "e5m2"),
    "EXL3": ("exl3", "exllamav3"),
    "STQ-Trellis": ("stq-trellis", "trellis quant", "qtip", "quip#", "aqlm", "1.58-bit", "bitnet"),
}

# Tier-2 core kernel stacks & scheduling architectures (up to 40 pts)
TIER2_KERNEL_SCHEDULING: dict[str, tuple[str, ...]] = {
    "PD Disaggregation": (
        "pd disaggregation",
        "prefill decode disaggregation",
        "disaggregated serving",
        "disaggregated prefill",
        "pd 分离",
        "mooncake",
        "distserve",
    ),
    "KV Offload / Storage Pooling": (
        "kv cache",
        "kv offload",
        "kv pooling",
        "storage pooling",
        "lmcache",
        "kvcached",
        "nvme offload",
    ),
    "GPUDirect Storage / Zero-Copy": (
        "gpudirect",
        "zero-copy",
        "zero copy",
        "io_uring",
        "mmap",
        "rdma",
        "roce",
        "nvlink",
        "nixl",
    ),
    "MoE Cold/Hot Expert Prefetch": (
        "moe",
        "mixture of experts",
        "expert prefetch",
        "expert offload",
        "expert routing",
        "cold expert",
        "hot expert",
        "all-to-all",
        "ep ",
        "deepep",
    ),
    "TileLang / ThunderKittens": ("tilelang", "thunderkittens", "tk kernel"),
    "Triton / CUTLASS / PTX": (
        "triton",
        "@triton.jit",
        "cutlass",
        "cute",
        "ptx",
        "sass",
        "flashattention",
        "flash-mla",
        "flashinfer",
        "grouped gemm",
        "grouped-gemm",
    ),
    "MLIR / TVM / IREE": ("mlir", "tvm", "iree", "torch.compile", "triton-lang", "helion"),
    "Speculative / Eagle / MTP": (
        "speculative decoding",
        "eagle-2",
        "eagle-3",
        "eagle3",
        "multi-token prediction",
        "mtp",
        "medusa",
        "draft-target",
        "self-speculative",
    ),
    "Lossless Entropy Weight Compression": (
        "ans compression",
        "asymmetric numeral systems",
        "huffman",
        "lossless weight",
        "zipnn",
        "dfloat11",
    ),
}

# Strict separation: Chip Semiconductor Vendors vs Core System/Edge Teams (PRD 2.1)
CHIP_VENDOR_ORGS: dict[str, dict[str, str]] = {
    # International chip vendors (GitHub)
    "NVIDIA": {"platform": "github", "label": "芯片半导体原厂", "hardware": "NVIDIA CUDA / GB10"},
    "ROCm": {"platform": "github", "label": "芯片半导体原厂", "hardware": "AMD ROCm"},
    "ml-explore": {"platform": "github", "label": "芯片半导体原厂", "hardware": "Apple Silicon / MLX"},
    "quic": {"platform": "github", "label": "芯片半导体原厂", "hardware": "骁龙 Hexagon NPU"},
    "intel": {"platform": "github", "label": "芯片半导体原厂", "hardware": "Intel XPU / CPU"},
    "tenstorrent": {"platform": "github", "label": "芯片半导体原厂", "hardware": "Tenstorrent"},
    # Domestic chip vendors (GitHub / Gitee)
    "Ascend": {"platform": "gitee", "label": "芯片半导体原厂", "hardware": "昇腾 Ascend"},
    "MooreThreads": {"platform": "github", "label": "芯片半导体原厂", "hardware": "摩尔线程 MUSA"},
    "MetaX-MACA": {"platform": "github", "label": "芯片半导体原厂", "hardware": "沐曦 MetaX"},
    "Cambricon": {"platform": "github", "label": "芯片半导体原厂", "hardware": "寒武纪 Cambricon"},
    "OpenDAS": {"platform": "gitee", "label": "芯片半导体原厂", "hardware": "海光 DCU"},
    "iluvatar": {"platform": "github", "label": "芯片半导体原厂", "hardware": "天数智芯"},
    "BirenTech": {"platform": "github", "label": "芯片半导体原厂", "hardware": "壁仞"},
    "Enflame-Tech": {"platform": "github", "label": "芯片半导体原厂", "hardware": "燧原"},
    "Kunlunxin": {"platform": "github", "label": "芯片半导体原厂", "hardware": "昆仑芯"},
}

CORE_SYSTEM_TEAMS: dict[str, dict[str, str]] = {
    "deepseek-ai": {"platform": "github", "label": "系统软件团队", "hardware": "通用 CUDA / MoE"},
    "kvcache-ai": {"platform": "github", "label": "系统软件团队", "hardware": "PD 分离 / KV 存储池化"},
    "OpenBMB": {"platform": "github", "label": "系统软件团队", "hardware": "端侧 / 高效推理"},
    "tile-ai": {"platform": "github", "label": "系统软件团队", "hardware": "TileLang / 通用 GPU"},
    "HazyResearch": {"platform": "github", "label": "系统软件团队", "hardware": "ThunderKittens / CUDA"},
    "vllm-project": {"platform": "github", "label": "系统软件团队", "hardware": "通用 CUDA / 多后端"},
    "sgl-project": {"platform": "github", "label": "系统软件团队", "hardware": "通用 CUDA / 多后端"},
    "ggml-org": {"platform": "github", "label": "系统软件团队", "hardware": "消费级端侧 / CPU / Metal / Vulkan"},
}

UPSTREAM_RFC_REPOS: tuple[str, ...] = (
    "vllm-project/vllm",
    "sgl-project/sglang",
    "ggml-org/llama.cpp",
    "pytorch/ao",
    "triton-lang/triton",
)

UPSTREAM_FORK_PARENTS: tuple[str, ...] = (
    "ggml-org/llama.cpp",
    "vllm-project/vllm",
    "sgl-project/sglang",
    "mlc-ai/mlc-llm",
    "turboderp-org/exllamav2",
    "NVIDIA/TensorRT-LLM",
    "pytorch/executorch",
)
