---
name: mongodb-troubleshooting
tool: diagnose_mongodb
description: Diagnose MongoDB connection saturation, replica set health, and slow operations using authorized read-only diagnostics and monitoring data.
---

# MongoDB 故障排查

本场景的[本地 Agent 示例](./agent/README.md)使用模拟数据展示排查流程；真实工具和权限需另行接入。

遵循[共用 Troubleshooting 设计](../../troubleshooting-design.md)：按假设选择检查，将判断标记为支持、反驳或未知，并记录证据范围、来源及未完成项。

## 适用范围和输入

适用于连接失败或耗尽、复制异常和操作缓慢。确认集群或实例、环境、MongoDB 版本、部署方式（Atlas、自建、副本集或分片）、故障时间、错误信息和影响范围；不收集密码或完整连接串。使用获授权的监控工具或只读诊断接口，以下 `mongosh` 命令是参考，不代表 Agent 已有 shell 访问权限。

## 检查流程

1. 查询实例健康、近期告警及连接趋势。若权限允许，在目标节点读取 `db.serverStatus().connections`，比较 `current`、`available` 和历史趋势；结合部署限制及应用连接池判断是否接近容量。连接数高本身不能证明连接风暴或根因。
2. 对副本集，读取 `rs.status()`，检查各成员状态、健康和复制时间，结合监控中各节点复制延迟、选举事件及故障时间；确认所连接的节点和拓扑。独立节点或不支持该命令的托管环境使用对应监控接口，不把无结果当作健康。
3. 对慢操作，在具有相应权限时用受控接口查看 `$currentOp` 或性能监控，按时间和实例缩小范围，记录耗时、等待或锁相关信息；避免返回查询参数及文档内容。快照只能反映采样时刻，结合历史延迟、CPU、磁盘和正式 runbook 判断。
4. 对认证或网络错误，按错误类型分别检查认证配置和客户端到服务的路径；无法获取证据时保留假设，勿将连接容量高等同于认证失败原因。
5. 输出目标、采样时间、证据、可能原因、未检查项和参考来源；访问受限、命令不支持或数据不足时转交数据库平台团队。

仅执行只读检查，不改变配置、终止操作、执行故障切换或重启。`serverStatus`、副本集状态及操作详情可能需要额外权限；字段和接口依版本与部署方式而异。敏感日志和操作详情应过滤脱敏。

参考：[连接风暴排查](https://www.mongodb.com/docs/manual/troubleshooting/connection-storms/)、[serverStatus](https://www.mongodb.com/docs/manual/reference/command/serverstatus/)、[$currentOp](https://www.mongodb.com/docs/manual/reference/operator/aggregation/currentop/)。
