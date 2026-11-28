# Glean 如何支持 Database Platform Agent

Database Platform Agent 的目标是使用 Glean 的企业知识检索、Auto mode Agent、Skills 和工具能力，完成知识问答与数据库平台故障排查。本文说明目标方案中 Glean 的作用、配置依赖和使用边界；仓库当前只有模拟原型，尚未完成 Glean 和实时工具接入。具体能力和访问范围由实际租户、连接器、模型及权限配置决定。

| 核心能力 | Glean 提供的能力 | 项目需要的配置与维护 |
|---|---|---|
| 知识问答 | 连接器与索引、企业搜索、基于知识的生成回答和引用。 | 接入并维护 Wiki、Slack、Google Drive，设置知识范围和访问权限。 |
| 故障排查 | Auto mode Agent、可复用 Skills 和实时工具调用。 | 配置排查 Skill、runbook 和诊断工具，并维护工具权限与接口。 |
| 多轮对话 | 对话入口、当前对话上下文和交互式 Agent 运行。 | 定义必要输入和追问方式，按实际入口处理会话状态。 |
| 证据与升级 | 来源引用、工具结果，以及依配置可用的人工输入或写工具。 | 约定诊断报告格式、升级路径、权限和人工处理流程。 |

## 1. 知识问答

### 如何工作

Glean 通过连接器接入 Wiki、Slack 和 Google Drive 等企业知识，建立可供搜索的索引。用户提出问题后，Agent 结合问题及会话上下文搜索已配置的知识范围，用相关材料生成回答；适用时，回答包含指向原始资料的引用。Google Docs 内容通过 Google Drive 连接器接入。

例如，用户询问生产 PostgreSQL 的权限申请流程，Agent 可以检索正式申请指南，归纳入口、所需信息和审批流程，并附上可用来源。Wiki 中的正式规范、设计文档和 Slack 历史讨论可能共同提供上下文，但历史讨论需要与当前正式规范核对。

### 配置和边界

- 知识覆盖取决于连接器、索引同步和 Agent 的知识源配置；资料未接入或尚未同步时，不能假定可以检索到。
- 检索与源权限、身份及 knowledge profile 有关。若配置 Company knowledge，Glean 可以根据 knowledge profile 返回超出当前用户原始访问范围的已批准内容；因此应核对租户配置，不应假设始终严格按提问者源权限过滤。
- 引用用于追溯资料，不保证每项陈述都有引用，也不保证来源内容仍然准确。打开原文受源系统权限约束。资料缺失、过期或冲突时，Agent 应说明限制并引导用户联系平台团队。

参考：[连接器](https://docs.glean.com/connectors/connectors-power-glean)、[Glean 知识访问](https://docs.glean.com/user-guide/assistant/how-glean-accesses-info)、[引用](https://docs.glean.com/user-guide/assistant/glean-chat/glean-chat-citations/glean-citations)、[Auto mode Agent](https://docs.glean.com/agents/auto-mode-agent)。

## 2. 故障排查

### 如何工作

Glean Auto mode Agent 根据目标、可用知识和工具组织多步骤工作。Agent 可使用可访问的 Skill，根据其中的操作指导收集信息、检索 runbook、选择工具并根据结果继续分析。本项目的 Skill 分别覆盖[连接故障](./skills/database-connection-troubleshooting/SKILL.md)、[Kubernetes](./skills/kubernetes-troubleshooting/SKILL.md)、[MongoDB](./skills/mongodb-troubleshooting/SKILL.md)、[PostgreSQL](./skills/postgresql-troubleshooting/SKILL.md) 和 [Oracle](./skills/oracle-troubleshooting/SKILL.md)。

Skill 定义做什么以及如何判断；它不会自行运行，也不附带系统权限。实时检查依赖 Agent 已配置且用户或服务身份获授权的工具。Glean 工具通过连接的应用、MCP 或自定义接口与外部系统交互；连接器的索引内容不能代替工具返回的实时状态。

目标架构由外部编排器保存事件状态并执行 runbook 分支，由只读检查执行器完成固定采集和规则判断；Glean Agent 负责交互、检索、选择假设和解释证据。仓库提供使用模拟数据的本地编排和 SQLite 实现，生产服务、实时工具及其接入仍需实现；仅配置 Skill 不会自动具备这些能力。状态机、失败恢复和接口契约见 [Troubleshooting 设计](./troubleshooting-design.md)。

例如，用户报告数据库连接超时，Agent 先确认实例、环境和故障时间，再结合连接排查 Skill 和正式 runbook 调用可用的实例状态、连接指标及事件工具。如果连接数接近上限且同期存在告警，Agent 可以将连接容量列为排查方向，并说明尚未检查的网络路径；真实结论以实际工具结果为准。

### 配置和边界

1. 在 Glean 中启用并共享所需 Skill，将可访问的 Skill、知识源和工具配置到 Auto mode Agent；Skill 可以通过文件上传或 GitHub 导入。
2. 将平台监控、事件、Kubernetes 和数据库等诊断能力通过实际可用的接口提供给工具；工具服务端校验目标、身份与授权，并记录必要审计信息。
3. 验证工具权限、目标范围、失败处理和输出脱敏。项目中的排查 Skill 面向只读诊断，不等同于已授权的自动修复。
4. Skills 的可用性依租户、模型和权限而异；Customer Key 下 Skill 路由需要 Thinking mode，Fast mode 不支持 Skills。Workflow mode 可用于需要明确步骤的流程，但不应假定其具有 Auto mode 相同的原生 Skill 复用能力。

参考：[Agent 能力](https://docs.glean.com/agents/overview/capabilities-and-availability)、[Skills](https://docs.glean.com/user-guide/assistant/skills)、[工具概览](https://docs.glean.com/agents/actions/introduction-to-actions)、[自定义工具](https://docs.glean.com/agents/actions/custom)。

## 3. 多轮对话

### 如何工作

在支持交互的入口中，用户可以通过连续消息补充信息；Agent 使用当前运行和对话中可用的上下文理解后续问题。例如，用户先报告“数据库连接超时”，再补充实例和故障时间，Agent 利用这些信息继续诊断；随后用户询问“连接数正常吗”，Agent 可结合该实例、时间范围和已获得的结果回答。

Agent 的指令和 Skill 定义应说明哪些输入是排查必需项、何时追问，以及如何处理目标或时间范围的变化。Agent 还应区分已有结果的采集时间与当前状态，必要时重新调用工具。

### 配置和边界

一般对话中的追问与显式暂停执行的 **Wait for user input** 是不同机制。后者允许 Agent 等待结构化输入，但官方文档说明该工具目前仅支持在 Glean 应用中手动运行，使用它的 Agent 不能通过定时、Slack、MCP 或 Glean API 运行。自定义入口的会话历史、上下文传递和追问方式应根据所选接口实现和验证，不应假定跨入口自动共享状态。

参考：[Agent 工作方式](https://docs.glean.com/agents/how-agents-work)、[Wait for user input](https://docs.glean.com/agents/actions/glean/wait-for-user-input)。

## 4. 证据与人工升级

### 如何工作

Glean 可在基于检索内容的回答中提供来源引用；工具调用则返回外部系统的检查结果。Agent 结合两者整理诊断报告，说明目标和时间、已执行检查、相关指标或事件、支持判断的 runbook、未验证假设及下一步。引用指向知识来源，工具结果则需要保留目标、采集时间及其自身来源；两者都需要验证是否支持结论。

权限不足、工具超时、证据缺失或冲突时，Agent 输出已知信息和未完成检查，建议由平台团队继续处理。创建工单或发送通知需要对应的写工具、权限和流程配置；仅生成升级建议不代表工单已创建或消息已发送。

### 人工确认与入口限制

Glean Web 应用中的交互式 Agent 对写工具默认提供运行前确认，但管理员和 Agent 构建者可以按文档配置例外；这不替代项目对目标系统的授权、审批和审计。定时或后台运行的确认机制不同，不能直接假设与交互式会话一致。

通过 Glean MCP Server 暴露 Agent 时，官方文档目前不支持包含写工具或人工等待步骤的 Agent，该限制也适用于其子 Agent。因此需要互动审批或写操作的升级流程，应选择支持该流程的入口并验证实际配置。

参考：[写工具的人工确认](https://docs.glean.com/agents/actions/human-in-the-loop-experience-for-actions)、[将 Agent 作为 MCP 工具](https://docs.glean.com/administration/platform/mcp/agents-as-tools)。

## 运维验证

平台团队维护知识源、Skill、工具和权限配置，并通过代表性问题与脱敏故障定期验证：知识引用是否支持结论；用户改变实例时是否更新目标；工具调用是否限定正确时间及身份；权限不足、超时和无数据时是否如实说明；升级建议与实际已执行的操作是否清晰区分。
