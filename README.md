# 服务档案 · 企业知识库智能问答与工单处理 Agent

> 独立开发的 RAG × Agent 演示项目：制度问答必须带原文引用；创建、审批工单先暂停等待人工确认；确认后才调用业务工具，全过程可在证据夹与终端轨迹中回看。

![local tests](https://img.shields.io/badge/local%20tests-7%20passed-165DFF)
![Python](https://img.shields.io/badge/Python-3.11--3.13-3776AB)
![UI](https://img.shields.io/badge/UI-dark--first-0F172A)
[![在线演示](https://img.shields.io/badge/online%20demo-jym--1.github.io%2Fxm2-165DFF)](https://jym-1.github.io/xm2/)

## 演示视频

### Web 端

[![Web 端演示](docs/videos/web-demo-preview.gif)](docs/videos/web-demo.mp4)

[播放完整演示](https://jym-1.github.io/knowledge-desk-agent/)  约 1 分 13 秒 · 画面内字幕· 

[源码 docs/index.html](docs/index.html)（含模型调用、Web 与小程序三段视频、章节跳转与逐段解析）。

| 时间 | 内容 |
| --- | --- |
| 00:00 | 深色 / 浅色主题切换 |
| 00:06 | 制度问答、引用卡片、证据夹、工作流与终端轨迹 |
| 00:18 | 低置信度拒答与回答反馈 |
| 00:24 | 创建工单、人工确认、进入待审批 |
| 00:32 | 工单审批、处理中、已解决、关闭 |
| 00:40 | 新建工单、驳回、搜索与我的工单 |
| 00:48 | 文本 / 文件入库、检索、重建索引、删除文档 |
| 01:00 | 服务看板、主题切换与收尾 |

### 微信小程序

[![微信小程序演示](docs/videos/miniprogram-demo-preview.gif)](docs/videos/miniprogram-demo.mp4)

[播放完整 演示](https://jym-1.github.io/knowledge-desk-agent/)· 约 1 分 05 秒 · 微信开发者工具实录（356×760 原始画面，成品 712×1520）

| 时间 | 内容 |
| --- | --- |
| 00:00 | 小程序首页、能力说明与新会话 |
| 00:06 | 年假制度问答，回答逐条标注 `[n]` |
| 00:12 | 证据夹：引用原文、相关度、6 步工作流节点与终端式处理轨迹 |
| 00:22 | 低置信度拒答与「有帮助」反馈 |
| 00:30 | 创建工单：橙色待人工确认卡片与确认执行 |
| 00:38 | 工单调度：审批通过、标记处理中、标记已解决 |
| 00:50 | 新建工单表单、待审批筛选与全部列表 |
| 00:58 | 运行状态：后端健康、知识规模、可用工具 |

## 项目速览

| 维度 | 内容 |
| --- | --- |
| 项目角色 | 独立开发：RAG 检索、Agent 工作流、业务工具、Web 演示、微信小程序与测试 |
| 业务场景 | 制度查询 → 引用溯源 → 工单创建/审批 → 人工确认 → 事件回看 |
| 核心架构 | RAG + LangGraph StateGraph + Function Calling + 持久化人工确认 |
| 安全与风险 | 引用校验、低置信度拒答、写操作人工确认、提示注入防护、参数化 SQL、前端转义 |
| 稳定性 | 检索重试、LLM / embedding 回退、Chroma 回退、待确认操作跨刷新恢复 |
| 技术栈 | Python 3.11–3.13 · FastAPI · LangGraph · LangChain Text Splitters · Chroma · SQLite · 原生 Web · 微信小程序 |
| 交付验证 | 7 项自动化测试 · 浏览器端到端走查 · 4 个 Web 视图 · 3 个小程序页面 · 3 段演示视频 |

**项目成果**：完成可运行、可复现的企业知识库 Agent 原型，支持引用溯源、工具协同、人工确认、工单审批与看板统计。默认离线 Mock，无需 API Key 即可完整演示。

项目定位是场景验证与演示：不连接真实 OA / ITSM / 微信服务端；知识库为内置示例制度，身份与审批角色为演示配置。

## 核心能力

- **引用可追溯**：检索结果统一转成带编号的 citation，回答中的 `[n]` 可展开查看文档、章节、原文片段与相关度；回答生成后还会校验引用是否有效、是否被依据支撑。
- **可恢复的人工接管**：创建工单、审批工单等写操作不直接执行，而是生成落库的 `pending_action`；用户确认后才调用工具，刷新页面或从 Web 切到小程序仍可继续。
- **LangGraph 工作流**：`prepare → classify → retrieve / extract / query / approve → compose → validate → retry → finalize`，全局状态中保留意图、计划、引用、重试次数与待确认动作。
- **Function Calling 工具**：以 OpenAI tools 格式声明 5 个业务工具，统一返回 `ok / tool / data / summary / duration_ms`，读操作与写操作分开展示。
- **低置信度拒答**：知识问答在置信度不足或引用无效时最多扩展检索 2 次；仍无依据则明确说明并建议转人工，不编造制度。
- **双模式模型**：默认离线 Mock（规则意图识别 + 抽取式带引用回答）；也可通过 OpenAI / Anthropic 兼容协议接入 DeepSeek、Qwen、Moonshot、Ollama 或 Claude 网关，失败自动回退，演示不会中断。
- **多级降级**：Chroma 初始化失败回退本地 JSON 向量库；embedding 服务失败回退中文哈希向量；LLM 失败回退抽取式回答。
- **工单闭环与审计**：待审批 → 已通过 / 已驳回 → 处理中 → 已解决 → 已关闭；每次状态变化写入 `ticket_events`，详情页可回看完整处理记录。
- **双端演示与主题**：Web 端 4 个视图、小程序端 3 个页面；Web 默认深蓝深色并可切换浅色，小程序同步深色；工作流节点、终端式轨迹、引用面板与主色光标均已实现。
- **质量反馈与看板**：回答「有帮助 / 需改进」入库，看板统计引用覆盖率、低置信度、平均响应、意图分布与工单流转。

**规模数字**：10 篇制度 · 62 个分块 · 5 个工具 · 4 个 Web 视图 · 3 个小程序页面 · 7 项测试 · 2 套主题。

## 演示路径

以下为建议的 3 分钟本地演示路径；Web 与微信小程序的完整录屏见上方「演示视频」，截图为实际运行画面。

| 时间 | 场景 | 展示点 | 入口 |
| --- | --- | --- | --- |
| 00:00 | 首页与主题 | 深蓝深色默认、右上角切换浅色、运行状态 | `/` |
| 00:15 | 制度问答 | 引用 `[n]`、来源卡片、低对比长文本 | 智能问答 |
| 00:45 | 低置信度拒答 | 两次扩展检索、无依据拒答、不编造 | 智能问答 |
| 01:00 | 创建工单 | 要素抽取、橙色待确认、确认后执行 | 智能问答 |
| 01:25 | 工单审批 | 待审批 → 已通过 → 处理中 → 已解决 | 工单调度 |
| 01:50 | 知识入库 | 文本 / 文件入库、混合检索、重建索引 | 知识档案 |
| 02:15 | 可观测性 | 工作流节点、终端式轨迹、反馈与看板 | 证据夹 / 服务看板 |
| 02:40 | 小程序 | 问答、人工确认、工单审批 | `miniprogram/` |

试试这几个问题：

```text
年假有多少天？怎么计算？
差旅住宿和交通标准是多少？
采购 5 万元以上的设备需要走什么流程？
财务部三楼打印机坏了，帮我报修
公司年会有抽奖奖品吗？
```

## 界面

| 智能问答 | 证据夹与工作流 |
| --- | --- |
| ![智能问答](docs/screenshots/01-chat-overview.jpg) | ![证据夹与工作流](docs/screenshots/04-evidence-flow.jpg) |
| **工单调度** | **服务看板** |
| ![工单调度](docs/screenshots/02-tickets-board.jpg) | ![服务看板](docs/screenshots/03-dashboard.jpg) |

## 架构

```mermaid
flowchart LR
    U[Web 演示 / 微信小程序] --> A[FastAPI API 层]
    A --> S[会话与消息持久化]
    A --> G[LangGraph Agent]
    G --> I[意图识别]
    I -->|知识问答| R[混合检索]
    I -->|创建工单| E[要素抽取]
    I -->|查询 / 审批| Q[工具查询与状态校验]
    R --> V[带引用回答]
    V --> C[依据与引用校验]
    C -->|未通过| R
    C -->|通过| F[收尾]
    E --> H[人工确认 pending_action]
    Q --> H
    H -->|确认| T[Function Calling 工具]
    T --> DB[(SQLite 工单 / 事件 / 反馈)]
    R --> VS[(Chroma 或本地向量库)]
    S --> DB
```

执行路径：

1. API 接收消息，写入会话与用户消息；读取最近 6 轮历史用于上下文与检索改写。
2. Agent 识别意图：知识问答进入检索；创建工单进入要素抽取；查询 / 审批进入工具查询与状态校验。
3. 知识问答按「检索 → 生成 → 校验」执行；引用或置信度不通过时扩大检索重试，最多 2 次；仍失败则拒答。
4. 写操作生成待确认动作并落库；`/api/chat/confirm` 确认后才调用工具，同时写入工单与 `ticket_events`，历史消息中的按钮随状态失效。
5. Web / 小程序展示引用、工作流节点与终端式轨迹；反馈与统计进入看板。

## 关键技术实现

| 技术难点 | 实现方式 | 关键代码 |
| --- | --- | --- |
| 引用约束与低置信度拒答 | citation 编号绑定原文；校验引用有效性；失败扩大检索重试；无依据拒答 | [rag.py](app/core/rag.py) · [graph.py](app/agent/graph.py) |
| 混合检索与答案选择 | 向量相似度 + 关键词 + 句级相关 + IDF + 数值条件匹配；FAQ 按问答块抽取 | [rag.py](app/core/rag.py) · [llm.py](app/core/llm.py) |
| LangGraph 状态机 | StateGraph 条件边维护意图、计划、引用、重试与待确认动作 | [graph.py](app/agent/graph.py) · [state.py](app/agent/state.py) |
| 可恢复的人工确认 | `pending_actions` 持久化；确认 API 执行工具；消息状态回写 | [service.py](app/agent/service.py) · [conversation_service.py](app/services/conversation_service.py) |
| Function Calling 工具 | OpenAI tools 规格 + 工具注册表；读写工具统一返回结构 | [tools.py](app/agent/tools.py) · `/api/tools` |
| 工单状态机与事件审计 | 状态流转约束；`ticket_events` 记录创建、审批、处理、关闭 | [ticket_service.py](app/services/ticket_service.py) |
| 双模式 LLM | Mock 规则识别 + 抽取式回答；OpenAI 兼容模型；失败回退 | [llm.py](app/core/llm.py) |
| 多级降级 | Chroma → 本地 JSON；API embedding → 中文哈希；LLM → Mock | [vectorstore.py](app/core/vectorstore.py) · [embeddings.py](app/core/embeddings.py) |
| 可观测性界面 | 引用证据夹、工作流节点、终端式处理轨迹、反馈与看板 | [app.js](app/static/app.js) · [style.css](app/static/style.css) |

设计取舍：

- **默认 Mock，而不是强依赖模型**：保证无 API Key、无外网也能复现演示；真实 LLM 通过 OpenAI 兼容协议接入，失败自动回退，避免演示中断。
- **本地哈希向量，而不是默认下载模型**：首启即可检索；生产环境建议替换为真实 embedding + 重排模型。
- **`pending_actions`，而不是 `interrupt()`**：待确认动作落库，刷新页面或换端后仍可继续，也方便工单中心审计；长事务与检查点可扩展为 LangGraph checkpointer + `interrupt()`。
- **抽取式回答兜底**：Mock 模式优先给出可核对的原文句子；真实 LLM 回答未通过引用校验时也会回退到抽取式回答，宁可少说，不编造。
- **演示身份**：请求头与固定审批角色仅用于场景验证，不替代真实的 SSO / RBAC。

## 工程化与验证

- **自动化测试**：7 项冒烟测试，覆盖健康检查、知识索引、引用与轨迹、低置信度拒答、创建工单 → 人工确认 → 审批 → 事件审计、工单查询、文本入库与检索、反馈与看板。
- **浏览器走查**：已在桌面与移动宽度实际走通问答、证据夹、低置信度拒答、人工确认、工单审批、新建工单、知识入库、主题切换与看板。
- **主题验证**：深色 / 浅色两套主题均已检查；小程序端已同步深色配色，并在微信开发者工具模拟器中完成端到端走查与录屏。
- **数据隔离**：测试使用临时目录与本地向量库，不污染 `data/`。
- **交付边界**：仓库未配置 GitHub Actions / Docker；静态演示页由 GitHub Pages 托管（https://jym-1.github.io/xm2/），Web 与小程序演示视频也可本地复现。

运行测试：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 快速开始

### 环境

- Python **3.11 – 3.13**（推荐 3.13；Python 3.14 下部分 Chroma 依赖可能无预编译 wheel）
- Windows / macOS / Linux

### 本地启动

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

macOS / Linux 将激活命令替换为 `source .venv/bin/activate`。已有 `.venv` 时可直接运行：

```powershell
.\.venv\Scripts\python.exe run.py
```

打开：

- Web 演示：<http://127.0.0.1:8000>
- 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>

如果 8000 端口已被其他项目占用，可临时换端口：

```powershell
$env:KB_PORT=8123; python run.py
```

首次启动会自动建表、索引 `data/docs/` 下的 10 篇制度（62 个分块），并生成 7 张不同状态的演示工单。

### 重置演示数据

先停服务，再清理运行时文件；下次启动会重新索引并生成演示工单：

```powershell
Remove-Item -Recurse -Force data\app.db, data\app.db-shm, data\app.db-wal -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force data\chroma, data\local_vectors.json, data\uploads -ErrorAction SilentlyContinue
python run.py
```

### 切换真实大模型

复制配置样例：

```powershell
Copy-Item .env.example .env
```

macOS / Linux 使用 `cp .env.example .env`。

DeepSeek：

```dotenv
KB_LLM_PROVIDER=deepseek
KB_LLM_API_KEY=sk-xxxxxxxx
KB_LLM_MODEL=deepseek-chat
```

Anthropic / Claude（或兼容网关）：

```dotenv
KB_LLM_PROVIDER=anthropic
KB_LLM_API_KEY=sk-ant-xxxxxxxx
KB_LLM_BASE_URL=https://api.anthropic.com/v1
KB_LLM_MODEL=claude-sonnet-5
```

本地 Ollama：

```dotenv
KB_LLM_PROVIDER=ollama
KB_LLM_BASE_URL=http://localhost:11434/v1
KB_LLM_MODEL=qwen2.5:7b
```

支持预设 `openai / deepseek / qwen / moonshot / zhipu / ollama / anthropic / custom`；配置不完整时自动回退 Mock。

默认使用内置中文哈希向量；切换真实 embedding：

```dotenv
KB_EMBEDDING_PROVIDER=openai
KB_EMBEDDING_MODEL=text-embedding-3-small
KB_EMBEDDING_BASE_URL=https://api.openai.com/v1
KB_EMBEDDING_API_KEY=sk-xxxxxxxx
```

切换 embedding 维度后需要重建索引。向量库由 `KB_VECTOR_STORE=auto|chroma|local` 控制，Chroma 失败会自动回退本地 JSON。

### 微信小程序

源码在 [`miniprogram/`](miniprogram/)，包含问答、工单、运行状态三个页面。

1. 启动后端（默认 `http://127.0.0.1:8000`）；
2. 微信开发者工具导入 `miniprogram/`，填入自己的小程序 AppID；
3. 确认 [`miniprogram/utils/config.js`](miniprogram/utils/config.js) 中的 `baseUrl` 指向后端；
4. 「详情 → 本地设置」勾选「不校验合法域名、web-view、TLS 版本以及 HTTPS 证书」；
5. 真机预览时把 `127.0.0.1` 改成电脑局域网 IP，并放行防火墙端口。

更多步骤见 [miniprogram/README.md](miniprogram/README.md)。

> 已在 Windows 微信开发者工具（基础库 3.18.1）中导入并完成端到端走查：问答 / 引用证据夹 / 低置信度拒答 / 人工确认建单 / 审批与状态流转 / 新建工单 / 筛选 / 运行状态。演示视频即由模拟器实录；自动化脚本见 [.recording/mini/](.recording/mini/)。

## 项目结构

```text
.
├── app/
│   ├── api/                 # FastAPI 路由：chat / knowledge / tickets / system
│   ├── agent/
│   │   ├── graph.py         # LangGraph 状态机
│   │   ├── state.py         # AgentState 与任务拆解
│   │   ├── tools.py         # Function Calling 工具注册表
│   │   ├── formatters.py    # 工单文本格式化
│   │   └── service.py       # 单轮执行、人工确认、持久化
│   ├── core/
│   │   ├── rag.py           # 文档解析、分块、混合检索、引用
│   │   ├── llm.py           # Mock / OpenAI 兼容双模式
│   │   ├── embeddings.py    # 本地中文哈希向量 / API embedding
│   │   └── vectorstore.py   # Chroma / 本地 JSON 双后端
│   ├── services/            # 会话、消息、工单、事件、反馈
│   ├── db/database.py       # SQLite schema 与访问
│   ├── static/              # Web 演示页
│   ├── config.py            # 环境变量与预设
│   ├── demo_seed.py         # 演示工单
│   └── main.py              # FastAPI 入口
├── data/docs/               # 10 篇内置企业制度
├── miniprogram/             # 微信小程序端
├── tests/test_smoke.py      # 自动化冒烟测试
├── docs/screenshots/        # 界面截图
├── requirements.txt
├── .env.example
└── run.py
```

## 工具目录

| 工具 | 类型 | 人工确认 | 说明 |
| --- | --- | --- | --- |
| `search_knowledge` | 读 | 否 | 检索知识库，返回引用与相关度 |
| `create_ticket` | 写 | 是 | 抽取并创建工单，确认后进入待审批 |
| `query_ticket` | 读 | 否 | 按工单号或提交人查询 |
| `approve_ticket` | 写 | 是 | 通过 / 驳回待审批工单 |
| `update_ticket_status` | 写 | 是 | 处理中 / 已解决 / 已关闭 |

工具统一返回：

```json
{"ok": true, "tool": "search_knowledge", "data": {}, "summary": "...", "duration_ms": 18}
```

规格可通过 `GET /api/tools` 查看，工具实现位于 [tools.py](app/agent/tools.py)。

## API 与身份

<details>
<summary>展开 API 列表</summary>

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/chat` | 发送消息，返回回答、引用、轨迹、待确认动作 |
| POST | `/api/chat/confirm` | 确认 / 取消待执行写操作 |
| GET | `/api/chat/history/{session_id}` | 会话历史 |
| GET | `/api/sessions?user_id=` | 会话列表 |
| DELETE | `/api/sessions/{id}` | 删除会话 |
| POST | `/api/feedback` | 回答反馈 |
| GET | `/api/knowledge/documents` | 文档列表与统计 |
| POST | `/api/knowledge/text` | 文本入库 |
| POST | `/api/knowledge/upload` | 文件上传入库（8MB 限制） |
| DELETE | `/api/knowledge/documents/{id}` | 删除文档及向量 |
| POST | `/api/knowledge/reindex` | 重建内置文档索引 |
| GET | `/api/knowledge/search?q=` | 检索预览 |
| GET | `/api/tickets` | 工单列表（status / category / requester / q） |
| GET | `/api/tickets/{code}` | 工单详情与事件 |
| POST | `/api/tickets` | 人工创建工单 |
| POST | `/api/tickets/{code}/approve` | 审批（通过 / 驳回） |
| POST | `/api/tickets/{code}/status` | 更新处理状态 |
| GET | `/api/dashboard` | 看板统计 |
| GET | `/api/health` | 服务、模型、知识库、工具状态 |
| GET | `/api/tools` | Function Calling 工具规格 |

</details>

| 身份 | 能力 |
| --- | --- |
| `demo-user` | 提问、查看引用、创建工单、查询自己的工单 |
| `demo-approver` | 审批工单、推进处理状态 |

审批接口在演示模式（`KB_DEMO_OPEN_APPROVAL=true`）下不校验角色；关闭后需请求头 `X-User-Role: approver`。身份通过请求头 / 页面参数模拟，仅用于演示，不替代真实认证。

## 已知边界

- **演示级身份与权限**：请求头可伪造，未实现申请人 / 审批人分离、审批超时升级、SSO、RBAC 与多租户。
- **默认放开审批**：`KB_DEMO_OPEN_APPROVAL=true`，生产环境必须关闭并接入真实审批权限。
- **未做生产运维**：无 API 限流、密钥托管、数据库迁移、备份、监控与审计告警。
- **外部系统为模拟**：知识库为内置制度，工单、审批与反馈存 SQLite；不连接真实 OA / ITSM / 微信服务端。
- **PDF 能力有限**：支持文本型 PDF / DOCX；扫描版 PDF 未做 OCR。
- **本地向量适合演示**：中文哈希向量保证离线可复现，但不等于生产级语义检索；建议替换为真实 embedding + reranker。
- **人工确认实现方式**：使用数据库 `pending_actions`，未使用 LangGraph checkpointer 的长事务；可扩展为 `interrupt()` + `Command(resume=...)`。
- **小程序范围**：已在微信开发者工具模拟器中端到端联调并录屏，未做真机预览、体验版或发布审核；未接入真实微信登录与服务端消息。
- **真实模型未在本地联调**：文档提供接入方式，但未使用真实 API Key 跑一轮线上模型；Mock 与回退路径已测试。

## 与项目描述的对应

| 项目描述 | 落点 |
| --- | --- |
| 基于 LangChain 构建 RAG，完成文档解析、向量检索、上下文记忆、引用溯源 | [rag.py](app/core/rag.py) · [llm.py](app/core/llm.py) · [embeddings.py](app/core/embeddings.py) · [vectorstore.py](app/core/vectorstore.py)（使用 LangChain Text Splitters 分块，检索 / 引用 / 排序为自建实现） |
| LangGraph 状态机，维护全局状态，意图识别、任务拆解、工具调用、结果校验、失败重试 | [state.py](app/agent/state.py) · [graph.py](app/agent/graph.py) |
| Function Calling 封装查询、创建、审批能力 | [tools.py](app/agent/tools.py) · [`/api/tools`](app/api/system.py) |
| 微信小程序端到端联调 | [miniprogram/](miniprogram/)（代码、联调步骤、开发者工具模拟器走查与演示录屏） |
| 支持引用溯源、工具协同、人工确认 | 引用卡片 / 证据夹、`pending_actions`、工单审批流、工作流与终端轨迹 |
