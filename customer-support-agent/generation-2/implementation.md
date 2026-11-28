# 第二代产品实现方案：LLM、RAG 与 Agent

> **实现口径**：本文按第二代产品已经上线运行的系统来描述，记录运行组件、请求处理、数据契约与故障行为，不是技术选型清单。模型供应商及现有业务 API 的真实名称由部署配置和业务接口契约提供，本文不虚构这些名称。

## 1. 系统职责

第二代 Customer Support Agent 面向客户了解产品、比较选购、使用产品和寻求售后的完整过程。运行中的产品由五部分协作完成任务：

- **LLM 对话层**：理解自然语言、澄清需求、组织答案和生成受约束的工具调用请求。
- **意图与策略层**：将请求分到产品问答、产品推荐、服务查询或服务操作流程，并执行风险策略。
- **RAG 知识层**：检索当前有效的产品资料、FAQ、政策和操作指南，向答案提供可追溯证据。
- **业务服务层**：产品目录、实时价格/可售状态、订单/服务状态等通过业务 API 提供；写操作由对应业务服务完成。
- **会话与治理层**：持久化任务状态，执行身份/权限校验，记录审计与运行指标，并在必要时转人工。

LLM 不是产品事实或账户状态的权威来源。产品知识以审核后的知识库为准，实时状态以业务系统为准，权限和高影响操作由确定性业务规则控制。

**RAG 是产品知识问答所使用的检索增强生成流程，不是整个 Agent。** Agent 还负责理解意图、维护任务状态、选择业务 API、执行权限校验、等待用户确认及转人工；只有需要依据产品文档或服务政策回答时，才进入 RAG 检索分支。

## 2. 已落地运行架构

```text
Web / Chat 渠道
    ↓
FastAPI 接入层
认证、限流、请求/响应 schema 校验
    ↓
LangGraph Agent Runtime
持久化线程状态、条件路由、可中断恢复
    ├── 产品问答节点：关键词/全文检索 + 向量语义检索 → 证据校验 → LLM 答案
    ├── 产品推荐节点：需求状态 → 产品目录 API 硬过滤/排序 → LLM 解释
    ├── 服务查询节点：身份验证 → 只读业务 API → 状态答复
    ├── 服务操作节点：权限/规则校验 → 用户确认 → 幂等写 API
    └── 转人工节点：上下文摘要、已执行动作、待处理原因
    ↓
OpenTelemetry trace/metrics/logs
LangSmith 离线评测及线上抽样分析（按数据策略启用）
```

运行时使用 Python API 服务、FastAPI/Pydantic 请求契约和 LangGraph 状态图。知识检索与会话检查点分别通过持久化存储适配层提供，底层数据库类型不暴露给 Agent 业务逻辑。模型通过统一的 LLM provider adapter 调用生产配置中的聊天模型；业务逻辑不依赖某一家模型供应商的专有字段。Agent 通过类型化 HTTP API 调用内部业务工具；供其他 Agent 客户端复用的只读工具由 MCP Server 暴露。两条调用路径都经过后端鉴权和业务校验。

## 3. 请求执行流程

```mermaid
flowchart TD
    A([用户消息]) --> B[FastAPI：认证、限流、schema校验]
    B --> C[载入 LangGraph thread checkpoint]
    C --> D[意图分类、槽位抽取、风险标记]
    D --> E{意图明确且必需信息齐全?}
    E -- 否 --> F[生成针对性澄清问题]
    F --> R[保存状态并返回]
    E -- 是 --> G{任务路由}

    G -- 产品介绍/政策 --> H[关键词/全文检索 + 向量语义检索]
    H --> I[元数据过滤、候选合并、重排]
    I --> J{证据充分且版本有效?}
    J -- 否 --> K[澄清、拒答或转人工]
    J -- 是 --> L[LLM基于证据生成并附引用]
    K --> R
    L --> R

    G -- 产品推荐 --> M[收集并校验需求槽位]
    M --> N[产品目录API：硬条件过滤与排序]
    N --> O{存在符合条件的候选?}
    O -- 否 --> P[说明无匹配并询问是否调整条件]
    O -- 是 --> Q[LLM解释候选和匹配依据]
    P --> R
    Q --> R

    G -- 服务状态查询 --> S{身份与对象授权通过?}
    S -- 否 --> T[要求身份验证]
    S -- 是 --> U[只读业务API查询]
    U --> V[按真实结果回答或报告失败]
    T --> R
    V --> R

    G -- 服务写操作 --> W[服务端权限、参数、业务规则校验]
    W --> X[展示操作摘要并暂停等待确认]
    X --> Y{用户明确确认?}
    Y -- 否 --> Z[取消且不执行写操作]
    Y -- 是 --> AA[调用幂等业务API]
    AA --> AB[校验业务返回状态]
    Z --> R
    AB --> R

    R --> AC([返回JSON或SSE并记录必要审计])
```

澄清问题会结束当前请求并等待用户下一轮，不在一次请求中无限循环。LangGraph 节点同时包含确定性代码节点和模型节点；每次执行均以服务端保存的 thread 状态为准。

## 4. LangGraph 节点与会话状态

### 4.1 节点职责

| 节点 | 输入与行为 | 输出 |
|---|---|---|
| `load_context` | 验证 `session_id` 与认证用户绑定，读取持久化 checkpoint。 | 当前会话状态 |
| `classify_intent` | 从消息和有限历史中解析意图、实体、风险标签及缺失字段；输出符合 Pydantic schema 的结构化结果。 | `intent`, `slots`, `risk_level` |
| `policy_gate` | 使用确定性策略校验身份、权限、允许的工具和风险级别。 | 允许路由或拒绝/人工升级 |
| `retrieve_knowledge` | 对 RAG 执行元数据过滤、关键词/向量召回、候选融合和重排。 | 证据片段、来源、检索状态 |
| `recommend_products` | 请求产品目录服务硬过滤和排序；不让 LLM 创建或修改产品候选。 | 候选产品及结构化匹配依据 |
| `call_business_tool` | 调用一个受约束的只读或写入 API；写入必须有已验证权限和确认状态。 | 工具结果及错误类别 |
| `verify_result` | 校验引用、工具响应状态和对外 schema；失败结果不转成成功话术。 | 可回复结果或错误状态 |
| `handoff` | 形成最小必要摘要及待处理事项，发起人工转接。 | 转接记录 |

### 4.2 Checkpoint 内容

LangGraph thread state 保存当前任务所需的短期信息：

```text
thread_id, authenticated_user_id, messages,
intent, risk_level, slots, retrieved_evidence_refs,
pending_action, confirmation_status, tool_result_refs,
response_status, handoff_reason
```

完整原始文档存于对象存储，索引元数据和向量存于知识检索存储；checkpoint 由持久化状态存储保存，且只保留后续步骤需要的会话状态。thread ID 由服务端生成并绑定已认证用户，不接受用户通过更换 ID 访问他人线程。checkpoint 设置访问控制和保留期限；长期偏好不默认从对话中提取或跨会话保存。

## 5. RAG 知识运行流程

**向量检索是 RAG 中的一种检索方法，不是 RAG 本身。** 向量检索根据语义相似度找出相关文档片段；关键词/全文检索则匹配明确词项。本系统将两种检索结果合并、重排并校验来源，再把筛选后的证据作为上下文交给 LLM 生成答案。因此，RAG 是“检索资料 + 增强上下文 + LLM 生成”的完整问答流程，检索阶段可以使用向量检索、关键词检索或混合检索。

### 5.1 入库与更新

知识运营流程将产品手册、FAQ、服务政策和操作指南登记为权威来源，解析后按标题/语义切块，审核元数据，再写入向量与全文索引。每个 chunk 保存：

```text
document_id, chunk_id, product_id, version, locale,
source_uri, approval_status, effective_from, effective_to, owner
```

未审核、已撤回或已过期的内容不进入线上召回范围。新版本发布时旧版本保留审计记录，但按生效期和产品版本过滤。

### 5.2 在线检索

1. 根据意图及已确认实体生成过滤条件：产品、型号、版本、地区、语言和当前有效期。
2. 关键词/全文检索与向量语义检索并行召回候选。
3. 使用 Reciprocal Rank Fusion（RRF）融合候选，并运行 reranker。检索阈值、候选数量由离线数据集校准，不使用未经验证的固定分数。
4. 证据不足、来源冲突或版本不一致时，返回 `no_evidence` / `source_conflict`，转澄清或人工处理。
5. LLM 只能基于检索到的证据作答。`citations` 由服务端从本轮检索结果生成并验证，模型不能自行编造来源。

实时价格、库存、资格、订单及服务状态不走静态 RAG，统一调用对应业务 API。

## 6. 业务工具与处理规则

### 6.1 工具契约

业务工具采用类型化 schema，Agent 可见的工具只有：

- `search_product_catalog(filters)`：返回有效候选产品及属性。
- `get_live_offer(product_id, region)`：查询实时价格和可售状态。
- `lookup_service_status(verified_customer_id, case_id)`：经过对象级授权的只读查询。
- `create_support_case(payload, idempotency_key)`：经过授权、业务校验和幂等保护的写操作。

工具错误统一映射为 `not_found`、`forbidden`、`validation_error`、`timeout`、`business_rejected` 或 `failed`。Agent 不接收任意 SQL、shell、通用网络访问或无边界数据库工具。

### 6.2 产品推荐

会话槽位保存用途、预算上下限、必需功能、偏好、排除条件、地区及其来源/确认状态。模型推断的条件标记为未确认，不参与硬过滤。目录服务先过滤不可售、地区不符、不兼容和违反明确硬条件的候选，再按业务配置权重排序。LLM 只解释服务返回的候选和匹配证据；无合适候选时询问客户是否调整条件，不擅自放宽约束。

### 6.3 客户服务写操作

查询账户、订单或服务进度前完成身份验证和对象级授权。创建工单、预约或其他会产生外部影响的操作时，系统先校验业务条件，再向用户展示操作摘要；收到明确确认后才调用写 API。API 使用幂等键防止重试产生重复记录，响应中的 `accepted`、`rejected`、`failed` 等状态原样映射到用户答复。

## 7. HTTP 接口

### 7.1 对话接口

`POST /v1/chat/turn`

请求：

```json
{
  "session_id": "session-123",
  "message": "帮我查一下服务进度",
  "locale": "zh-CN"
}
```

响应：

```json
{
  "status": "needs_auth",
  "intent": "status_lookup",
  "answer": "查询服务进度前，请先完成身份验证。",
  "citations": [],
  "pending_action": null,
  "follow_up_question": null,
  "handoff_reason": null
}
```

`status` 为枚举值：`answered`、`needs_clarification`、`needs_auth`、`awaiting_confirmation`、`no_evidence`、`source_conflict`、`model_unavailable`、`tool_failed` 或 `handoff`。请求/响应由 Pydantic schema 校验；模型的自由文本不能覆盖服务端状态。

### 7.2 确认与流式响应

待确认操作由 `pending_action_id` 标识。确认请求只接受服务端签发、绑定用户/会话/操作内容且未过期的确认 token；调用写工具前再次校验权限和业务状态。

`POST /v1/chat/turn` 返回完整 JSON；`POST /v1/chat/stream` 以 SSE 发送 `message_delta`、`tool_status`、`awaiting_confirmation` 和 `completed` 等白名单事件。工具参数、内部模型推理、凭证和未授权个人数据不发送给客户端。

## 8. 失败处理与恢复

| 故障 | 系统行为 |
|---|---|
| 模型超时/限流 | 返回明确的 `model_unavailable` 状态；只对无副作用的请求按策略有限重试。 |
| 检索为空/证据冲突 | 不生成确定事实；请求补充信息或转人工。 |
| 业务 API 超时 | 返回 `tool_failed`，不改写成业务成功或“正在处理”。 |
| API 业务拒绝 | 告知业务拒绝及可行下一步，不重复提交相同写操作。 |
| 人工确认中断 | LangGraph checkpoint 保存 `pending_action`；恢复时重新验证确认 token、权限和业务状态。 |
| 会话状态过期 | 清理敏感槽位并要求重新确认必要信息；不从模型记忆推断身份。 |

## 9. 部署、观测与评测

API 服务运行于容器化 Python 环境；RAG 入库作为独立后台任务执行，避免文档解析阻塞在线请求。关系型持久化存储承载业务元数据和会话 checkpoint，知识检索存储承载文档片段、全文索引和向量索引，原始资料存对象存储。连接池、并发上限、模型/API 超时、重试次数和 checkpoint 保留期限由部署配置管理。

OpenTelemetry 为每个请求串联 API、LangGraph 节点、检索和业务工具 span，记录时延、错误类别、token/工具成本及状态转移；敏感消息和个人字段进入观测平台前脱敏。LangSmith 用于离线数据集对比、回归评测和经过采样的线上轨迹分析，并受数据驻留策略控制。

发布门槛持续检查：

- 产品答案事实正确率、引用支持率、过期资料拦截率。
- 语义检索 Recall@K/NDCG、意图路由正确率。
- 推荐硬条件违规率（目标为零）及推荐依据覆盖率。
- 工具参数正确率、写操作重复率（目标为零）、权限拦截有效性。
- 任务完成率、转人工率、响应时延、模型与工具成本。

提示词、模型、知识索引或工具 schema 变更后运行离线回归；线上按流量灰度，持续观察安全指标，异常时回滚到上一稳定配置。

## 10. 运行配置与版本管理

运行环境使用 Python、FastAPI/Pydantic、LangGraph、关系型持久化存储、支持关键词与向量检索的知识索引、对象存储和 OpenTelemetry。LangChain 集成负责模型/检索适配；内部业务通过类型化 API 承载，跨 Agent 共享的只读工具由 MCP Server 暴露。依赖版本由锁文件和部署镜像固定，模型 ID、超时、检索参数和工具地址由环境配置管理；密钥由运行环境的秘密管理服务注入，不写入仓库。

相关实现文档：[LangGraph 概览](https://docs.langchain.com/oss/python/langgraph/overview)、[LangGraph 持久化](https://docs.langchain.com/oss/python/langgraph/persistence)、[LangChain 结构化输出](https://docs.langchain.com/oss/python/langchain/structured-output)、[MCP](https://modelcontextprotocol.io/introduction)、[FastAPI](https://fastapi.tiangolo.com/)、[OpenTelemetry](https://opentelemetry.io/docs/) 和 [LangSmith Evaluation](https://docs.langchain.com/langsmith/evaluation)。
