---
name: kubernetes-troubleshooting
tool: diagnose_kubernetes
description: Troubleshoot Kubernetes workloads with Pending, CrashLoopBackOff, readiness, or Service connectivity problems using authorized read-only cluster diagnostics.
---

# Kubernetes 工作负载故障排查

本场景的[本地 Agent 示例](./agent/README.md)使用模拟数据展示排查流程；真实工具和权限需另行接入。

遵循[共用 Troubleshooting 设计](../../troubleshooting-design.md)：按假设选择检查，将判断标记为支持、反驳或未知，并记录证据范围、来源及未完成项。

## 适用范围和输入

适用于 Pod 无法启动、反复重启、未就绪或 Service 无法访问。确认集群 context、namespace、工作负载或 Pod、故障时间和影响范围；Service 问题还需名称与端口。不接受密码或令牌。先确认目标和访问权限。以下命令是工具能力的参考，只有在工具实际支持并授权时才能执行；占位符由工具参数提供，不拼接未经验证的 shell 输入。

## 检查流程

1. 按目标 namespace 读取 `kubectl --context <context> -n <namespace> get pods -o wide` 和 `kubectl --context <context> -n <namespace> describe pod <pod>`，记录状态、重启次数、容器退出原因、探针和近期事件。获取失败时记录错误。
2. 对 Pending，检查 describe 中调度事件（资源不足、污点或亲和性）和 PVC 状态；对 ImagePullBackOff，查看镜像拉取事件；对 CrashLoopBackOff，检查退出码、上次终止原因，并按需读取 `kubectl --context <context> -n <namespace> logs <pod> -c <container> --previous --tail=100`。日志可能包含敏感信息，只取必要片段并脱敏。
3. 对 Running 但未 Ready，检查 readiness probe 失败事件和应用日志，结合重启及负载判断；Running 不代表服务可用，OOMKilled 也需结合内存指标与限制确认。
4. 对 Service 连接问题，读取 `kubectl --context <context> -n <namespace> describe service <service>` 和 `kubectl --context <context> -n <namespace> get endpointslice -l kubernetes.io/service-name=<service>`；比较 selector、目标端口和就绪 endpoint。没有 endpoint 可指向 selector 或就绪问题，不能单独证明网络根因。DNS、网络策略和客户端路径需要各自的诊断证据。
5. 输出目标、时间、已检查项、关键事件或指标、可能原因及未验证项，并引用对应的正式 runbook。无权限、日志缺失或证据不足时转交平台团队。

仅做只读检查，不执行 exec、debug、重启、删除或修改资源。集群信息、事件和日志按权限过滤和脱敏。

参考：[Debug Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/)、[Debug Services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)。
