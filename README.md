<div align="center">

# 📰 前沿论文情报站 · Paper Station

**一个会读懂你、越用越准的个人论文情报台。**

每天自动采集前沿论文 → 按**你的研究画像**个性化排名 → LLM 总结「对我的影响」→ 每晚 Top5 推送到邮箱/微信，并提供一座复古电报纸风格的阅读工作台（在文问答 · 中文机翻 · 一键调教画像）。

</div>

![三栏阅读台 · 随文问询](docs/screenshots/chat.png)

> 左「今日榜单」→ 中「阅读器」（评级 + 总结 +「对我的影响」）→ 右「随文问询」基于原文的 RAG 流式问答。

---

## 🆚 和普通「新闻总结 + 推送」有什么不同？

市面上多数「AI 日报」做的是**同一份 feed 推给所有人** + 固定规则排序。本项目的核心是 **个性化 + 自学习**：

| | 普通新闻总结 + 推送 | 📰 Paper Station |
|---|---|---|
| 排序依据 | 时间 / 热度等**静态规则**，人人一样 | **画像感知**：`相关性 = cosine(论文向量, 你的画像质心)`，占综合分最高权重 |
| 跨语言 | 关键词匹配，中英不通 | **BGE-M3 语义向量**，中文画像 ↔ 英文论文直接对齐 |
| 会不会变聪明 | 不会，今天和半年后一个样 | **反馈闭环**：你打开/提问/批注/喜欢/忽略都会回流，画像每天自动重建 |
| 数据 | 推完即弃 | **持久化 SQLite 不断积累**：论文/向量/评分/反馈/画像越攒越厚 |
| 读论文 | 给个链接 | 阅读台：评级 + 总结 + 影响 + **基于原文的 RAG 问答** + 中文机翻 |
| 没有 API key | 用不了 | **全链路优雅降级**，最小安装也能跑通 |

> 一句话：它不是把信息**推给你**，而是不断**学着懂你**。👇

---

## 🔁 画像与数据库：越用越准的数据飞轮

这是和「静态日报」最本质的差别——**你的每一次使用都在喂养画像**：

```
        你 打开 · 提问 · 批注 · ♥喜欢 · ✕忽略
                       │
                       ▼
        feedback_events（带符号 + 近期衰减写库）
                       │
                       ▼
   画像质心 = (1-α)·显式兴趣  +  α·行为反馈        ← 越用越懂你
                       │
                       ▼
            明天的 Top5 更贴合你 ───┐
                       ▲             │   每天 21:30 自动重建
                       └─────────────┘
```

**画像有两个输入：**

- ✍️ **显式兴趣** —— `backend/profile/interests.md`（可在前端 ⚙ 画像 里随时编辑），按主题分段、权重高于笔记。
- 🖐️ **行为反馈** —— 自动埋点的隐式信号，带符号、按近期衰减聚合成「行为质心」融进画像：

  | 行为 | 触发 | 权重 |
  |---|---|---|
  | `like` 喜欢 | 阅读器按钮 | **+3.0** |
  | `annotate` 批注 | 创建批注 | +2.0 |
  | `ask` 提问 | 在文问答 | +1.0 |
  | `open` 打开 | 进入阅读器 | +0.5 |
  | `dismiss` 不感兴趣 | 阅读器按钮 | **−3.0**（把画像推开）|

实测效果：把一篇原本最不相关的论文「喜欢」3 次并重建画像，它的相关性从 **0.465 → 0.710** —— 画像确实被你的行为拉动了。

> 相关实现：`app/profile/builder.py`（`_blend_behavior`）、`app/feedback/recorder.py`、`app/persistence/store.py`（`get_feedback_aggregate`）。

---

## ✨ 核心创新

- 🎯 **画像感知排名** —— 综合分 = 相关性(0.35) + 热度(0.20) + 权威(0.15) + 时效(0.15) + 新颖(0.15)；其中相关性是 `cosine(论文向量, 画像质心)`，是唯一吃画像、且权重最高的维度。`app/ranking/scorer.py` · `weights.py`
- 🌐 **BGE-M3 跨语言语义向量** —— 中文写的兴趣能匹配英文论文（实测中文兴趣↔英文同义标题 `cos≈0.82` vs 无关 `0.34`）。模型缺失时自动降级为哈希伪向量，接口不变。`app/embeddings/embedding_service.py`
- 🥈 **两段式 LLM 重排** —— 便宜的余弦负责**召回**（把候选缩到 shortlist），贵的 LLM 画像感知自评负责**精排**：`相关性 = (1-β)·余弦 + β·LLM自评`（β=0.6）。`scorer.rescore_with_llm`
- 🔁 **反馈闭环** —— 见上文飞轮，唯一让画像「自己变准」的机制。
- 🗄️ **持久化 SQLite** —— `papers / embeddings / summaries / impacts / scores / digests / annotations / feedback_events / user_profile …` 一应俱全，字段刻意对齐未来 Postgres + pgvector 迁移。`app/persistence/schema.py`
- 💬 **阅读台三件套** —— 基于原文的 **RAG 流式问答**（向量 0.55 + BM25 0.45 混合检索）、**中文机翻**（缓存）、**批注**。`app/rag/` · `app/analysis/translator.py`
- 🪂 **全链路优雅降级** —— 无 LLM key → 抽取式摘要；无 `sentence-transformers` → 哈希向量；某采集源失败 → 跳过。最小安装即可端到端跑通。

---

## 🏛️ 架构与数据流

```
采集  arXiv · HuggingFace · GitHub · 大厂博客 · X(可选)
  │   去重合并（canonical_id + 标题模糊匹配）
  ▼
正文增强（ar5iv / readability / GitHub README）
  │
  ├──► BGE-M3 向量化 ──┐
  │                     ▼
  │         画像感知打分   relevance = cosine(论文, 画像质心)   ◄── 你的画像
  │         ＋ 热度 / 权威 / 时效 / 新颖
  │                     │
  ▼  （仅 Top-N，控成本）│
LLM 总结 + 「对我的影响」 │
  │                     ▼
  └──────► 两段式重排（余弦召回 + LLM 精排）
                        │
                        ▼
                 每日 Top5 Digest ──► 📧 邮件  ＋  💬 微信  ＋  🖥️ 站内阅读台
```

编排入口：`backend/app/services/pipeline_service.py`（`PipelineService.run()`）。

---

## 🖥️ 界面 showcase

复古**牛皮纸 / 打字机 / 邮戳**电报纸风：kraft/sepia/ink 配色、Courier Prime + Special Elite 字体、霉斑水渍纹理、film-grain 噪点、双线分隔、装订孔、红色「TOP 5」橡皮戳。

### 阅读器 · 评级 + 总结 + 对我的影响
左侧情报评级五维条，「电讯摘要」结构化呈现方法/结果/贡献，「对我的影响」红框个性化分析，并有 **♥喜欢 / ✕不感兴趣** 一键调教画像。

![阅读器](docs/screenshots/reader.png)

### 随文问询 · 基于原文的 RAG 流式问答
右栏对当前论文提问，SSE 流式回答并带 `[序号]` 原文出处角标；在中栏原文**划选文字可「✎ 就此提问」**（见顶部首图）。

### 研究画像 · 一键调教
⚙ 画像 面板：查看关键词与反馈累计、直接编辑显式兴趣、保存即重建画像。

![画像编辑器](docs/screenshots/profile.png)

> 前端：`web/app/page.tsx` 三栏（`PaperList` 榜单 / `Reader` 阅读器 / `ChatPanel` 问询）+ `DigestHeader` + `ProfilePanel`。

---

## 🚀 快速开始

> 端口：API **:8077**、前端 **:3000**（`web/next.config.mjs` 把 `/api/*` 同源代理到后端）。

### 1️⃣ 后端

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # 最小可跑；BGE-M3 等重型依赖见注释

cp .env.example .env                    # 填 LLM_API_KEY（DeepSeek）；其余可留空降级
cp profile/interests.example.md profile/interests.md   # 写入你的研究兴趣（驱动个性化排名；该文件已 gitignore）
# 可选：启用 BGE-M3 语义向量（~2GB，含 torch），跨语言相关性质量大幅提升
pip install "sentence-transformers>=3.0" && python scripts/reembed.py

python scripts/run_once.py              # 跑一次完整流水线，打印 Top5（首次较慢）
uvicorn app.api.server:app --host 127.0.0.1 --port 8077   # 启动 API（调度默认关闭）
```

### 2️⃣ 前端

```bash
cd web
npm install
npm run dev        # 打开 http://localhost:3000
```

> 🪂 没有任何 key 也能跑：无 LLM → 抽取式摘要，无 BGE-M3 → 哈希向量。先体验，再逐步配齐。

---

## 📥 采集源

| 源 | 接入 | 说明 |
|---|---|---|
| arXiv | 官方 Atom API | 免 key，按 `ARXIV_CATEGORIES` 拉近 `COLLECT_LOOKBACK_HOURS` 小时 |
| HuggingFace | Daily Papers API | 自带 upvotes/comments 热度，复用 arXiv id 自动去重合并 |
| GitHub | Search API | 近期新建、按 star 排序的 AI 仓库；配 `GITHUB_TOKEN` 提限额 |
| 大厂博客 | RSS | OpenAI / Anthropic / Google / DeepMind / Meta；`BLOG_FEEDS` 可覆盖，失效自动跳过 |
| X.com | 尽力 + 降级 | 默认关闭（`ENABLE_X`）；接入点见 `collectors/x_collector.py` |

---

## 📤 推送

- 📧 **邮件** —— 配 `SMTP_*` + `EMAIL_TO`，发送牛皮纸风 HTML 日报。
- 💬 **微信** —— `SERVERCHAN_KEY`（Server酱）和/或 `WECOM_WEBHOOK`（企业微信群机器人），任一成功即算成功。
- 🖥️ **站内** —— 始终持久化到 `digests` 表（前端「电报纸头版」渲染）+ 本地归档 Markdown。

> 想先验证推送链路：`python scripts/push_now.py`（推送**最新已有**日报，不重新采集分析）。

---

## 🛠️ 脚本（`backend/scripts/`，在 `backend/` 下运行）

| 脚本 | 用途 |
|---|---|
| `run_once.py` | 跑一次完整流水线并打印 Top5。`--push` 推送、`--limit N` 控分析量、`--no-enrich` 跳全文、`--rebuild-profile`、`--reembed` |
| `reembed.py` | 切换向量模型（如哈希→BGE-M3）后全量重嵌入，清除混存向量；`--force` |
| `push_now.py` | 推送最新已有日报（邮件 + 微信）并归档，不重新采集 |
| `run_scheduler.py` | 常驻 APScheduler：白天增量采集、每晚 Top5 + 推送 |
| `capture_readme_shots.py` | 给 README 抓界面截图（截图前自动中性化隐私信息） |

> 生产定时也可用 `backend/deploy/com.paperstation.daily.plist`（macOS LaunchAgent，22:00 `run_once.py --push`）。

---

## 🔌 API 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 状态 + LLM 可用性 + 向量签名/计数 |
| GET | `/api/digests/latest` · `/{date}` · `/dates` | 日报 |
| GET | `/api/papers` · `/{id}` · `/{id}/content?lang=zh\|en` | 榜单 / 详情 / 阅读器正文（懒抓+懒翻译，记 `open`）|
| POST | `/api/chat` | **SSE** 流式问答（`sources→delta*→done`，记 `ask`）|
| GET/POST/PATCH/DELETE | `/api/annotations…` | 批注（创建记 `annotate`）|
| POST/GET | `/api/feedback` · `/recent` | 记录 like/dismiss/open/ask/annotate |
| GET/PUT/POST | `/api/profile` · `/interests` · `/rebuild` | 查看 / 编辑兴趣 / 重建画像 |

---

## ⚙️ 关键配置（`backend/app/utils/config.py`，可被 `.env` / 环境变量覆盖）

| 类别 | 键（默认值） |
|---|---|
| 排名权重 | `RANK_W_RELEVANCE=0.35` · `ENGAGEMENT=0.20` · `AUTHORITY=0.15` · `RECENCY=0.15` · `NOVELTY=0.15` · `RANK_LLM_RELEVANCE_BLEND=0.6` |
| 画像 | `PROFILE_INTEREST_WEIGHT=3.0` · `PROFILE_NOTE_HALFLIFE_DAYS=120` · `PROFILE_BEHAVIOR_WEIGHT=0.3` · `PROFILE_FEEDBACK_HALFLIFE_DAYS=30` · `PROFILE_AUTO_REBUILD=true` |
| 反馈 | `FEEDBACK_WEIGHTS={open:0.5, ask:1, annotate:2, like:3, dismiss:-3}` |
| 分析 | `ANALYZE_SHORTLIST_SIZE=12` · `DIGEST_TOP_N=5` |
| LLM | `LLM_MODEL=deepseek-v4-pro` · `LLM_TEMPERATURE=0.3`（OpenAI 兼容，换 `.env` 即可切提供商）|
| 向量 | `EMBEDDING_MODEL=BAAI/bge-m3` · `EMBEDDING_DIM=1024` |
| 调度/推送 | `DIGEST_PUSH_HOUR=22` · `COLLECT_HOURS=9,15,21` · `SMTP_*` · `SERVERCHAN_KEY` · `WECOM_WEBHOOK` |

---

## 🧪 测试

```bash
cd backend && source .venv/bin/activate
pytest -q                                   # 100 用例（unit / integration markers）
pytest --cov=app --cov-report=term-missing  # 覆盖率
```

> 单测默认走哈希向量兜底（`EMBEDDING_FORCE_FALLBACK`），快且确定，不加载 2GB 模型。

---

## 📁 目录结构

```
backend/
  app/
    collectors/   采集源适配（arxiv/hf/github/blog/x）
    pipeline/     去重 / 正文增强 / 分块
    embeddings/   BGE-M3 向量 + 余弦（含哈希降级）
    profile/      画像构建（兴趣 + 行为质心）
    feedback/     反馈埋点（永不阻断请求）
    ranking/      综合打分 + 两段式重排 + 权威先验
    analysis/     总结 / 影响 / 翻译 / 标签 + LLM 客户端
    digest/       渲染 + 本地归档 + 调度 + 推送
    persistence/  SQLite schema 与单一 Store 网关
    api/          FastAPI server / 路由 / DTO / 依赖
    services/     pipeline_service 编排
    models/       frozen dataclass 领域模型
  profile/        interests.md（显式兴趣）+ notes/
  scripts/        可运行脚本
web/
  app/            三栏首页 + 全局牛皮纸主题
  components/     DigestHeader / PaperList / Reader / ChatPanel / ProfilePanel
  lib/            api 客户端 / 类型 / 格式化
```

技术栈：**后端** FastAPI · SQLite · sentence-transformers(BGE-M3) · DeepSeek(via openai SDK) · APScheduler；**前端** Next.js 15 · React 19 · Tailwind。

---

## 🗺️ 现状与路线图

**已落地** ✅　采集流水线 · 画像感知排名 · BGE-M3 跨语言向量 · 两段式 LLM 重排 · 反馈闭环 · 三栏阅读台 · RAG 问答 · 中文机翻 · 邮件/微信推送 · 可编辑画像。

**下一步** 🔜　批注前端层（高亮/便签/画笔/框选）· md/pdf/docx 导出 · X 采集接入 · 反馈驱动的 LTR 排名 · Postgres + pgvector。

---

## 📌 备注

- 本目录是独立 git 仓库；`.env` 已忽略，**密钥一律走环境变量**，请勿提交。
- LLM 为 OpenAI 兼容接口，改 `.env` 的 `LLM_BASE_URL` / `LLM_MODEL` 即可切换提供商。
