---
name: postgresql-troubleshooting
tool: diagnose_postgresql
description: Diagnose PostgreSQL connection pressure, blocking, and replication health using authorized read-only monitoring and database queries.
---

# PostgreSQL 故障排查

本场景的[本地 Agent 示例](./agent/README.md)使用模拟数据展示排查流程；真实工具和权限需另行接入。

遵循[共用 Troubleshooting 设计](../../troubleshooting-design.md)：按假设选择检查，将判断标记为支持、反驳或未知，并记录证据范围、来源及未完成项。

## 适用范围和输入

适用于连接失败、连接数过高、阻塞和复制异常。确认实例、数据库、环境、版本、故障时间与时区、错误信息、影响范围和主备角色。不收集密码或完整连接串。以下只读查询需通过经授权的数据库诊断工具执行；状态视图的可见范围取决于角色权限和版本。

## 检查流程

1. 检查监控与告警中的可用性和连接趋势；查询当前连接状态及配置上限：

   ```sql
   SELECT state, count(*) FROM pg_stat_activity GROUP BY state ORDER BY count(*) DESC;
   SHOW max_connections;
   ```

   比较连接池、保留连接及监控历史。接近 `max_connections` 只是线索，实际可用容量受保留连接和部署配置影响。
2. 检查阻塞关系，仅返回诊断必需的进程和等待信息：

   ```sql
   SELECT pid, state, wait_event_type, wait_event,
          now() - query_start AS query_age, pg_blocking_pids(pid) AS blockers
   FROM pg_stat_activity
   WHERE cardinality(pg_blocking_pids(pid)) > 0;
   ```

   与故障时间、事务时长及指标对照。等待事件或长查询本身不等于根因；不输出完整 SQL、参数或敏感数据。
3. 按实例角色检查复制。主库可查询 `SELECT application_name, state, sync_state, write_lag, flush_lag, replay_lag FROM pg_stat_replication;`，备库可查询 `SELECT pg_is_in_recovery(), pg_last_xact_replay_timestamp();`。空值、无 WAL 活动或没有连接的 standby 都可能影响解读，不能仅凭时间戳断定复制延迟；结合 WAL 位置、监控和拓扑判断。
4. 若连接根本无法建立，停止数据库内查询，改查外部健康、网络和认证证据。权限不足、数据缺失或托管服务限制时说明未完成的检查并升级。
5. 输出目标、采样时间、已执行检查、证据、假设、未验证项和来源；未经恢复验证不宣称故障解决。

仅执行只读诊断，不终止会话、修改参数、重启或切换主备。动态视图是当前快照，不代替故障时段历史监控。

参考：[PostgreSQL 监控统计](https://www.postgresql.org/docs/current/monitoring-stats.html)、[系统信息函数](https://www.postgresql.org/docs/current/functions-info.html)。
