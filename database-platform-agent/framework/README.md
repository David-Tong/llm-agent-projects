# 本地诊断框架

这个目录提供五个 Skill 共用的本地执行流程。它是模拟原型，不是 Glean 服务，也不提供真实身份认证。

```text
skill_runner.py 读取已指定 Skill → load_tool 找到场景 tool.py
  → 场景工具加载 Runbook、数据源和检查规则
  → runbook_executor.py 校验 Runbook 并逐项检查
  → event_store.py 保存事件和检查，返回诊断报告
```

| 文件 | 职责 |
|---|---|
| [skill_runner.py](./skill_runner.py) | 校验 Skill 名称与工具注册表，加载对应的场景工具。 |
| [runbook_executor.py](./runbook_executor.py) | 校验 Runbook，管理诊断过程，调用场景检查并汇总结果。 |
| [event_store.py](./event_store.py) | 校验请求时间，使用 SQLite 保存事件、检查和审计。 |
| [scenario_engine.py](./scenario_engine.py) | 将四个多场景示例的 Runbook 和模拟数据适配给执行器。 |
| [check_rules.py](./check_rules.py) | 提供数值、阈值和状态校验的共用函数。 |
| [demo.py](./demo.py) | 通过同一个工具注册表启动五个本地示例；连接场景还支持读取或恢复已有事件。 |

各场景的 `tool.py`、`checks.py`、`runbook.json` 和 `fixture.json` 位于对应 `skills/` 目录。数据库连接场景支持注入 HTTPS 数据源；其他四个场景目前使用模拟数据。五个场景共用执行器和存储，但 Runbook 输入形式不同：连接场景提供检查列表，其他场景由 `scenario_engine.py` 根据 `scenario` 选择检查列表。

从 `database-platform-agent` 目录运行 `python -B framework/demo.py connection` 或 `python -B framework/demo.py postgresql`；测试使用 `python -B -m unittest discover -s tests -v`。显式读取 Skill 元数据的命令及完整追踪见[数据库连接超时案例](../connection-timeout-example.md)。
