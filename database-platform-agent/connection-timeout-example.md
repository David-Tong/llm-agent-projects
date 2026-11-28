# 数据库连接超时：框架与 Skill 如何配合

本文跟踪一次**本地模拟请求**，逐行说明从 Skill 工具名到检查结果的调用关系。示例使用 `demo` 环境的预设数据，不连接真实数据库，也不启动 Glean。

```text
本地输入
  → framework/skill_runner.py 读取 SKILL.md、校验注册表、加载工具
  → 连接 Skill 的 agent/tool.py 加载 Runbook 并调用通用执行器
  → framework/runbook_executor.py 按 Runbook 编排检查
  → 连接 Skill 的 agent/checks.py 检查 fixture.json 中的模拟数据
  → framework/event_store.py 保存检查 → 汇总结果返回
```

Glean 的目标接入路径放在文末：目前没有 Glean 工具注册、网络服务或真实身份授权，不能把本地运行当作生产接通。

## 1. 输入：希望检查哪个目标？

用户可能会说：“`orders-db` 连接超时，请帮我看看。”目标部署中，由 Glean Agent 使用 [SKILL.md](./skills/database-connection-troubleshooting/SKILL.md) 与用户对话，收集目标、环境和故障时间。本地示例不处理自然语言，直接给出结构化输入：

```json
{
  "target": "orders-db",
  "environment": "demo",
  "start": "2026-01-01T10:00:00Z",
  "end": "2026-01-01T10:15:00Z"
}
```

这些值与本地 [fixture.json](./skills/database-connection-troubleshooting/agent/fixture.json) 中的目标、环境和时间窗口一致。真实部署中客户端位置、错误码和影响范围也可能帮助诊断，但当前工具函数只接受上述四个字段。

## 2. Skill 定义：应该调用什么工具？

**来源：[skills/database-connection-troubleshooting/SKILL.md](./skills/database-connection-troubleshooting/SKILL.md)，文件开头：**

```yaml
name: database-connection-troubleshooting
description: Diagnose database connection failures and timeouts using authorized read-only live diagnostics and platform runbooks; use when a user reports database connectivity, authentication, or connection saturation problems.
tool: diagnose_database_connection
```

`name` 标识 Skill，`description` 描述适用问题，`tool` 给出本地工具名。Skill 正文还指导对话 Agent 追问信息并解释结果。**这份文件只是指导和元数据，不会自己调用 Python 函数。**

## 3. 本地框架：工具名怎样找到 Python 函数？

**来源：[framework/skill_runner.py](./framework/skill_runner.py)，`REGISTRY`：**

```python
REGISTRY = {
    "database-connection-troubleshooting": "diagnose_database_connection",
    "kubernetes-troubleshooting": "diagnose_kubernetes",
    "mongodb-troubleshooting": "diagnose_mongodb",
    "postgresql-troubleshooting": "diagnose_postgresql",
    "oracle-troubleshooting": "diagnose_oracle",
}
```

`load_skill` 读取 Skill 元数据，并核对 `name` 与 `tool` 是否和注册表匹配。然后 `run_skill` 调用 `load_tool`，由后者定位到这个 Skill 目录下的 `agent/tool.py`，加载文件并按注册表中的工具名查找函数：

**来源：[framework/skill_runner.py](./framework/skill_runner.py)，`load_tool` 中的实际代码：**

```python
tool_file = HERE.parent / "skills" / skill_name / "agent" / "tool.py"
tool_dir = str(tool_file.parent)
if tool_dir not in sys.path:
    sys.path.insert(0, tool_dir)
spec = importlib.util.spec_from_file_location("local_" + skill_name.replace("-", "_"), tool_file)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
return getattr(module, REGISTRY[skill_name])
```

本例的路径因此是 [skills/database-connection-troubleshooting/agent/tool.py](./skills/database-connection-troubleshooting/agent/tool.py)。`getattr` 找到该文件中的 `diagnose_database_connection` 函数，再由 `run_skill` 把第 1 步的输入传给它。工具名与注册表不匹配时，`load_skill` 会报错。

这只是本地框架的映射；Glean 不使用这里的 Python 注册表。

## 4. 场景工具：怎样调用通用执行器？

**来源：[连接 Skill 的 agent/tool.py](./skills/database-connection-troubleshooting/agent/tool.py)：**

```python
from checks import FixtureTools, HERE, Store, execute_check, connection_next_step
from runbook_executor import RunbookExecutor
```

同一文件中的工具函数先检查参数名，再加载数据源和 Runbook，最后调用 `RunbookExecutor`：

```python
tools = DiagnosticTools(source) if source is not None else FixtureTools(json.loads(Path(fixture_path).read_text(encoding="utf-8")))
runbook = json.loads((HERE / "runbook.json").read_text(encoding="utf-8"))
store = Store(db_path)
try:
    return RunbookExecutor(store, tools, execute_check, connection_next_step).start(arguments, runbook)
finally:
    store.db.close()
```

调用 `start` 的这一行，是场景工具启动通用 Runbook 执行器的位置。`Store` 管理事件记录；默认 `FixtureTools` 模拟数据读取和目标授权。调用方也可以注入数据源；真实授权与服务端权限校验仍需部署方实现。

## 5. 场景规则怎样交给通用框架？

场景工具在创建 [RunbookExecutor](./framework/runbook_executor.py) 时，传入 [checks.py](./skills/database-connection-troubleshooting/agent/checks.py) 中的两个函数：

- `execute_check`：读取检查数据，并执行连接场景的判断规则。
- `connection_next_step`：根据结果生成连接场景的下一步建议。

因此，通用执行器负责事件生命周期；具体检查和建议留在连接 Skill。无需再创建一个连接专属 Agent。

## 6. 通用框架：怎样按 Runbook 执行检查？

**来源：[framework/runbook_executor.py](./framework/runbook_executor.py)，`start`：**

```python
def start(self, request, runbook):
    validate_request(request)
    validate_runbook(runbook)
    event_id = self.store.create(request, runbook)
    return self.resume(event_id)
```

它先校验请求和 Runbook、保存事件，再由 `resume` 按 Runbook 的 `steps` 逐项执行。空检查列表、重复 ID 或没有必需检查的 Runbook 会被拒绝。**Runbook 来源：[连接 Skill 的 agent/runbook.json](./skills/database-connection-troubleshooting/agent/runbook.json)，以下为 `steps` 数组的三个元素：**

```json
{"id": "health", "version": "1", "tool": "instance_health", "hypothesis": "实例不可用", "required": true},
{"id": "capacity", "version": "1", "tool": "connection_capacity", "hypothesis": "连接容量达到示例风险条件", "required": true},
{"id": "network", "version": "1", "tool": "network_path", "hypothesis": "客户端网络路径异常", "required": true}
```

**来源：[framework/runbook_executor.py](./framework/runbook_executor.py)，`resume` 中的循环：**

```python
for step in runbook["steps"]:
    self.store.save_check(event_id, step["id"], self.execute_check(step, request, self.tools))
```

`self.execute_check` 就是第 5 步注入的连接场景函数。Runbook 只指定检查项，本身不执行查询。

## 7. Runbook 的三个工具怎样执行？

`RunbookExecutor` 顺序读取 Runbook 的三项检查。对每项检查，`execute_check` 调用 `tools.read(step["tool"], request)`。名称到实现的映射在 [agent/diagnostic_tools.py](./skills/database-connection-troubleshooting/agent/diagnostic_tools.py) 的 `DiagnosticTools.REGISTRY`：

```python
REGISTRY = {"instance_health": instance_health, "connection_capacity": connection_capacity, "network_path": network_path}
```

同一个文件定义了三个同名函数。它们各自调用数据源的 `fetch`；默认数据源 `FixtureSource` 返回模拟值。可选的 `HttpReadOnlySource` 向部署方提供的 HTTPS 诊断服务请求数据，接口契约见[场景 README](./skills/database-connection-troubleshooting/agent/README.md)。当前仓库没有该服务、真实身份系统或生产数据，因此下面使用的是 fixture，不是线上查询。

### 7.1 实例健康：`instance_health`

Runbook 的 `health` 步骤选择 `instance_health`。注册表调用同名函数，数据源返回 [fixture.json](./skills/database-connection-troubleshooting/agent/fixture.json) 的 `checks.instance_health`：覆盖故障窗口，`abnormal` 为 `false`，来源为 `fixture://health/1`。[checks.py](./skills/database-connection-troubleshooting/agent/checks.py) 校验来源与时间后，将“实例不可用”标为 `refuted`。这只说明模拟数据不支持该命题，不能证明整个系统正常。

### 7.2 连接容量：`connection_capacity`

`execute_check` 根据 Runbook 的 `tool` 值调用 `tools.read`。本例的 `FixtureTools.read` 从 `fixture.json` 中读取模拟观测：

**来源：[连接 Skill 的 agent/fixture.json](./skills/database-connection-troubleshooting/agent/fixture.json)，`checks` 中的容量数据：**

```json
"connection_capacity": {"start": "2026-01-01T10:00:00Z", "end": "2026-01-01T10:15:00Z", "used": 92, "limit": 100, "risk_ratio": 0.9, "source": "fixture://capacity/1"}
```

**来源：[连接 Skill 的 agent/checks.py](./skills/database-connection-troubleshooting/agent/checks.py)，容量判断：**

```python
result["observation"] = {"used": used, "limit": limit, "risk_ratio": threshold}
result["assessment"] = "supported" if used / limit >= threshold else "refuted"
```

在这组模拟数据中，`92 / 100 >= 0.9`，因此容量风险命题为 `supported`。Runbook 指定检查，Python 实现场景规则，fixture 提供观测和示例阈值。`fixture://` 是模拟来源，生产规则、阈值和数据源需要另行审核和接入。

### 7.3 网络路径：`network_path`

Runbook 的 `network` 步骤选择 `network_path`。同名函数从数据源读取 `checks.network_path`；当前 fixture 返回 `error: timeout`。`execute_check` 将执行状态记为 `failed`、判断记为 `unknown`，继续保留网络问题这一未验证方向。

三个工具都在 [diagnostic_tools.py](./skills/database-connection-troubleshooting/agent/diagnostic_tools.py) 中单独定义，`FixtureSource` 和 `HttpReadOnlySource` 只是不同的数据源。HTTP 适配器能发送只读请求，但必须由部署方提供真正的健康、容量和网络诊断服务及可靠授权；它不自行探测网络或数据库。

## 8. 结果如何返回？

三项检查结束后，[RunbookExecutor.report](./framework/runbook_executor.py) 汇总目标、事件 ID、Runbook 版本、检查证据、状态和下一步。根据当前 fixture：

| 检查 | 本地模拟结果 | 判断 |
|---|---|---|
| 实例健康 | `abnormal: false` | `refuted`：模拟证据不支持实例不可用。 |
| 连接容量 | 使用 92、上限 100、阈值 0.9 | `supported`：达到示例容量风险条件，不代表根因已确定。 |
| 网络路径 | `timeout` | `unknown`：检查失败，不能视为正常。 |

因为必要的网络检查未知，报告为 `PENDING`、`needs_review`，建议人工补查。返回链是：

```text
RunbookExecutor.report
  → resume → start
  → tool.py 的 diagnose_database_connection
  → skill_runner.py 的 run_skill
  → 本地命令输出 JSON
```

事件和检查由 [framework/event_store.py](./framework/event_store.py) 的 `Store` 保存。默认数据库为 `:memory:`，进程结束后不保留；指定 `--db` 文件才会持久化。本例不创建工单、不发送通知，也不验证恢复。

### 如果要继续处理，下一步是什么？

下面是假设的人工处理过程，**不是上述本地运行产生的结果**：

1. 值班人员拿到报告后，先核对连接容量的真实监控与拒绝事件，并让网络人员补查刚才超时的客户端路径。
2. 假设进一步证据显示：订单服务扩容后连接池总配置超过可用容量，而网络路径检查正常。人员据此将连接池配置列为主要原因；如果这些证据不存在，就继续保留多个假设。
3. 假设授权人员按变更流程调整连接池配置。Agent 不执行该变更，也不会因为给出建议就声称已经修复。
4. 处理后，人员按团队规定的观察窗口检查连接拒绝、超时率和业务成功率，记录目标、时间和来源；只有证据支持恢复时，才在实际事件系统中标记解决。监控缺失或故障复发时继续处理。

当前代码只输出待处理报告，**没有实现**上述真实补查、人工交接、生产变更或恢复观察。

## 9. 自己运行这条本地链路

在 `database-platform-agent` 目录执行（Python 3.10+）：

```powershell
'{"target":"orders-db","environment":"demo","start":"2026-01-01T10:00:00Z","end":"2026-01-01T10:15:00Z"}' | python -B framework/skill_runner.py --skill database-connection-troubleshooting
python -B -m unittest discover -s tests -v
```

第一个命令显式指定 Skill 并打印模拟报告，第二个命令验证本地流程。更多运行方式见[连接示例 README](./skills/database-connection-troubleshooting/agent/README.md)。

## 10. 未来怎样接入 Glean？

目标流程是：Glean Agent 根据用户问题使用已配置的 Skill，收集参数并调用已注册的诊断工具；工具配置关联到外部服务，服务校验真实身份和目标权限，再调用诊断入口，并将报告返回 Glean。Glean 向用户解释证据；人工按流程处理后，还需要验证恢复。

目前缺少工具服务、Glean 注册、真实数据适配器、生产授权和恢复验证。`skill_runner.py` 只能验证本地映射，不代表 Glean 已能调用 Python，也不能根据 Skill 正文自动决策或完成生产修复。
