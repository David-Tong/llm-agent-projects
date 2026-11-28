# Glean 与 LangGraph 的定位比较

## 核心结论

**Glean 和 LangGraph 都可以参与构建能检索知识、使用工具并处理多步骤任务的 AI 应用。** Glean 是面向企业的产品和平台；LangGraph 是供开发者构建和运行有状态 Agent 与工作流的开源框架。两者的比较应主要落在 **Glean Agents 的编排能力与 LangGraph 的编排能力**，而不是把整个 Glean 产品等同于 LangGraph。

Glean 还提供企业搜索、数据连接器、索引、权限感知和对话界面等产品能力；LangGraph 提供图、状态、持久化执行和人工介入等构建模块，应用开发者需要集成和配置其他组件来实现完整产品。参见 [Glean Agents](https://docs.glean.com/agents/how-agents-work)和 [LangGraph 概览](https://docs.langchain.com/oss/python/langgraph/overview)。

## 能力对比

| 维度 | Glean | LangGraph |
|---|---|---|
| 定位 | 企业 AI 产品与平台，包含搜索、对话和 Agent。 | 用于构建有状态、长时间运行的 Agent 和工作流的开发框架。 |
| 知识接入 | 通过配置的连接器、索引和搜索接入企业知识。 | 开发者集成搜索服务、知识库或其他数据源；框架本身不等于企业搜索产品。 |
| 对话与回答 | 提供基于企业知识的对话体验及相关 API。 | 开发者组合模型、提示词、检索和状态，构建对话体验。 |
| 任务编排 | Agents 提供 Auto 模式和显式步骤、分支的 Workflow 模式。 | 使用代码定义节点、边、状态和控制流，组合确定性逻辑与模型调用。 |
| 工具调用 | 可配置连接器工具或 MCP 工具，执行实时读取和经授权的操作。 | 可在图节点中集成工具及外部 API；工具和权限需由应用配置。 |
| 状态与人工介入 | Agent 支持运行上下文、记忆和受配置约束的确认等能力，具体取决于功能与租户。 | 通过持久化和中断等机制支持状态恢复、人工审核与长时间运行。 |
| 权限 | 搜索通常考虑源权限，也提供管理配置；具体行为取决于连接器、身份和配置。 | 应用负责身份、数据访问和工具授权；框架自身不自动提供跨企业数据源的权限映射。 |
| 开发与运维 | 使用平台提供的界面和服务，并配置连接器、知识范围及 Agent。 | 以代码构建，选择和管理模型、存储、接口与运行环境；也可配合相关平台服务。 |

Glean Agent 的功能受部署、权限和管理员配置影响，工具读取实时数据与连接器索引内容是不同路径。参见 [Glean Agent 能力](https://docs.glean.com/agents/overview/capabilities-and-availability)和 [连接器与工具](https://docs.glean.com/connectors/configure-actions-in-datasource/config-actions-mcp-from-datasource)。LangGraph 的运行状态和人工介入机制见 [持久化](https://docs.langchain.com/oss/python/langgraph/persistence)和 [中断](https://docs.langchain.com/oss/python/langgraph/interrupts)。

## 相似与不同

两者都可以围绕用户目标组织多个步骤，例如理解问题、检索资料、使用工具并根据结果生成回答。Glean Workflow 模式中的步骤和分支，与 LangGraph 中由节点和边表达流程的思路相近；Glean Auto 模式则支持根据目标动态规划和使用工具。两者并不是逐项等价的实现，控制粒度和执行机制应以实际配置及官方文档为准。

例如，为数据库平台支持构建一个问答流程：

- **采用 Glean**：配置 Wiki、Slack 和 Google Drive 知识源，通过 Glean 的搜索和对话能力回答；需要多步骤任务时，可评估配置 Glean Agent 和工具。
- **采用 LangGraph**：以代码编排接收问题、检索、生成回答和人工处理等节点，另外集成模型、企业搜索、身份权限和对话界面。
- **组合使用**：LangGraph 负责应用侧流程，Glean 作为企业知识检索服务；具体通过可用 API 或 MCP 集成，并确保以正确用户身份执行。也可以直接用 Glean 的对话或 Agent 功能，无须为了使用 Glean 而引入 LangGraph。

Database Platform Agent 使用 Glean 提供知识问答，并结合 Skill 和授权工具进行主动故障排查。

## Glean 对故障排查的支持

Glean 支持基于 Agent Skills 标准的可复用 Skill；Auto mode Agent 可以使用获授权的 Skill，并通过已配置的工具读取实时数据。Skill 提供排查指导，Agent 负责编排，工具和外部系统负责实际操作。Skill 本身不会授予权限。具体能力取决于租户和管理员配置。参见 [Skills](https://docs.glean.com/user-guide/assistant/skills) 和 [Agent 与 Skill](https://docs.glean.com/agents/overview/agents-versus-skills)。

数据库平台使用 [连接排查 Skill](../database-platform-agent/skills/database-connection-troubleshooting/SKILL.md)，结合实例状态、监控指标、事件和正式 runbook 进行诊断。知识连接器的索引与工具的实时读取是不同路径；实时读取依赖已配置的工具、MCP 或 [自定义工具](https://docs.glean.com/agents/actions/custom)。

建议首期只允许只读诊断。工具不可用时，Agent 应说明限制并转人工，不能声称完成了实时检查。修复操作需要另行设计服务端授权、审批、审计和回滚。Workflow mode 可提供明确步骤和分支，不能假定其原生复用 Skills。通过 Glean MCP Server 暴露的 Agent 目前不支持写工具或人工等待步骤，详见 [Agent 作为 MCP 工具](https://docs.glean.com/administration/platform/mcp/agents-as-tools)。

在 Settings → Skills 上传 Skill，或在管理员启用 GitHub 导入后从仓库导入，然后共享并在 Auto mode Agent 中配置知识源和工具。GitHub 导入为单向同步；Customer Key 下 Skill 路由需要 Thinking mode，Fast mode 不支持 Skills。部署前应验证工具权限、超时、无数据、证据冲突与人工升级。

