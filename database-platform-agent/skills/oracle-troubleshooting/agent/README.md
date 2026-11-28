# Oracle 排查示例

本目录保存 Oracle 场景的工具入口 `tool.py`、Runbook 和模拟数据，检查由[场景适配器](../../../framework/scenario_engine.py)处理，事件生命周期和存储与其他 Skill 共用。它不连接真实系统，也不执行修复。

从 `database-platform-agent` 目录运行：

```powershell
python -B framework/demo.py oracle
python -B -m unittest discover -s tests -v
```

可修改或复制 `fixture.json` 并使用 `--fixture 文件路径`；支持的场景列在 `runbook.json` 中。未提供相应检查数据时返回未知并建议人工接手。数据源、真实授权与生产工具服务仍需实现。

## 模拟观测和判断

判断代码位于 [checks.py](./checks.py)，检查数据还必须提供覆盖故障窗口的 `start`、`end` 和 `source`。缺失、无效或状态不认识时返回未知。各场景的主要字段：

+- `availability`：`availability_state` 为 `unavailable` 或 `available`。
- `resources`：`utilization`、`effective_limit` 和 `risk_ratio`。
- `blocking`：`blocked_sessions` 和 `blocked_limit`。
- `data_guard`：`role: standby`、`data_fresh: true`、`lag_seconds` 和 `lag_limit_seconds`。

阈值由输入提供，仅用于示例。真实适配器需核实目标、角色和历史覆盖，按正式 Runbook 提供可追溯的数据与阈值。
