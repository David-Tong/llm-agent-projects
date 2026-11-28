---
name: database-connection-troubleshooting
description: Diagnose database connection failures and timeouts using authorized read-only live diagnostics and platform runbooks; use when a user reports database connectivity, authentication, or connection saturation problems.
tool: diagnose_database_connection
---

# 数据库连接故障排查

遵循[共用 Troubleshooting 设计](../../troubleshooting-design.md)：按假设选择检查，将判断标记为支持、反驳或未知，并记录证据范围、来源及未完成项。

本目录的[本地示例](./agent/README.md)展示 Runbook、通用执行器和模拟只读工具的实现；真实环境的工具和授权需要另行接入。

本 Skill 定义数据库连接故障的通用排查流程。具体工具和判断标准以数据库平台的实际环境及正式 runbook 为准。

## Skill 如何使用诊断工具

当数据库连接失败或超时时，Glean 中使用本 Skill 的对话 Agent 收集目标实例 `target`、环境 `environment` 和带时区的故障窗口 `start`、`end`。这四项缺失时追问；不要求密码、令牌或完整连接串。工具可用且目标授权时，将这四项作为结构化参数调用已配置的 `diagnose_database_connection` 工具。工具返回 `event_id`、状态、各检查的执行结果、判断和证据；根据这些字段解释结果，未知或失败不能当作正常，不宣称已修复或已转交。

本仓库的[本地入口](../../framework/skill_runner.py)读取此文件的 `name` 和 `tool` 元数据，通过本地注册表调用[场景工具函数](./agent/tool.py)，由它加载 runbook 并调用[通用执行器](../../framework/runbook_executor.py)逐项检查。这个入口不解析 Markdown 的自然语言步骤，也不是已注册的 Glean 工具。部署时需要把该契约实现为受认证保护的工具服务，在 Glean 中配置工具及本 Skill，并在服务端校验调用者对目标的权限。若工具未配置或不可用，明确说明并按下方通用流程使用其他已授权能力或建议人工接手，不得假装调用成功。

## 目标与边界

定位连接失败或超时的可能原因，提供可核实的下一步。仅使用授权的只读工具，不执行变更、重启、终止连接或任意 SQL。不要求用户提供密码、令牌或完整连接串。工具名称与参数以实际配置为准，不得声称执行了未执行的检查。

## 流程

1. 确认实例、环境、故障时间、客户端位置、数据库类型、错误码和影响范围；缺少必要信息时追问，提醒用户脱敏。
2. 检索适用于数据库、环境和版本的正式 runbook，历史讨论仅作线索。
3. 确认身份和目标范围获得授权。使用可用的只读工具读取实例健康、连接容量、错误率、近期事件及可用的网络或认证诊断，记录来源和时间。
4. 对照实际证据和 runbook，区分网络、实例可用性、连接容量、认证或授权等假设。证据不足时标记为未确认，不推断根因。
5. 输出检查目标、时间、已执行检查、关键证据、可能原因、带来源的建议及需要的后续信息；避免输出敏感数据。
6. 工具缺失、权限不足、超时、证据过期或冲突时，说明限制并按团队流程转交支持人员。生产修复由授权人员按正式流程处理。

## 完成标准

提供可追溯的证据和有依据的判断，或说明无法完成诊断的原因及人工升级所需信息。未经验证，不得宣称问题已解决。
