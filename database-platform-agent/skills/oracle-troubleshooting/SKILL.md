---
name: oracle-troubleshooting
tool: diagnose_oracle
description: Diagnose Oracle Database availability, connection pressure, blocking sessions, and Data Guard lag using authorized read-only diagnostics.
---

# Oracle 数据库故障排查

本场景的[本地 Agent 示例](./agent/README.md)使用模拟数据展示排查流程；真实工具和权限需另行接入。

遵循[共用 Troubleshooting 设计](../../troubleshooting-design.md)：按假设选择检查，将判断标记为支持、反驳或未知，并记录证据范围、来源及未完成项。

## 适用范围和输入

适用于 Oracle 数据库连接失败、会话或进程资源紧张、会话阻塞和 Data Guard 延迟。确认数据库及实例、环境、版本、故障时间与时区、错误码、影响范围、是否为 RAC、容器数据库或 Data Guard 部署。不要收集密码、令牌或完整连接串。

以下查询需通过获授权的只读诊断工具执行，动态性能视图需要相应权限，字段和可见范围依版本与部署配置而异。明确实例、容器及主备角色；单实例 `V$` 视图不能代表整个 RAC 集群，必要时由授权工具按实例检查或使用相应 `GV$` 视图。

## 排查流程

1. **可用性和连接**：先查看外部监控、告警和客户端报错。如果能够连接，读取实例状态：

   ```sql
   SELECT instance_name, status, database_status FROM v$instance;
   ```

   若无法连接，改用外部实例、监听器和网络监控；不把连接失败直接归因于数据库宕机。

2. **资源使用**：在有权限时检查会话和进程资源的当前、历史最高与限制：

   ```sql
   SELECT resource_name, current_utilization, max_utilization, limit_value
   FROM v$resource_limit
   WHERE resource_name IN ('processes', 'sessions');
   ```

   结合故障时段的监控趋势、错误码和应用连接池分析。`max_utilization` 是实例启动以来的最高值，不一定出现在故障时段；限制值可能是 `UNLIMITED`，不直接按数字处理。

3. **阻塞和等待**：查询当前阻塞会话信息，结合业务影响与等待时间分析：

   ```sql
   SELECT sid, serial#, status, wait_class, event,
          seconds_in_wait, blocking_instance, blocking_session
   FROM v$session
   WHERE blocking_session_status = 'VALID';
   ```

   结果为当前快照；无结果不能排除历史阻塞。RAC 场景关注阻塞实例，结合监控或授权工具确认跨实例关系；不要输出 SQL 文本、参数或敏感业务数据。

4. **Data Guard**：仅在适用且已确认目标为备用库时读取延迟：

   ```sql
   SELECT name, value, unit, time_computed, datum_time
   FROM v$dataguard_stats
   WHERE name IN ('transport lag', 'apply lag');
   ```

   检查指标及数据时间是否新鲜，并结合历史监控、传输和应用状态分析。主库查询此视图不会返回行；无结果或过期数据不表示没有延迟。

5. **结论与升级**：列出实例、容器、采样时间、已执行的检查、关键证据、可能原因及未验证项。视图权限不足、连接不可用、数据过期或证据冲突时说明限制并转交数据库平台团队。

仅执行只读诊断，不终止会话、修改参数、重启实例或切换主备。查询和日志按最小权限获取并脱敏；历史诊断工具和报告按组织许可及权限使用。

参考：[Oracle Data Guard 监控](https://docs.oracle.com/en/database/oracle/oracle-database/21/haovw/monitor-oracle-data-guard-configuration.html)、[V$DATAGUARD_STATS](https://docs.oracle.com/en/database/oracle/oracle-database/19/refrn/V-DATAGUARD_STATS.html)。
