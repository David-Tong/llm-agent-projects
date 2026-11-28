# Database Platform Agent

Database Platform Agent 是面向公司内部用户的数据库平台支持方案。目标是让 Glean Agent 检索企业知识、回答问题，并结合故障排查 Skill 和授权工具诊断数据库及相关基础设施。

本仓库目前提供**设计文档和本地模拟原型**：五个 Skill 可以用预设数据验证诊断流程，但尚未接入 Glean、真实数据库、监控或工单系统。实际部署后的目标流程是通过对话收集上下文，选择 Skill 并调用已授权的诊断工具；信息不足时说明限制并建议人工接手。

## 功能概览

- **知识问答**：回答数据库平台能力、接入流程、使用规范和权限申请等问题，并在适用时提供来源链接。
- **故障排查**：针对数据库连接、Kubernetes 工作负载、MongoDB、PostgreSQL 和 Oracle 问题，执行多步骤只读诊断。
- **多轮对话**：根据当前会话补充实例、环境、错误信息和故障时间，减少重复描述。
- **证据与升级**：区分已完成和未完成的检查，呈现证据及其来源；证据不足、工具不可用或权限不足时转人工。

目标架构中知识检索和实时诊断使用不同的数据路径：Glean 连接器索引企业文档，授权工具读取平台状态。工具、数据源和访问范围需要在实际环境中配置和验证。

各项能力如何由 Glean 支持，以及配置和使用边界，详见 [Glean 如何支持核心能力](./glean-capabilities.md)。

## 系统架构

```text
用户 / 内部支持入口
        │
        ▼
Glean Auto mode Agent
  ├── 理解请求、维护对话上下文
  ├── 知识问答 ──► Glean 搜索与连接器 ──► Wiki / Slack / Google Docs
  └── 故障排查 ──► Skill + 正式 runbook
                         │
                         ▼
                    授权诊断工具
                    ├── Kubernetes 状态、事件和日志
                    ├── MongoDB 状态、连接和复制信息
                    ├── PostgreSQL 活动、阻塞和复制信息
                    ├── Oracle 实例、会话、阻塞和 Data Guard 状态
                    └── 监控指标、告警和平台事件
                         │
                         ▼
                诊断结果 / 建议 / 人工升级
```

| 组件 | 职责 |
|---|---|
| Glean Agent | 理解用户目标，检索知识，选择 Skill 和工具，汇总回答或诊断结果。 |
| Skill | 定义特定问题的适用场景、输入、检查步骤、判断依据和输出要求。 |
| 知识源与 runbook | 提供平台规范、操作说明和与环境、版本相符的排查依据。 |
| 诊断工具 | 通过已配置的接口读取实时状态、监控和事件；具体工具名称及接口依环境而定。 |
| 身份与权限 | 限定用户可访问的知识及工具范围；工具服务端负责执行相应授权和审计。 |

Skill 是 Agent 使用的排查指导，不会自行启动，也不提供工具实现或权限。Glean 对 Skills 和 Agent 的说明见 [Skills](https://docs.glean.com/user-guide/assistant/skills) 和 [Agent 与 Skill](https://docs.glean.com/agents/overview/agents-versus-skills)。

## 核心能力

### 知识问答

Agent 回答数据库平台的使用和运维问题，包括数据库类型与服务能力、实例接入、连接配置、权限申请、备份恢复流程以及故障处理规范。用户可以直接用自然语言提问，无须先知道资料位于哪个系统。

| 知识来源 | 内容 | 使用方式 |
|---|---|---|
| 内部 Wiki | 平台指南、操作规范、正式 runbook | 作为操作步骤和平台政策的主要依据，核对适用环境和版本。 |
| Google Docs | 设计文档、技术方案、团队指南 | 补充设计背景、适用范围和实施细节。 |
| Slack | 历史支持问答、故障讨论和经验 | 帮助查找相关案例；结论需与正式文档和当前状态核对。 |

处理请求时，Agent 根据用户问题和当前会话上下文，通过 Glean 检索用户可访问的相关资料；比较来源的适用范围和更新时间后，整理答案、必要步骤和适用条件，并在有可用引用时附上来源。用户打开原文仍需具备源系统权限。没有找到充分依据或资料互相矛盾时，Agent 说明不确定之处，提供可用来源并建议联系平台支持。

例如，用户询问“如何申请生产环境 PostgreSQL 的访问权限？”，Agent 会检索权限申请指南，说明申请入口、所需信息和审批流程，并附上适用文档；如果生产环境流程与测试环境不同，会指出区别。若指南没有覆盖该场景，Agent 会说明缺失的信息，而不是编造审批步骤。

### 故障排查

排查设计采用状态机、版本化 runbook、只读检查执行器和证据契约：Agent 选择假设并解释结果，编排器控制状态、权限和检查顺序，执行器完成固定采集与规则判断。每项判断区分支持、反驳和未知，失败可恢复，重复故障持续跟踪。外部编排器、执行器、状态存储和评估流程均属于待实现及接入的设计，详见 [Troubleshooting 设计](./troubleshooting-design.md)。

目标流程使用“诊断中、等待信息、待处理、已解决”四种状态。本地示例目前实现诊断中和待处理，通过结果字段区分已有报告与需要人工接手；等待信息和恢复验证仍需实现。实际运行时，Glean 应调用部署并配置好的外部诊断工具，本地命令仅用于开发验证。

连接超时场景提供了一个[可运行的本地示例](./skills/database-connection-troubleshooting/agent/README.md)，用模拟数据演示 Runbook、状态和审计；它尚未接入真实 Glean 或平台系统。

通用示例代码放在 [framework](./framework/README.md)，各 Skill 的工具入口、检查规则、Runbook 和模拟数据放在对应的 `skills/` 子目录。各场景根据模拟观测执行示例判断；实际数据源、阈值及正式 runbook 仍需平台团队接入和审核。两者如何连接，可参照[数据库连接超时案例](./connection-timeout-example.md)。

五个 Skill 现共用诊断生命周期和事件存储；之前其他四个场景生成的旧版 SQLite 示例库使用不同结构，请保留旧文件并为新版示例指定新的数据库文件。现有数据库连接示例库的结构保持兼容。

其他场景也提供独立的本地示例：[Kubernetes](./skills/kubernetes-troubleshooting/agent/README.md)、[MongoDB](./skills/mongodb-troubleshooting/agent/README.md)、[PostgreSQL](./skills/postgresql-troubleshooting/agent/README.md) 和 [Oracle](./skills/oracle-troubleshooting/agent/README.md)。本地注册表可以按显式指定的 Skill 加载对应工具，但不会理解正文或根据用户问题自动选择 Skill。

### 代码结构与本地运行

```text
framework/
  skill_runner.py       本地 Skill 名称与工具注册映射
  runbook_executor.py   共用 Runbook 执行、状态和报告
  event_store.py        SQLite 事件、检查及审计
  scenario_engine.py    四类场景的模拟数据适配
  check_rules.py        共享字段和阈值校验
  demo.py               本地示例启动器
skills/<skill>/
  SKILL.md              面向对话 Agent 的场景指导
  agent/tool.py         场景工具入口
  agent/runbook.json    示例检查定义
  agent/fixture.json    模拟数据
  agent/checks.py       各场景的检查和判断规则
tests/                  模拟流程和框架测试
```

从 `database-platform-agent` 目录运行以下命令，不需要第三方依赖（Python 3.10+）：

```powershell
python -B framework/demo.py connection
python -B framework/demo.py postgresql
python -B -m unittest discover -s tests -v
```

`demo.py` 直接加载本地模拟数据，不经过 Skill 元数据分发。若要验证 Skill 工具映射，可运行：

```powershell
'{"target":"orders-db","environment":"demo","start":"2026-01-01T10:00:00Z","end":"2026-01-01T10:15:00Z"}' | python -B framework/skill_runner.py --skill database-connection-troubleshooting
```

该命令显式指定 Skill，读取其名称和工具名，通过本地注册表加载对应 `tool.py`；它不启动 Glean，也不解释 Skill 正文。其他四个 Skill 的工具请求还需要 `scenario` 参数，可在各自的 `fixture.json` 查看可运行输入。默认 `:memory:` 数据库不会在进程退出后保留记录；加 `--db <文件>` 才会持久保存。

### 目标排查流程

1. **识别问题**：根据症状和目标系统选择通用连接、Kubernetes、MongoDB、PostgreSQL 或 Oracle Skill。
2. **收集上下文**：确认实例或集群、环境、故障时间与时区、错误信息和影响范围；缺少必要信息时向用户追问，不要求提供密码、令牌或完整连接串。
3. **检索依据**：读取与系统、版本和环境相符的正式 runbook，历史讨论作为辅助线索。
4. **检查实时状态**：在授权范围内调用只读工具，获取健康状态、连接、日志、监控和事件等与故障相关的证据，记录目标、时间和来源。
5. **分析与跟进**：对照 runbook 比较可能原因；必要时继续检查。数据缺失、过期或相互冲突时，明确保留未验证的假设。
6. **输出结果**：说明已执行的检查、关键证据、可能原因、未完成的检查及建议；无法诊断时提供人工升级所需上下文。

例如，应用报告数据库连接超时，Agent 会确认实例和故障时段，检查实例健康、连接使用量和相关告警。若数据显示连接数接近上限且同期出现容量告警，可将连接容量列为排查方向，并附上证据；没有检查的网络路径仍需标为未排除。该例仅说明流程，实际结论以工具返回的数据为准。

### 多轮对话

Agent 在同一会话中结合先前问题、用户补充和已获得的检查结果理解后续请求。用户可以逐步提供数据库类型、实例、环境、错误码和时间，也可以继续询问某个步骤是否适用于当前环境。具体会话历史的保存和可用范围取决于所使用的入口及配置。

对于排查请求，Agent 会先确认影响下一步检查的必要信息，然后在用户补充后继续；如果用户更换实例、环境或故障时间，Agent 以新信息重新确定检查范围，不将旧目标的结果直接用于新目标。已获得的证据会保留其目标和采集时间，避免把历史结果当作当前状态。

例如：

1. 用户：“数据库连接超时了。”
2. Agent：“请提供数据库类型、实例、环境、故障时间和脱敏错误信息。”
3. 用户：“生产环境 PostgreSQL，实例 `orders-db`，今天 10:00 左右开始，报连接超时。”
4. Agent 确认时区及必要权限后，按该实例和时间范围执行可用检查；用户随后问“连接数正常吗？”，Agent 使用同一上下文回答，并注明所依据的数据时间。

以上是交互示例；若信息或工具不可用，Agent 会明确说明，不能推测已完成检查。

### 证据与人工升级

诊断结果将事实、推断和未知项分开，方便用户和平台人员核对。输出包括：

- **检查范围**：目标实例或集群、环境、故障时间及数据采集时间。
- **已执行检查与证据**：实际调用的检查、关键状态或指标、相关事件，以及可访问的来源或 runbook。
- **诊断判断**：证据支持的可能原因、仍需验证的假设，以及判断所依据的信息。
- **未完成检查和下一步**：权限不足、工具失败、数据缺失或过期等限制，以及可执行的后续建议。

当必要工具不可用、用户无权查看数据、结果不足以定位、来源冲突，或处理涉及需要授权的生产变更时，Agent 应建议转交数据库平台支持人员，并整理上述诊断上下文。是否自动创建工单或发送通知取决于实际接入的工具及授权；未实际执行时，Agent 不声称已完成转交。

例如，监控显示故障时段连接数接近上限，但网络诊断工具超时，Agent 会提供连接数和对应时间作为证据，将连接压力列为可能方向，并注明网络路径尚未验证；升级材料包含实例、故障时间、已检查项目和工具超时信息，而不包含密码或完整连接串。

## 故障排查 Skills

| Skill | 覆盖范围 |
|---|---|
| [数据库连接排查](./skills/database-connection-troubleshooting/SKILL.md) | 连接失败、超时、认证和连接容量的通用排查。 |
| [Kubernetes 排查](./skills/kubernetes-troubleshooting/SKILL.md) | Pod Pending、反复重启、就绪状态和 Service 连接问题。 |
| [MongoDB 排查](./skills/mongodb-troubleshooting/SKILL.md) | 连接压力、副本集状态和慢操作。 |
| [PostgreSQL 排查](./skills/postgresql-troubleshooting/SKILL.md) | 连接压力、阻塞和复制状态。 |
| [Oracle 排查](./skills/oracle-troubleshooting/SKILL.md) | 实例可用性、会话和进程资源、会话阻塞及 Data Guard 延迟。 |

每个 Skill 的 `SKILL.md` 描述适用场景和排查过程；本地注册名依次为 `diagnose_database_connection`、`diagnose_kubernetes`、`diagnose_mongodb`、`diagnose_postgresql` 和 `diagnose_oracle`。这些是本地示例中的映射，不代表 Glean 已注册工具。实际可调用的命令或查询取决于接入工具、部署方式和授权；文档中的命令不意味着 Agent 拥有通用 shell 访问权限。

## 权限与操作边界

Agent 使用配置的用户身份和权限访问知识及诊断工具，结果和引用的可见性受源系统及 Glean 配置影响。只读排查不执行重启、删除资源、终止数据库会话或修改配置。生产修复由授权人员按平台变更及审批流程执行。

Agent 不将历史讨论直接视为正式解决方案，不把实时检查建议描述成已执行的检查，也不在缺少恢复证据时宣称故障已解决。共享诊断结果前应确认接收者有权查看，并对日志和查询结果中的敏感信息脱敏。

## 运维与评估

平台团队维护 runbook、Skill、知识源和工具配置，检查连接器同步及访问权限。变更后使用模拟或脱敏故障验证 Skill 选择、工具调用、结果与证据的对应关系，以及权限不足、超时和无数据时的人工升级流程。

持续关注知识回答的正确性和来源支持率、诊断有效率、工具失败率、响应时间、用户反馈及转人工情况。

## 相关文档

- [Glean 如何支持核心能力](./glean-capabilities.md)：Glean 功能、配置依赖与使用边界。
- [Glean 与 LangGraph 比较](../ref/glean-vs-langgraph.md)：两者的定位和编排能力。
