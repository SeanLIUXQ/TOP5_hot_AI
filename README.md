# TOP5_hot_AI — AI Infra 早期技术嗅探雷达 (v1.1)

专注底层推理系统、算子编译栈与硬件适配的 **AI Infra 早期技术情报雷达**（AI Infra Early-Signal Intelligence Radar）。在推理架构与算子黑马破圈前完成早期捕获，坚持 **「宁缺毋滥」** 与 **「双层漏斗（每日增量快报 + 近 7 日三大板块滚动 TOP 5）」** 机制。

- **在线看板（GitHub Pages）**：https://seanliuxq.github.io/TOP5_hot_AI/
- **RSS 订阅源**：https://seanliuxq.github.io/TOP5_hot_AI/feed.xml
- **JSON 数据**：https://seanliuxq.github.io/TOP5_hot_AI/data/rolling-top5.json

<!-- RADAR:TOP5:START -->
## 近 7 日三大板块滚动 TOP 5（更新日期：2027-01-01）

> 坚持「宁缺毋滥」机制：仅收录通过静态降噪、分模态潜力评分阈值与原文证据校验的早期 AI Infra 信号。

### 板块一：KV Cache 相关技术与 MoE 专家调度优化

#### #1 MXFP4-BP211: Zero-Overhead Progressive Bit-Plane Decomposition for Per-Request Precision Scaling on Unified-Memory Blackwell MoEs

> **[MXFP4-BP211: Zero-Overhead Progressive Bit-Plane Decomposition for Per-Request Precision Scaling on Unified-Memory Blackwell MoEs](https://arxiv.org/abs/2612.50342)** | 潜力分：**86.2** | 状态：`论文早期` | 协议：`仅论文无代码`  
> * **所属板块**：KV Cache 相关技术与 MoE 专家调度优化 / MoE 专家调度优化  
> * **适配硬件**：`通用 CUDA` | **加速分级**：`系统调度优化 (不改变数值精度)`  
> * **核心原理**：Serving trillion-parameter Mixture-of-Experts (MoE) models on unified-memory workstation clusters exposes a sharp bandwidth-versus-precision wall. On Kimi-K3.1-Pro (2.78T total / 104B active parameters, 1.35 TiB native MXFP4 experts), over   
> * **实测指标**（`未披露 / 待实测` 对比 `未披露 / 待实测` | **可信度：论文/作者自报**）：吞吐/延迟 `未披露 / 待实测`，显存/内存 `未披露 / 待实测`；精度变化 `lossless`。  
> * **早期信号**：arXiv cs.LG（7日增速：未披露 / 待实测）。

#### #2 Fenjue & Sharinga: Dual-Loop Verifiable Recursive Self-Improvement for Extreme Single-Stream and Multi-Concurrency LLM Serving

> **[Fenjue & Sharinga: Dual-Loop Verifiable Recursive Self-Improvement for Extreme Single-Stream and Multi-Concurrency LLM Serving](https://arxiv.org/abs/2612.50314)** | 潜力分：**79.3** | 状态：`论文早期` | 协议：`仅论文无代码`  
> * **所属板块**：KV Cache 相关技术与 MoE 专家调度优化 / MoE 专家调度优化  
> * **适配硬件**：`Apple Silicon / MLX` | **加速分级**：`系统调度优化 (不改变数值精度)`  
> * **核心原理**：Interactive reasoning and agentic tool chains make single-stream decoding latency as decisive as cluster throughput, yet production deployments still split bare-metal single-stream runtimes from general-purpose serving engines. We close thi  
> * **实测指标**（`未披露 / 待实测` 对比 `未披露 / 待实测` | **可信度：论文/作者自报**）：吞吐/延迟 `未披露 / 待实测`，显存/内存 `未披露 / 待实测`；精度变化 `lossless`。  
> * **早期信号**：arXiv cs.DC（7日增速：未披露 / 待实测）。

### 板块二：开源推理框架与底层算子栈

#### #1 Elastic Unified-Memory Co-Packing: Bidirectional KV-Sandbox Slab Swapping and Lifecycle-Aware Admission for Local AI Agent Fleets

> **[Elastic Unified-Memory Co-Packing: Bidirectional KV-Sandbox Slab Swapping and Lifecycle-Aware Admission for Local AI Agent Fleets](https://arxiv.org/abs/2612.47674)** | 潜力分：**79.2** | 状态：`论文早期` | 协议：`仅论文无代码`  
> * **所属板块**：开源推理框架与底层算子栈 / 存储相关推理框架  
> * **适配硬件**：`NVIDIA GB10` | **加速分级**：`系统调度优化 (不改变数值精度)`  
> * **核心原理**：Single-node unified-memory workstations such as NVIDIA DGX Spark (121 GiB) remove the PCIe wall between CPU and GPU, making it practical to co-locate an open-weights LLM with dozens or hundreds of stateful AI agent sandboxes. Yet stock engi  
> * **实测指标**（`未披露 / 待实测` 对比 `未披露 / 待实测` | **可信度：论文/作者自报**）：吞吐/延迟 `未披露 / 待实测`，显存/内存 `未披露 / 待实测`；精度变化 `未披露 / 待实测`。  
> * **早期信号**：arXiv cs.DC（7日增速：未披露 / 待实测）。

### 板块三：模型加速方法

#### #1 PinForge-QuasiQuant: GPU-Native DC-Centered Hadamard Lloyd-Max KV-Cache, Live 4K-16K transformers.Cache, and 36/36-Win Vector Compression

> **[PinForge-QuasiQuant: GPU-Native DC-Centered Hadamard Lloyd-Max KV-Cache, Live 4K-16K transformers.Cache, and 36/36-Win Vector Compression](https://arxiv.org/abs/2612.42842)** | 潜力分：**86.2** | 状态：`论文早期` | 协议：`仅论文无代码`  
> * **所属板块**：模型加速方法 / 无损加速与压缩  
> * **适配硬件**：`Apple Silicon / MLX` | **加速分级**：`无损`  
> * **核心原理**：Key-value (KV) caches dominate memory capacity and bandwidth during long-context LLM decoding. On real WikiText-2 prose, we identify an extreme static channel bias in Layer 0 keys of both Qwen/Qwen2.5-1.5B (99.95% DC mean energy vs 53.04% m  
> * **实测指标**（`未披露 / 待实测` 对比 `53.04` | **可信度：论文/作者自报**）：吞吐/延迟 `未披露 / 待实测`，显存/内存 `未披露 / 待实测`；精度变化 `未披露 / 待实测`。  
> * **早期信号**：arXiv cs.LG（7日增速：未披露 / 待实测）。

#### #2 eTorch-QNN: An Open and Extendable Low-Bit LLM Deployment Framework with ExecuTorch and QNN on Qualcomm NPUs

> **[eTorch-QNN: An Open and Extendable Low-Bit LLM Deployment Framework with ExecuTorch and QNN on Qualcomm NPUs](https://arxiv.org/abs/2612.40642)** | 潜力分：**79.2** | 状态：`论文早期` | 协议：`仅论文无代码`  
> * **所属板块**：模型加速方法 / 甜点级量化  
> * **适配硬件**：`骁龙 Hexagon NPU` | **加速分级**：`甜点级`  
> * **核心原理**：Deploying large language models on smartphones and automotive NPUs is bounded by memory capacity and decoding bandwidth, yet existing Qualcomm toolchains remain rigid toward emerging architectures and external quantized formats. We present   
> * **实测指标**（`未披露 / 待实测` 对比 `未披露 / 待实测` | **可信度：论文/作者自报**）：吞吐/延迟 `未披露 / 待实测`，显存/内存 `未披露 / 待实测`；精度变化 `未披露 / 待实测`。  
> * **早期信号**：arXiv cs.AR（7日增速：未披露 / 待实测）。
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
