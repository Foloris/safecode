# SafeCode Harness

本地安全 Coding Agent Harness：自研 agent 主循环 + 治理护栏（WorkspaceFence / Guardrail / HITL）+ 测试反馈回灌。  
让开发者在指定 workspace 内放心把 coding agent「放开跑」——危险动作可拦截、可人工审批。

## 简介

- **Agent = LLM + Harness**：本仓库交付的是自研 harness 内核（非 LangChain AgentExecutor 等高层框架）。
- **主贡献：治理** — 工作区围栏、规则护栏、HITL 状态机；均可用 MockLLM 做确定性单测。
- **双模式**：`local` 对本机仓库；`demo` 使用沙箱示例仓 + 默认 MockLLM（适合公网演示）。

## 安装

要求：Python 3.11+（推荐 3.12）。

```bash
# 国内可加清华镜像
pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 运行

```bash
# 查看 / 配置 / 清除 API Key（OS 钥匙串，不回显明文）
safecode cred status
safecode cred set
safecode cred clear

# 启动 WebUI + API（默认读 safecode.default.yaml，MODE=demo）
safecode serve --host 127.0.0.1 --port 8000

# 浏览器打开 http://127.0.0.1:8000
```

一键测试：

```bash
make test
# 或
pytest -q

# 机制演示（SPEC §10.2）
make demo-mechanisms
```

## 分发命令

```bash
docker build -t safecode-harness .
docker run -p 8000:8000 -e MODE=demo safecode-harness
```

镜像默认 `MODE=demo`，**不包含 API Key**。本地挂载仓库示例：

```bash
docker run -p 8000:8000 -e MODE=local -v /path/to/repo:/workspace -e SAFECODE_API_KEY=... safecode-harness
```

> 容器内用环境变量注入 key 时，进程环境可见；本机非容器场景请优先用 `safecode cred set`（钥匙串）。

## 目录结构

```text
src/safecode_harness/   # harness 内核、API、CLI
web/                    # 演示 WebUI
tests/                  # 单测 + 机制演示
examples/sandbox_repo/  # demo workspace
SPEC.md / PLAN.md       # 规约与实现计划
Dockerfile / .gitlab-ci.yml
```

## 安全边界说明

- API Key 存 OS 钥匙串（service=`safecode-harness`）；状态接口只返回 `configured: bool`。
- 禁止把 key 写入 Git、镜像层或日志。
- 工具调用前经 WorkspaceFence → Guardrail →（必要时）HITL；`deny` / 未批准绝不执行。
- 演示模式默认 MockLLM，沙箱仅限 `examples/sandbox_repo`。

## 已知限制

- 符号链接逃逸检测依赖平台能力；无法建链时相关用例 skip，解析失败 fail-closed。
- 真实 LLM 默认对接 `https://njusehub.info/v1`（OpenAI 兼容）；网关不可用不影响 Mock 单测。
- HITL 不做会话级「记住已批准」。
- 线上部署目标为 Render（见 SPEC）；需自行配置公网服务。

## CI

- Pipelines：https://git.nju.edu.cn/Liushiwen/ai4se/-/pipelines
- 课程要求：每次 push 自动运行 **`unit-test`**（`pytest -q`）
- `build-image` 为可选手动 job；学校 Runner 常无 Docker-in-Docker，本地可用 `docker build` 验证镜像
