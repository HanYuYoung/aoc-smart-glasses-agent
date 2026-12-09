# AOC Smart Glasses AI Customer Agent

> **面向跨境电商硬件场景的多阶段分层客服 Agent 平台** — 集成 **L1→L2 两级场景路由**、**条件触发式 PDF 页码溯源 RAG**、**确定性设备/售后 SOP 工具**、**双向安全护栏** 与 **实时交互式执行链路可视化**。

![Python 3.11](https://img.shields.io/badge/Python-3.11-1D5BFF?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-0EA5E9?style=flat-square)
![React 18 + TS](https://img.shields.io/badge/React_18-TypeScript-2563EB?style=flat-square)
![FAISS + BM25](https://img.shields.io/badge/Hybrid_RAG-FAISS_%2B_BM25-059669?style=flat-square)
![DeepSeek V4](https://img.shields.io/badge/LLM-DeepSeek_V4.1--Flash_%2F_V4--Pro-1339A8?style=flat-square)

---

## 界面预览

| 客户在线顾问台（PDF 页码溯源 + 角落实时路由图） | 分层多场景 Agent 架构蓝图（节点级链路透视） |
| :---: | :---: |
| ![Customer Advisor](docs/screenshots/customer-advisor.png) | ![Agent Blueprint](docs/screenshots/agent-blueprint.png) |

<details>
<summary>点击展开：运营后台数据看板（意图分布、安全审计、PDF 知识库热管理与 RAG 实验室）</summary>

![Admin Console](docs/screenshots/admin-console.png)

</details>

---

## 核心架构：两级分层路由 + 条件式 PDF RAG

```mermaid
flowchart LR
    U[客户咨询] --> G1[1. 输入安全护栏<br/>Prompt注入 / 密钥 / 底价]
    G1 -- 违规 --> R[安全拒答 + 写入审计]
    G1 -- 放行 --> L1[2. 一级场景分类 + 6轮记忆]

    L1 --> D1[售前 · 产品功能]
    L1 --> D2[使用 · 投屏排障]
    L1 --> D3[售后 · 退换质保]
    L1 --> D4[订单 · 物流配件]

    D1 & D2 --> L2A[3. 二级产品/排障专家<br/>7 个细分 SOP]
    D3 & D4 --> L2B[3. 二级售后/订单专家<br/>5 个细分 SOP]

    L2A --> PDF[4a. PDF 手册 RAG<br/>FAISS+BM25 · 页码直达]
    L2A & L2B --> TOOL[4b. 确定性专家工具<br/>DP适配 / 退换SOP / 联网]

    PDF & TOOL --> LLM[5. 上下文压缩 + DeepSeek 合成<br/>V4.1-Flash / V4-Pro]
    LLM --> G2[6. 输出脱敏复检 + 溯源入库]
    G2 -. SQLite 6轮记忆回环 .-> L1
```

---

## 工程亮点

| 维度 | 核心设计 | 实测效果 |
|---|---|---|
| **两级场景路由** | 先归类 **4 大电商业务域**（售前功能 / 使用排障 / 售后退换 / 订单物流），再派发至 **12 个二级细分专家**，动态注入专用 SOP 指令与检索类目权重 | 售前导购与退换挽留边界清晰，结合最近 6 轮 SQLite 历史自动补全短问句指代 |
| **PDF 页码溯源 RAG** | `PyMuPDF` 逐页抽取 + LangChain `RecursiveCharacterTextSplitter` 切块 → **TF-IDF/SVD 语义 FAISS + BM25 + 40+ 领域同义词**混合召回；**仅产品细节/排障分支触发 PDF 检索** | 回答直接生成可点击 `P.1 / P.2` 徽章跳转 PDF 原页；运营后台支持热上传 PDF 并实时重建索引 |
| **确定性工具防幻觉** | 内置 `DeviceCompatibilityTool`（覆盖 iPhone / MacBook / Steam Deck / Switch / PS5 / 旗舰安卓 DP 直连矩阵）与 `AfterSalesSOPTool`（退货先排障挽留 + 一年质保 + 缺件留证） | 硬件兼容性与售后规则零幻觉输出，同步渲染结构化核验卡片 |
| **成本与安全治理** | `ContextCompressor` 跨段句子去重裁剪；双向护栏拦截 Prompt 注入、API Key 与物流/库存底价探测，输出层自动脱敏 `sk-*` 模式 | 单轮上下文 Prompt Token 压缩节省 **20%–41%**；支持后台一键红队演练 |
| **全链路可观测性** | 每次对话返回 7 阶段 `agent_trace`（状态、毫秒耗时、命中分数、Token 明细）并实时驱动页面角落的交互式 SVG 流程图 | 点击任意节点即可透视本次路由与检索 JSON 明细，支持后台会话回放 |

---

## 项目结构

```text
├── backend/
│   ├── app/
│   │   ├── services/
│   │   │   ├── chat.py             # 7 阶段 Agent 编排器与执行链路追踪
│   │   │   ├── agent_tools.py      # L1→L2 分层路由、DeviceTool、AfterSalesSOPTool、上下文压缩
│   │   │   ├── document_ingest.py  # PyMuPDF + LangChain PDF/文档分页切块流水线
│   │   │   ├── retriever.py        # TF-IDF/SVD 语义 FAISS + BM25 + 同义词混合检索
│   │   │   ├── guardrails.py       # 中英双向输入拦截 + 输出敏感脱敏
│   │   │   ├── llm.py              # DeepSeek V4.1-Flash / V4-Pro 多层 Prompt 合成与兜底
│   │   │   └── web_search.py       # 可选联网搜索增强（Tavily / Serper / Brave）
│   │   ├── api.py / main.py / database.py / seed_data.py
│   └── tests/                      # 20 项自动化测试（pytest）
├── frontend/
│   ├── public/images/              # 定制产品与多场景棚拍视觉素材
│   └── src/components/
│       ├── CustomerStorefront.tsx  # 客户在线顾问台（Markdown、SOP卡、PDF页码溯源）
│       ├── AdminConsole.tsx        # 运营后台（看板、会话回放、PDF上传中心、RAG调试、安全配置）
│       └── AgentFlowchartCorner.tsx # 角落实时 SVG 分层路由图 & 全屏交互式架构蓝图
├── 客服文档素材/                     # 官方产品彩页 + 5 页结构化技术手册 PDF
└── .env.example                    # 环境变量配置模板
```

---

## 快速启动（macOS / Linux / Windows 通用）

```bash
# 1. 克隆项目并配置环境变量（在 .env 中填入 DEEPSEEK_API_KEY；留空时自动降级为本地混合 RAG）
git clone https://github.com/HanYuYoung/aoc-smart-glasses-agent.git
cd aoc-smart-glasses-agent
cp .env.example .env

# 2. 安装后端依赖（Python 3.11+）并构建前端（Node 20+）
pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..

# 3. 启动服务
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

启动后在浏览器访问：
- 客户顾问页：`http://127.0.0.1:8000/customer`
- 运营后台：`http://127.0.0.1:8000/admin`
- OpenAPI 文档：`http://127.0.0.1:8000/docs`

---

## 自动化测试

```bash
# 后端 20 项测试（两级路由、PDF 上传解析、混合检索、多轮记忆、安全护栏）
pytest backend/tests -v

# 前端组件测试与 TypeScript 构建校验
cd frontend && npm test && npm run build
```
