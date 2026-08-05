# SafeCode Harness

本地安全 Coding Agent Harness：自研 agent 主循环 + 治理护栏（WorkspaceFence / Guardrail / HITL）+ 测试反馈回灌。

> 本文档在规约阶段为大纲占位。实现与分发就绪后，必须补全：项目简介、安装、运行、分发命令、目录结构、安全边界说明。

## 简介

（实现后补全）

## 安装

（实现后补全：Python 开发安装 / Docker 获取）

## 运行

（实现后补全：`safecode serve` / `docker run` / 本地 `safecode run`）

## 分发命令

```bash
docker build -t safecode-harness .
docker run -p 8000:8000 -e MODE=demo safecode-harness
```

## 目录结构

见 `SPEC.md` §12。

## 安全边界说明

- API Key 使用操作系统钥匙串存储；禁止提交到 Git。
- 演示镜像默认 MockLLM，不包含真实 key。
- 所有工具调用受 WorkspaceFence 与 Guardrail 约束；`ask` 级动作需 HITL 批准。

## 已知限制

- 演示模式仅沙箱示例仓库。
- 符号链接逃逸检测在不同 OS 上能力不同；无法验证时 fail-closed。
