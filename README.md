# SafeCode Harness

本地安全 Coding Agent Harness：自研主循环 + 工具调用 + 治理护栏，让人在指定 workspace 里敢把 coding agent「放开跑」。

## 简介

SafeCode 是一门 AI4SE 课程的 **A 类 Coding Agent Harness** 实现。核心不是再包一层业务应用，而是把「Agent = LLM + Harness」里的 harness 做扎实：

- **主循环**：规划 → 调工具 → 观察结果 → 继续，直到完成或被取消
- **治理**：WorkspaceFence（不出界）、Guardrail（规则拦截）、HITL（危险操作需人工批准）
- **反馈**：测试/工具结果回灌对话，支持追问与重新输出
- **持久化**：打开即可用（共享演示账号），任务轨迹落库；支持删除单条历史
- **双模式**：`local` 对本机仓库；`demo` 用沙箱 + MockLLM，方便演示与单测

机制均可在**移除真实 LLM** 的情况下用 MockLLM 做确定性测试。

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

# 浏览器打开 http://127.0.0.1:8000（无需登录）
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
- 云端 / Docker 无钥匙串时，可读环境变量 `SAFECODE_API_KEY`，或写入数据目录下的本地文件回退。
- 禁止把 key 写入 Git、镜像层或日志。
- 工具调用前经 WorkspaceFence → Guardrail →（必要时）HITL；`deny` / 未批准绝不执行。
- 演示模式默认 MockLLM，沙箱仅限 `examples/sandbox_repo`。
- 演示 WebUI 无登录门；API 无 token 时落在内置 `demo` 用户。完整轨迹持久化在本地 SQLite（默认 `~/.safecode/harness.db`，可用 `SAFECODE_DATA_DIR` 覆盖）。注册/登录 API 仍保留，便于本地多用户实验。

## 线上部署（公网 WebUI）

**在线演示：** [https://safecode-ggci.onrender.com/](https://safecode-ggci.onrender.com/)

源码镜像：[https://github.com/Foloris/safecode](https://github.com/Foloris/safecode)

打开即可用，无需登录。免费实例闲置会休眠，首次打开可能需等待约 1 分钟。

部署方式：GitHub + Render 云端 Docker 构建（`MODE=demo`，Port `8000`）。本机同步：

```bash
git remote add github https://github.com/Foloris/safecode.git   # 仅需一次
git push github main
```

推送 `main` 后 Render 会自动重新部署（或在控制台 Manual Deploy）。

## 已知限制

- 符号链接逃逸检测依赖平台能力；无法建链时相关用例 skip，解析失败 fail-closed。
- 真实 LLM 默认对接 `https://njusehub.info/v1`（OpenAI 兼容）；网关不可用不影响 Mock 单测。
- HITL 不做会话级「记住已批准」。
- 公网演示见上方 URL；闲置休眠属 Render Free 行为。

## CI

- Pipelines：[https://git.nju.edu.cn/Liushiwen/ai4se/-/pipelines](https://git.nju.edu.cn/Liushiwen/ai4se/-/pipelines)
- 课程要求：每次 push 自动运行 `**unit-test**`（`pytest -q`）
- `build-image` 为可选手动 job；学校 Runner 常无 Docker-in-Docker，本地可用 `docker build` 验证镜像

