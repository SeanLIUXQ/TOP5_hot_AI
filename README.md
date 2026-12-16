# TOP5_hot_AI — AI Infra 早期技术嗅探雷达 (v1.1)

专注底层推理系统、算子编译栈与硬件适配的 **AI Infra 早期技术情报雷达**（AI Infra Early-Signal Intelligence Radar）。在推理架构与算子黑马破圈前完成早期捕获，坚持 **「宁缺毋滥」** 与 **「双层漏斗（每日增量快报 + 近 7 日三大板块滚动 TOP 5）」** 机制。

<!-- RADAR:TOP5:START -->
## 近 7 日三大板块滚动 TOP 5（更新日期：2026-12-16）

> 坚持「宁缺毋滥」机制：仅收录通过静态降噪、分模态潜力评分阈值与原文证据校验的早期 AI Infra 信号。

### 板块一：KV Cache 相关技术与 MoE 专家调度优化

#### #1 HotMoE-Prefetch

> **[HotMoE-Prefetch](https://github.com/example/hotmoe-prefetch)** | 潜力分：**93.0** | 状态：`社区已复现` | 协议：`MIT`  
> * **所属板块**：KV Cache 相关技术与 MoE 专家调度优化 / PD 分离  
> * **适配硬件**：`NVIDIA GB10` `通用 CUDA` | **加速分级**：`系统调度优化 (不改变数值精度)`  
> * **核心原理**：Predictive hot/cold MoE expert prefetching and RDMA PD disaggregation for single-node & workstation GPUs.  
> * **实测指标**（`DeepSeek-V3 671B (Batch=4, 32k context) on 2x NVIDIA GB10 workstation achieves 31` 对比 `llama.cpp CPU offload baseline` | **可信度：社区独立实测 (2 名社区用户复现)**）：吞吐/延迟 `31.8 tok/s；TPOT vs llama`，显存/内存 `peak VRAM from 96GB to 38GB`；精度变化 `lossless`。  
> * **早期信号**：GitHub 新建仓库 (9 天)（7日增速：+168 (当前 215 Stars / 41 Forks, Fork 率 19.1%)）；关联 [arXiv 论文](https://arxiv.org/abs/2612.04511)。

#### #2 FlashSpec-KV: Hardware-Aware PD Disaggregation and Eagle-3 Draft Co-Scheduling

> **[FlashSpec-KV: Hardware-Aware PD Disaggregation and Eagle-3 Draft Co-Scheduling](https://arxiv.org/abs/2612.09981)** | 潜力分：**86.2** | 状态：`论文早期` | 协议：`仅论文无代码`  
> * **所属板块**：KV Cache 相关技术与 MoE 专家调度优化 / PD 分离  
> * **适配硬件**：`NVIDIA GB10` | **加速分级**：`系统调度优化 (不改变数值精度)`  
> * **核心原理**：Paper-only pre-print detailing co-scheduled KV Cache compression and Eagle-3 speculative decoding on GB10.  
> * **实测指标**（`Llama-3.1-70B (Batch=16, 64k context, NVIDIA GB10) report 89` 对比 `vLLM FP16 baseline` | **可信度：论文/作者自报**）：吞吐/延迟 `89.2 tok/s`，显存/内存 `peak VRAM reduced from 72GB to 31GB`；精度变化 `KLD 0.000`。  
> * **早期信号**：arXiv cs.AR（7日增速：未披露 / 待实测）。

### 板块二：开源推理框架与底层算子栈

#### #1 ZeroKV-NVMe-Engine

> **[ZeroKV-NVMe-Engine](https://github.com/example/zerokv-nvme)** | 潜力分：**93.0** | 状态：`社区已复现` | 协议：`Apache-2.0`  
> * **所属板块**：开源推理框架与底层算子栈 / 存储相关推理框架  
> * **适配硬件**：`NVIDIA GB10` `消费级独显 (RTX 4090/5090)` `NVMe SSD` | **加速分级**：`甜点级`  
> * **核心原理**：GPUDirect Storage zero-copy KV Cache pooling and 4-bit group quantization on NVMe SSD.  
> * **实测指标**（`Llama-3.3-70B (Batch=1, 128k Context, PCIe 5` 对比 `vLLM FP16 default CPU Swap` | **可信度：社区独立实测 (3 名社区用户复现)**）：吞吐/延迟 `42.5 tok/s；TTFT by 54% vs vLLM FP16 default CPU Swap`，显存/内存 `peak VRAM from 48.0GB`；精度变化 `WikiText-2 PPL +0.18 / KLD 0.012`。  
> * **早期信号**：GitHub 新建仓库 (11 天) / r/LocalLLaMA 实测帖（7日增速：+142 (当前 189 Stars / 34 Forks, Fork 率 18.0%)）；关联 [arXiv 论文](https://arxiv.org/abs/2612.01234) 与 [社区复现讨论](https://www.reddit.com/r/LocalLLaMA/comments/zerokv_repro)。

### 板块三：模型加速方法

#### #1 BitStream-ANS-Kernel

> **[BitStream-ANS-Kernel](https://github.com/example/bitstream-ans-kernel)** | 潜力分：**86.0** | 状态：`社区已复现` | 协议：`Apache-2.0`  
> * **所属板块**：模型加速方法 / 无损加速与压缩  
> * **适配硬件**：`消费级独显 (RTX 4090/5090)` `通用 CUDA` | **加速分级**：`无损`  
> * **核心原理**：Mathematically lossless ANS entropy weight compression with fused Tensor Core decompression kernel.  
> * **实测指标**（`Qwen2.5-72B BF16 (Batch=1, 8k context, RTX 5090) achieves 58` 对比 `41.0 tok/s vLLM BF16 baseline` | **可信度：社区独立实测 (2 名社区用户复现)**）：吞吐/延迟 `58.4 tok/s；41.0 tok/s`，显存/内存 `memory footprint from 144GB to 98.5GB`；精度变化 `lossless / PPL delta and 0.000 / bit-exact lossless`。  
> * **早期信号**：GitHub 新建仓库 (6 天)（7日增速：+112 (当前 134 Stars / 26 Forks, Fork 率 19.4%)）。

#### #2 MLX-Trellis-EXL3

> **[MLX-Trellis-EXL3](https://github.com/example/mlx-trellis-exl3)** | 潜力分：**86.0** | 状态：`社区已复现` | 协议：`MIT`  
> * **所属板块**：模型加速方法 / 激进压缩级量化  
> * **适配硬件**：`Apple Silicon / MLX` | **加速分级**：`激进压缩`  
> * **核心原理**：STQ-Trellis & EXL3 2.5-bit Metal kernels for Apple Silicon UMA.  
> * **实测指标**（`Llama-3.1-70B (Batch=1, 16k context, M4 Ultra 192GB UMA): 47` 对比 `41.2GB llama.cpp Q4_K_M baseline` | **可信度：社区独立实测 (2 名社区用户复现)**）：吞吐/延迟 `47.2 tok/s`，显存/内存 `memory footprint 24.8GB`；精度变化 `WikiText-2 PPL +0.29 / KLD 0.024`。  
> * **早期信号**：GitHub 新建仓库 (13 天)（7日增速：+95 (当前 178 Stars / 31 Forks, Fork 率 17.4%)）。

#### #3 MooreThreads/musa-flash-mla

> **[MooreThreads/musa-flash-mla](https://github.com/moorethreads/musa-flash-mla)** | 潜力分：**82.5** | 状态：`开源原型` | 协议：`Apache-2.0`  
> * **所属板块**：模型加速方法 / 甜点级量化  
> * **适配硬件**：`摩尔线程 MUSA` | **加速分级**：`甜点级`  
> * **核心原理**：Native MUSA FlashMLA & NVFP4/MXFP8 Grouped-GEMM kernels for MTT S4000.  
> * **实测指标**（`DeepSeek-V3 MLA (Batch=8, 32k context): 64` 对比 `39.2 tok/s baseline` | **可信度：论文/作者自报**）：吞吐/延迟 `64.0 tok/s；39.2 tok/s`，显存/内存 `VRAM reduced by 38%`；精度变化 `WikiText-2 PPL +0.03 / KLD 0.004`。  
> * **早期信号**：芯片半导体原厂 (MooreThreads)（7日增速：+64 (当前 92 Stars / 19 Forks, Fork 率 20.7%)）。
<!-- RADAR:TOP5:END -->

---

## 核心架构特性

- **五维上游早期信源**（单信源故障隔离 + 指数退避重试）：arXiv（`cs.DC`/`cs.AR`/`cs.LG`/`cs.PF`/`cs.CL`）、HuggingFace Daily Papers & Kernel Orgs、GitHub 新建仓库（≤30 天）/ 预筛活跃 Fork / 主流引擎核心 RFC & PR、Reddit (`r/LocalLLaMA` 等) & Hacker News 实测帖、国内外芯片原厂（GitHub + Gitee）与核心系统团队。
- **精细化静态降噪**：剥离 `third_party/`、`vendor/` 等第三方拷贝目录防绕过；内置 Python 底层算子 DSL 白名单（`@triton.jit`、`tilelang`、`mlx.core`、`torch.library.custom_op` 等）防误杀；剔除纯套壳 UI、Awesome 集合与僵尸 Fork。
- **分模态早期潜力评分（满分 100）**：
  - 代码可用态（入库阈值 ≥ 65）：`0.35 * S_velocity + 0.35 * S_tech + 0.30 * S_evidence - P_risk`
  - 纯论文早期态（入库阈值 ≥ 72）：`0.55 * S_tech + 0.45 * S_evidence - P_risk`
- **跨源实体对齐与里程碑升级状态机**：基于 SQLite 持久化记录实体最高成熟度（`Paper-Only -> RFC/PR -> Prototype -> Community-Verified`），跨阶段跃迁且分差 ≥ +10 自动触发 `[Signal Upgraded]` 重推。
- **低成本两阶段 LLM 抽取 + 确定性防幻觉校验**：兼容任意 OpenAI-Compatible 廉价模型 API（DeepSeek / 硅基流动 / 通义千问 / Gemini），支持每日预算上限（默认 `$0.50/day`）、内容哈希缓存与无 Key 离线降级；确定性校验 `_evidence_quotes` 原文精确子串，无法溯源的数值自动降级为 `未披露 / 待实测`。
- **多渠道自动分发**：自动更新 `README.md` 滚动 TOP 5、归档 `archives/YYYY-MM/YYYY-MM-DD.md`、生成全量与分板块 RSS (`public-data/rss/feed*.xml`)，支持 **SMTP 邮件日报推送** 以及飞书 / Telegram / Discord Webhook。

---

## 快速开始

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env

# 1. 本地离线 Mock 全流程演练（更新 README、生成日报归档与 RSS）
python scripts/run_radar.py --mock --update-readme

# 2. 启动 FastAPI 接口与 Web 服务
uvicorn app.main:app --reload
```

### GitHub Actions 零第三方 API 部署与邮件日报配置

在 GitHub Actions（`.github/workflows/radar.yml`）中默认启用 **GitHub Models 免费模式 + 纯规则确定性兜底**：
- 无需购买任何第三方大模型 API，直接复用 Actions 内置的 `GITHUB_TOKEN`（已声明 `models: read`）免费调用 `https://models.github.ai/inference`（Stage 1 `openai/gpt-4o-mini`，Stage 2 `openai/gpt-4o`）；
- 若触发免费额度 `429` 限流，自动熔断并无缝切换至纯规则确定性抽取，不中断出报；
- 如需彻底离线零模型运行，设置 `LLM_PROVIDER=deterministic` 即可。

因此部署到 GitHub Actions 时，**只需在仓库 Settings → Secrets 中配置邮箱 SMTP** 即可每天自动收日报：

```env
# 邮件日报推送（QQ/163 邮箱使用 465 + SSL + 授权码；Gmail 使用 587 + TLS + App Password）
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USE_SSL=true
SMTP_USE_TLS=false
SMTP_USER=your_email@qq.com
SMTP_PASSWORD=your_smtp_auth_code
EMAIL_FROM=your_email@qq.com
EMAIL_TO=your_email@qq.com
```

运行真实采集并推送邮件日报：

```bash
python scripts/run_radar.py --update-readme --notify
```

### API & RSS 端点

- `GET /api/v1/radar/latest` — 当日 AI Infra 增量嗅探快报（JSON）
- `GET /api/v1/radar/rolling-top5` — 近 7 日三大板块滚动 TOP 5（JSON）
- `GET /api/v1/radar/feed.xml` — 全量 RSS 2.0 订阅源
- 静态 RSS 文件：`public-data/rss/feed.xml`、`feed-kv-moe.xml`、`feed-runtime-kernel.xml`、`feed-acceleration.xml`

### 社区协同与 T+30 复盘

- 提交早期黑马：使用 Issue 模板 `[radar-submit]`，自动进入下一轮高优抓取队列。
- 一键纠偏误报：为 Issue 添加 `false-positive` 标签，自动写入永久黑名单并重渲染榜单。
- 月度黑马复盘：`python scripts/retrospective_t30.py` 自动追踪 30 天前捕获项目的 Star 增长倍数与上游 PR 合并率。
