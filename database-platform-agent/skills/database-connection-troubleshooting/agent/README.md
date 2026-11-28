# 数据库连接排查示例

这个目录保存连接排查场景的实现：`checks.py` 定义判断，`diagnostic_tools.py` 实现三个只读工具、注册表和数据源适配器；`tool.py` 是场景入口；`runbook.json` 和 `fixture.json` 分别定义检查及模拟数据。通用编排、事件存储和本地启动器位于项目的 [framework](../../../framework/)；测试位于 [tests](../../../tests/)。

三个 Runbook 工具分别是 `instance_health`、`connection_capacity` 和 `network_path`，由 `DiagnosticTools.REGISTRY` 映射到 [diagnostic_tools.py](./diagnostic_tools.py) 中同名函数。函数调用数据源的 `fetch`：默认 `FixtureSource` 返回模拟数据；`HttpReadOnlySource` 可向预配置的 HTTPS 诊断服务发送只读 GET 请求。

HTTPS 服务需要分别提供 `/instance-health`、`/connection-capacity`、`/network-path`，接收 `target`、`environment`、`start`、`end` 查询参数，返回 JSON 对象，包含匹配的 `target`、`environment`、覆盖故障窗口的 `start`、`end` 和 `source`。健康与网络检查还需 `abnormal` 布尔值；容量检查需要 `used`、`limit`、`risk_ratio`。异常可返回 `error`；缺失字段、无数据或时间覆盖不足会保留未知。

Python 集成时可向 `diagnose_database_connection(..., source=HttpReadOnlySource(...))` 注入 HTTPS 数据源和基于可信身份的授权回调。调用方及远端服务均需实施真实认证授权；这里没有实现身份提供方、Glean 网络服务或真实监控后端，也没有部署任何接口。HTTP 适配器限制 HTTPS、超时、重定向和响应大小；凭据由部署方安全注入，不应放在 Skill 或 Runbook 里。

本地从 `database-platform-agent` 目录运行（Python 3.10+）：

```powershell
python -B framework/demo.py connection --db demo.sqlite3
python -B -m unittest discover -s tests -v
```

也可以模拟 Skill 工具映射，传入结构化参数：

```powershell
'{"target":"orders-db","environment":"demo","start":"2026-01-01T10:00:00Z","end":"2026-01-01T10:15:00Z"}' | python -B framework/skill_runner.py --db demo.sqlite3
```

输出中的事件 ID 可用 `python -B framework/demo.py connection --db demo.sqlite3 --resume <event_id>` 查看。默认模拟数据中网络检查超时，结果是 `PENDING`、`needs_review`；没有提交工单或验证恢复。

端到端关系见[连接超时案例](../../../connection-timeout-example.md)。本地示例不启动 Glean，也不提供网络服务、真实认证、生产监控或自动修复。实际接入需要单独部署并配置工具服务、权限和只读数据适配器。
