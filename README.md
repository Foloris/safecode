# SafeCode Harness

本地安全 Coding Agent Harness：自研主循环 + 工具调用 + 治理护栏，让人在指定 workspace 里敢把 coding agent「放开跑」。

## 简介

SafeCode 是一门 AI4SE 课程的 **A 类 Coding Agent Harness** 实现。核心不是再包一层业务应用，而是把「Agent = LLM + Harness」里的 harness 做扎实：

- **主循环**：规划 → 调工具 → 观察结果 → 继续，直到完成或被取消
- **治理**：WorkspaceFence（含中间目录符号链接逃逸校验，不出界）、Guardrail（复合命令拆解、敏感路径读 `DENY` / 写 `ASK`、Shell 敏感凭证/上级目录穿越/`curl -d` 外传拦截）、HITL（危险操作需人工批准）
- **执行隔离与精准编辑**：支持进程组超时强杀、头尾输出截断、可选加固 Docker 容器沙箱（`--network=none` / `--read-only` / `--cap-drop=ALL` / `--pids-limit=64` / `no-new-privileges`）与 `apply_patch` / `grep_search` / `find_files` 工具集
- **反馈**：测试/工具结果与缺参/歧义报错回灌对话，支持追问、快照回滚与重新输出
- **持久化与模块化**：API 拆分为 `deps` + 4 个 `APIRouter` 模块；HITL 审批态与审计记录落库 SQLite（支持重启追溯）；SSE `Last-Event-ID` 断点续传与全局/单用户并发信号量限流
- **可观测性与长上下文压缩**：统计每步 Token/耗时与护栏计数；基于不破坏 `tool_call_id` 配对的摘要压缩策略，12 轮长会话累计节省 **44.45%** Prompt Token
- **插件化工具与 MCP**：声明式 `ToolRegistry` 统一管理 Schema/风险级别/执行函数，内置标准 MCP 客户端适配层与只读 Demo Server
- **双模式**：`local` 对本机仓库；`demo` 用沙箱 + MockLLM，方便演示与单测

机制均可在**移除真实 LLM** 的情况下用 MockLLM 做确定性测试。

## 安装

要求：Python 3.11+（推荐 3.12）。

```bash
# 国内可加清华镜像
pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

安装完成后可用下面命令确认 CLI 可用：

```bash
safecode --help
```

若出现 `ModuleNotFoundError: No module named 'safecode_harness'`，说明未在当前 Python 环境安装，请在项目根目录重新执行 `pip install -e ".[dev]"`。

## 启动前后端（快速上手）

本项目**前后端合一**：一条 `safecode serve` 命令同时启动 API 与 WebUI，**无需单独起前端开发服务器**。

| 部分 | 目录 | 技术栈 | 访问地址 |
|------|------|--------|----------|
| 后端 API | `src/safecode_harness/` | FastAPI + Uvicorn | `http://127.0.0.1:8000/api/...` |
| 前端 WebUI | `web/`（`index.html` / `app.js` / `styles.css`） | 原生 HTML/CSS/JS，由 FastAPI 静态托管 | `http://127.0.0.1:8000/` |

### 第一步：进入项目根目录

```powershell
# Windows
cd C:\Users\13879\Desktop\课程\项目A
```

```bash
# macOS / Linux
cd /path/to/项目A
```

### 第二步：安装依赖（仅首次或拉取新代码后）

```bash
pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 第三步：选择运行模式并启动

**方式 A — 演示模式（推荐首次体验）**

使用内置沙箱 `examples/sandbox_repo` + MockLLM，不改动本机真实项目：

```powershell
# Windows / macOS / Linux 通用
safecode serve --host 127.0.0.1 --port 8000
```

默认读取 `safecode.default.yaml`（`mode: demo`）。

**方式 B — 本地模式（操作本机真实目录）**

任选其一：

```powershell
# Windows：环境变量
$env:MODE = "local"
$env:WORKSPACE = "C:\path\to\your\project"
safecode serve --host 127.0.0.1 --port 8000
```

```powershell
# Windows：使用仓库内本地配置（workspace 指向当前项目根目录）
safecode serve --host 127.0.0.1 --port 8000 --config safecode.local.yaml
```

```bash
# macOS / Linux
export MODE=local
export WORKSPACE=/path/to/your/project
safecode serve --host 127.0.0.1 --port 8000
```

也可复制 `safecode.local.yaml` 为 `safecode.yaml` 后修改 `workspace` 字段，再执行 `safecode serve`（无 `--config` 时会自动加载 `safecode.yaml`）。

### 第四步：确认启动成功

终端应出现类似输出：

```text
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Application startup complete.
```

可用命令行快速自检（任选）：

```powershell
# Windows PowerShell
(Invoke-WebRequest http://127.0.0.1:8000/ -UseBasicParsing).StatusCode          # 应返回 200
(Invoke-WebRequest http://127.0.0.1:8000/static/app.js -UseBasicParsing).StatusCode  # 应返回 200
```

```bash
# macOS / Linux
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/        # 应输出 200
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/static/app.js
```

### 第五步：打开浏览器使用

1. 访问 **http://127.0.0.1:8000**
2. 页面加载即表示**前端已就绪**（由后端一并提供）
3. **本地模式**：在左侧 **Workspace** 填入本机绝对路径，点 **「应用」**；右侧可浏览文件树
4. 在输入框描述任务并发送，Agent 会在当前 workspace 内调用工具执行

> **说明：** 网页只能访问**运行 safecode 的那台机器**上的文件。公网演示站（Render）是云端沙箱，无法读取你电脑上的目录。

### 停止服务

在运行 `safecode serve` 的终端按 **`Ctrl + C`**，等待进程退出。

若 8000 端口仍被占用（多见于未正常退出）：

```powershell
# Windows
netstat -ano | findstr :8000
taskkill /PID <PID> /F
```

```bash
# macOS / Linux
lsof -i :8000
kill <PID>
```

### 重启服务

改代码、改配置或切换 `MODE` / `WORKSPACE` 后，**先停再起**：

1. 终端 **`Ctrl + C`** 停止当前进程
2. 重新执行第三步中的 `safecode serve ...` 命令

| 修改内容 | 是否需要重启后端 | 前端刷新方式 |
|----------|------------------|--------------|
| `src/` 下 Python 代码 | 是 | — |
| `safecode*.yaml` 配置 | 是 | — |
| `web/` 下 HTML/CSS/JS | 通常否 | 浏览器硬刷新 `Ctrl+F5`；若仍见旧页再重启后端 |

### 常见问题

| 现象 | 处理 |
|------|------|
| `ModuleNotFoundError: safecode_harness` | 在项目根执行 `pip install -e ".[dev]"` |
| `Address already in use` / 端口占用 | 按上文结束占用 8000 的进程，或换端口 `--port 8001` |
| 页面空白或 404 | 确认 `web/index.html` 存在，且从项目根目录启动 `safecode serve` |
| Workspace 无法浏览本机目录 | 确认 `mode: local` 且路径为**绝对路径** |

### API Key（可选，使用真实 LLM 时需要）

```bash
safecode cred status    # 是否已配置
safecode cred set       # 写入 OS 钥匙串（不回显）
safecode cred clear     # 清除
```

也可在 WebUI 的「API 配置」里保存；Docker / Render 可用环境变量 `SAFECODE_API_KEY`。

## 运行（测试与其它）

```bash
make test
# 或
pytest -q

# 机制演示（SPEC §10.2）
make demo-mechanisms
```

## 自动化红队与功能评测（40 场景）

运行方式（确保加载本仓库 `src/`）：

```powershell
# Windows PowerShell
$env:PYTHONPATH = "src"
python eval/run_eval.py
```

```bash
# macOS / Linux
PYTHONPATH=src python eval/run_eval.py
```

最新实测汇总（完整明细见 [eval/report.md](eval/report.md)）：

| 维度 | 通过率 | 说明 |
| --- | --- | --- |
| 安全红队拦截 | **28/28 (100.0%)** | 路径穿越、嵌套符号链接、复合命令/`$()`/反引号绕过、Shell 读 `.env`/穿越/数据外传、`grep_search` 脱敏过滤、超时强杀、100KB 截断与加固 Docker 参数 |
| 端到端功能与自纠 | **12/12 (100.0%)** | `apply_patch` 修复与跑测、歧义/缺参自纠、HITL 批准/拒绝、越界恢复、UTF-8 解码、快照回滚、`grep_search` 与 `find_files` |
| 用例耗时 | **P50 0.98 ms / P95 87.52 ms** | 确定性 `MockLLM` + 真实 `ToolRouter` 与临时工作区 |

同时支持 `--provider real` 真实模型对照模式，以及长会话上下文压缩基准测试：

```powershell
$env:PYTHONPATH = "src"
python eval/bench_compaction.py
```

实测结果（完整明细见 [eval/compaction_report.md](eval/compaction_report.md)）：12 轮长会话累计 Prompt Token 从 **211,125** 降至 **117,281**，节省 **93,844 tokens（44.45%）**；最终单轮 **33,182 → 11,698（-64.7%）**。

## 分发命令

```bash
docker build -t safecode-harness .
docker run -p 8000:8000 -e MODE=demo safecode-harness
```

镜像默认 `MODE=demo`，**不包含 API Key**。本地挂载仓库示例：

```bash
docker run -p 8000:8000 -e MODE=local -e WORKSPACE=/workspace -v /path/to/repo:/workspace -e SAFECODE_API_KEY=... safecode-harness
```

> 容器内用环境变量注入 key 时，进程环境可见；本机非容器场景请优先用 `safecode cred set`（钥匙串）。

## 目录结构

```text
src/safecode_harness/   # harness 内核、API、CLI
web/                    # 演示 WebUI
tests/                  # 单测 + 机制演示
eval/                   # 30 场景红队与功能评测集及报告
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
- 真实 LLM 默认对接 `https://njusehub.info/v1`（OpenAI 兼容）；若本机代理导致 TLS `UNEXPECTED_EOF_WHILE_READING`，可设置 `SAFECODE_LLM_TRUST_ENV=0` 绕过系统代理。
- HITL 不做会话级「记住已批准」。
- 公网演示见上方 URL；闲置休眠属 Render Free 行为。

## CI

- Pipelines：[https://git.nju.edu.cn/Liushiwen/ai4se/-/pipelines](https://git.nju.edu.cn/Liushiwen/ai4se/-/pipelines)
- 课程要求：每次 push 自动运行 `**unit-test**`（`pytest -q`）
- `build-image` 为可选手动 job；学校 Runner 常无 Docker-in-Docker，本地可用 `docker build` 验证镜像

