"""Rich mock signals covering all 3 pillars, cross-source alignment, upgrades, and noise cases."""

from __future__ import annotations

from datetime import UTC, datetime

from app.radar.collectors.base import BaseCollector
from app.radar.schema import RawSignal


class MockRadarCollector(BaseCollector):
    name = "mock"

    def collect(self) -> list[RawSignal]:
        now = datetime.now(UTC)
        return [
            # 1. Cross-source aligned flagship: GitHub new repo + arXiv + r/LocalLLaMA repro (Pillar 2: Storage)
            RawSignal(
                source="github_new",
                source_label="GitHub 新建仓库 (11 天)",
                title="ZeroKV-NVMe-Engine",
                summary="GPUDirect Storage zero-copy KV Cache pooling and 4-bit group quantization on NVMe SSD.",
                raw_text=(
                    "ZeroKV-NVMe-Engine implements a custom GPUDirect Storage zero-copy pipeline with async double-buffering "
                    "to pool long-context KV Cache onto local NVMe SSD with 4-bit asymmetric group quantization.\n"
                    "Table 2: On Llama-3.3-70B (Batch=1, 128k Context, PCIe 5.0 NVMe), ZeroKV achieves 42.5 tok/s decode "
                    "and reduces TTFT by 54% vs vLLM FP16 default CPU Swap, cutting peak VRAM from 48.0GB to 14.2GB.\n"
                    "Section 4.3: 4-bit group KV quantization yields WikiText-2 PPL +0.18 and KLD 0.012."
                ),
                repo_url="https://github.com/example/zerokv-nvme",
                paper_url="https://arxiv.org/abs/2612.01234",
                arxiv_id="2612.01234",
                license_spdx="Apache-2.0",
                stars=189,
                stars_delta_7d=142,
                forks=34,
                issues_count=18,
                commits_7d=24,
                custom_commits_count=24,
                repo_age_days=11,
                has_code=True,
                file_paths=["csrc/gds_kv_pool.cu", "csrc/async_ring.cpp", "python/zerokv/engine.py"],
                languages={"CUDA": 42000, "C++": 28000, "Python": 9000},
                hardware_hints=["NVIDIA GB10", "消费级独显 (RTX 4090/5090)", "NVMe SSD"],
                published_at=now,
            ),
            RawSignal(
                source="reddit",
                source_label="r/LocalLLaMA 实测帖",
                title="Reproduced ZeroKV-NVMe-Engine on RTX 5090 + PCIe 5.0 NVMe: 42.5 tok/s at 128k!",
                summary="3 independent users reproduced 42.5 tok/s and 14.2GB VRAM on Llama-3.3-70B.",
                raw_text=(
                    "Tested https://github.com/example/zerokv-nvme (arXiv:2612.01234) on RTX 5090. "
                    "Confirmed 42.5 tok/s decode, 14.2GB VRAM vs 48.0GB baseline, PPL +0.18."
                ),
                repo_url="https://github.com/example/zerokv-nvme",
                paper_url="https://arxiv.org/abs/2612.01234",
                arxiv_id="2612.01234",
                discussion_url="https://www.reddit.com/r/LocalLLaMA/comments/zerokv_repro",
                independent_repros=3,
                has_code=True,
                published_at=now,
            ),
            # 2. Pillar 1: KV Cache & MoE Expert Scheduling (PD Disaggregation + MoE Hot/Cold Prefetch)
            RawSignal(
                source="github_new",
                source_label="GitHub 新建仓库 (9 天)",
                title="HotMoE-Prefetch",
                summary="Predictive hot/cold MoE expert prefetching and RDMA PD disaggregation for single-node & workstation GPUs.",
                raw_text=(
                    "HotMoE-Prefetch predicts router activation trajectories two layers ahead to asynchronously prefetch cold MoE experts "
                    "from CPU DRAM over PCIe while keeping hot experts resident in VRAM, combined with RDMA PD disaggregation.\n"
                    "Benchmark: DeepSeek-V3 671B (Batch=4, 32k context) on 2x NVIDIA GB10 workstation achieves 31.8 tok/s decode "
                    "and 2.1x lower TPOT vs llama.cpp CPU offload baseline, reducing peak VRAM from 96GB to 38GB with 0.000 KLD (lossless routing)."
                ),
                repo_url="https://github.com/example/hotmoe-prefetch",
                paper_url="https://arxiv.org/abs/2612.04511",
                arxiv_id="2612.04511",
                license_spdx="MIT",
                stars=215,
                stars_delta_7d=168,
                forks=41,
                issues_count=15,
                commits_7d=19,
                custom_commits_count=19,
                repo_age_days=9,
                has_code=True,
                file_paths=["kernels/moe_prefetch.py", "kernels/rdma_kv.cu"],
                code_snippets=["@triton.jit\ndef moe_route_prefetch_kernel(x_ptr, idx_ptr): pass"],
                languages={"Python": 18000, "CUDA": 21000},
                hardware_hints=["NVIDIA GB10", "通用 CUDA"],
                independent_repros=2,
                published_at=now,
            ),
            # 3. Pillar 3: Acceleration (Lossless ANS Weight Compression + Eagle-3 Speculative Decoding)
            RawSignal(
                source="github_new",
                source_label="GitHub 新建仓库 (6 天)",
                title="BitStream-ANS-Kernel",
                summary="Mathematically lossless ANS entropy weight compression with fused Tensor Core decompression kernel.",
                raw_text=(
                    "BitStream-ANS-Kernel applies Asymmetric Numeral Systems (ANS) lossless entropy coding to BF16/FP16 exponent bits "
                    "and fuses on-the-fly register/SRAM decompression inside a TileLang + CUTLASS GEMV kernel.\n"
                    "Evaluation: Qwen2.5-72B BF16 (Batch=1, 8k context, RTX 5090) achieves 58.4 tok/s vs 41.0 tok/s vLLM BF16 baseline, "
                    "cutting weight memory footprint from 144GB to 98.5GB with 0.000 PPL delta and 0.000 KLD (bit-exact lossless)."
                ),
                repo_url="https://github.com/example/bitstream-ans-kernel",
                license_spdx="Apache-2.0",
                stars=134,
                stars_delta_7d=112,
                forks=26,
                issues_count=9,
                commits_7d=16,
                custom_commits_count=16,
                repo_age_days=6,
                has_code=True,
                file_paths=["src/ans_decode.py", "csrc/cutlass_ans_gemv.cu"],
                code_snippets=["import tilelang\n@tilelang.jit\ndef ans_gemv(): pass"],
                languages={"Python": 14000, "CUDA": 19000},
                hardware_hints=["消费级独显 (RTX 4090/5090)", "通用 CUDA"],
                independent_repros=2,
                published_at=now,
            ),
            # 4. Pillar 3: Aggressive Quantization (EXL3 / STQ-Trellis 2.5-bit on Apple Silicon MLX)
            RawSignal(
                source="github_new",
                source_label="GitHub 新建仓库 (13 天)",
                title="MLX-Trellis-EXL3",
                summary="STQ-Trellis & EXL3 2.5-bit Metal kernels for Apple Silicon UMA.",
                raw_text=(
                    "MLX-Trellis-EXL3 brings EXL3 / STQ-Trellis 2.5-bit vector-trellis dequantization kernels natively to Apple Silicon Metal / MLX.\n"
                    "Tested on Llama-3.1-70B (Batch=1, 16k context, M4 Ultra 192GB UMA): 47.2 tok/s decode, "
                    "memory footprint 24.8GB vs 41.2GB llama.cpp Q4_K_M baseline, WikiText-2 PPL +0.29 / KLD 0.024."
                ),
                repo_url="https://github.com/example/mlx-trellis-exl3",
                license_spdx="MIT",
                stars=178,
                stars_delta_7d=95,
                forks=31,
                issues_count=12,
                commits_7d=14,
                custom_commits_count=14,
                repo_age_days=13,
                has_code=True,
                file_paths=["metal/trellis_dequant.metal", "mlx_trellis/ops.py"],
                code_snippets=["import mlx.core as mx"],
                languages={"Metal": 22000, "Python": 11000},
                hardware_hints=["Apple Silicon / MLX"],
                independent_repros=2,
                published_at=now,
            ),
            # 5. Pillar 2: Domestic Chip Vendor Signal (Ascend / Moore Threads)
            RawSignal(
                source="vendor_github",
                source_label="芯片半导体原厂 (MooreThreads)",
                title="MooreThreads/musa-flash-mla",
                summary="Native MUSA FlashMLA & NVFP4/MXFP8 Grouped-GEMM kernels for MTT S4000.",
                raw_text=(
                    "Native MUSA kernel implementation of FlashMLA and MXFP8 Grouped-GEMM for Moore Threads MTT S4000.\n"
                    "Benchmark on DeepSeek-V3 MLA (Batch=8, 32k context): 64.0 tok/s decode vs 39.2 tok/s baseline, "
                    "VRAM reduced by 38%, WikiText-2 PPL +0.03 / KLD 0.004."
                ),
                repo_url="https://github.com/MooreThreads/musa-flash-mla",
                license_spdx="Apache-2.0",
                stars=92,
                stars_delta_7d=64,
                forks=19,
                issues_count=7,
                commits_7d=15,
                custom_commits_count=15,
                repo_age_days=8,
                has_code=True,
                vendor_tag="芯片半导体原厂",
                file_paths=["csrc/musa_flash_mla.mu", "csrc/mxfp8_gemm.mu"],
                languages={"C++": 34000},
                hardware_hints=["摩尔线程 MUSA"],
                published_at=now,
            ),
            # 6. Pure Paper-Only Early Signal (score >= 72)
            RawSignal(
                source="arxiv",
                source_label="arXiv cs.AR",
                title="FlashSpec-KV: Hardware-Aware PD Disaggregation and Eagle-3 Draft Co-Scheduling",
                summary="Paper-only pre-print detailing co-scheduled KV Cache compression and Eagle-3 speculative decoding on GB10.",
                raw_text=(
                    "FlashSpec-KV introduces joint KV Cache eviction and Eagle-3 speculative verification over NVLink/RDMA PD disaggregation.\n"
                    "Experiments on Llama-3.1-70B (Batch=16, 64k context, NVIDIA GB10) report 89.2 tok/s throughput (+1.9x vs vLLM FP16 baseline), "
                    "peak VRAM reduced from 72GB to 31GB, KLD 0.000 (distribution-preserving speculative decoding)."
                ),
                paper_url="https://arxiv.org/abs/2612.09981",
                arxiv_id="2612.09981",
                license_spdx="仅论文无代码",
                has_code=False,
                hardware_hints=["NVIDIA GB10"],
                published_at=now,
            ),
            # 7. Noise sample A: Pure Wrapper UI (MUST be filtered out!)
            RawSignal(
                source="github_new",
                source_label="GitHub 新建仓库 (5 天)",
                title="awesome-ollama-chat-webui",
                summary="A sleek Next.js & Gradio chat UI wrapper calling OpenAI and Ollama APIs.",
                raw_text="Beautiful React + Next.js chatbot frontend for Ollama and OpenAI API.",
                repo_url="https://github.com/noise/awesome-ollama-chat-webui",
                license_spdx="MIT",
                stars=320,
                stars_delta_7d=320,
                forks=40,
                repo_age_days=5,
                has_code=True,
                file_paths=["src/App.tsx", "src/components/Chat.tsx", "package.json"],
                languages={"TypeScript": 50000},
                published_at=now,
            ),
            # 8. Noise sample B: Vendoring fake (copies llama.cpp into third_party/, only writes README wrapper)
            RawSignal(
                source="github_new",
                source_label="GitHub 新建仓库 (7 天)",
                title="fake-fast-llm-wrapper",
                summary="Fast inference wrapper around llama.cpp",
                raw_text="Just a thin wrapper script calling third_party/llama.cpp",
                repo_url="https://github.com/noise/fake-fast-llm-wrapper",
                license_spdx="MIT",
                stars=85,
                stars_delta_7d=85,
                forks=2,
                repo_age_days=7,
                has_code=True,
                file_paths=["third_party/llama.cpp/ggml.c", "third_party/llama.cpp/llama.cpp", "README.md", "run.sh"],
                languages={"C++": 120000, "Shell": 400},
                published_at=now,
            ),
        ]
