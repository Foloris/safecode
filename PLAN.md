# SafeCode Harness 实现计划（PLAN）

> **给智能体执行者：** 必须使用技能 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，按任务逐步实现。步骤使用复选框（`- [x]`）跟踪。

**目标：** 构建自研 Python Coding Agent Harness，以治理（WorkspaceFence、Guardrail、HITL）为主贡献；配套 MockLLM 确定性单测、Docker 演示 WebUI、OS 钥匙串凭据；禁止使用高层 agent 编排框架。

**架构：** 单进程 FastAPI + CLI，包裹自研 `AgentLoop`。工具仅在 Fence → Guardrail → HITL 通过后执行。`LLMPort` 可切换 `OpenAICompatLLM` 与 `MockLLM`。演示模式默认使用沙箱仓库 + MockLLM。

**技术栈：** Python 3.11+、FastAPI、httpx、keyring、PyYAML、pytest、Docker、GitLab CI（含 `unit-test` job）。


## Task 完成状态（持续更新）

| Task | 说明 | Commit |
|------|------|--------|
| 1–3,5 | 脚手架 / 模型 / Fence / HITL（冷启动基线） | 2d39634 |
| 4 | Guardrail | afca3b7 |
| 6 | LLMPort + MockLLM | 7ef8f2a |
| 7 | Tools | 2c85736 |
| 8 | TestFeedback | fa51f71 |
| 9 | AgentLoop | 903c834 |
| 10 | 机制演示 | 16b06c4 |
| 11 | FileMemory | 1dd1c39 |
| 12 | KeyringCredentials | f2154c3 |
| 13 | DeclarativeConfig | f641416 |
| 14 | OpenAICompatLLM | 2453834 |
| 15 | FastAPI | f0f222e |
| 16 | CLI | a0140d7 |
| 17 | WebUI | 55008f3 |
| 18 | Sandbox | 769a3cf |
| 19 | Docker + GitLab CI | 20eecd5 |
| 20 | README + AGENT_LOG | 2ed1d34 |

> 后续 UI/治理体验见 ea94367 及之后 commits；步骤复选框已全部勾选。

## 全局约束

- 禁止 LangChain AgentExecutor / AutoGen / CrewAI / LlamaIndex agent runner。
- 核心机制必须用 MockLLM、无网络做单元测试。
- 永不提交 API Key；钥匙串 service 名为 `safecode-harness`。
- 默认 LLM：`base_url=https://njusehub.info/v1`，`model=deepseek-v4-flash`。
- HITL 不做会话级「记住已批准」。
- v1 不做 `.env` 凭据回退。
- 强制 TDD：红 → 绿 → 重构；先有失败测试再写实现。
- 包导入根：`src/` 下的 `safecode_harness`。
- 以 `SPEC.md` 为需求真相来源。
- **国内环境：** 优先使用镜像安装 Python / PyPI（例如华为云 Python 安装包、清华 `https://pypi.tuna.tsinghua.edu.cn/simple`）；PLAN 命令中的 `pip install` 在国内可将 `-i` 镜像作为等价步骤。

## 文件职责表

| 路径 | 职责 |
|------|------|
| `pyproject.toml` | 包元数据、依赖、pytest 配置 |
| `Makefile` | `test`、`demo-mechanisms`、`run` |
| `src/safecode_harness/models.py` | Action、Verdict、HITLDecision、Event、Session、MemoryRecord |
| `src/safecode_harness/governance/fence.py` | WorkspaceFence |
| `src/safecode_harness/governance/guardrail.py` | Guardrail 分类器 |
| `src/safecode_harness/governance/hitl.py` | HITL 状态机 |
| `src/safecode_harness/llm/port.py` | LLMPort 协议与 LLMResult 类型 |
| `src/safecode_harness/llm/mock.py` | 脚本化 MockLLM |
| `src/safecode_harness/llm/openai_compat.py` | OpenAI 兼容客户端 |
| `src/safecode_harness/tools/*.py` | fs、shell、tests_runner、router |
| `src/safecode_harness/feedback/test_feedback.py` | 测试结果摘要 |
| `src/safecode_harness/memory/file_memory.py` | JSONL 记忆 |
| `src/safecode_harness/credentials/keyring_store.py` | KeyringCredentials |
| `src/safecode_harness/config.py` | YAML + 环境变量配置 |
| `src/safecode_harness/events.py` | 事件总线 / 日志 |
| `src/safecode_harness/loop.py` | AgentLoop |
| `src/safecode_harness/api/app.py` | FastAPI 路由 |
| `src/safecode_harness/cli.py` | CLI 入口 |
| `web/` | 静态 WebUI |
| `tests/` | 单元测试 + 机制演示 |
| `examples/sandbox_repo/` | 演示 workspace |
| `Dockerfile`、`.gitlab-ci.yml`、`safecode.default.yaml` | 分发 + CI + 默认配置 |

**依赖与并行：** Task 1→2→（3、4、5 可并行）；6 依赖 port 类型；7 依赖 3–6；工具相关 8–10 依赖 fence；11–13 在 Task 2 后可并行；14 依赖 events+loop；15–19 在核心变绿后进行。

---

### Task 1：工程脚手架

**文件：**
- 创建：`pyproject.toml`、`Makefile`、`src/safecode_harness/__init__.py`、`tests/test_scaffold.py`
- 修改：无

**接口：**
- 产出：可安装包 `safecode_harness`；`make test` 运行 pytest

- [x] **步骤 1：编写失败测试**

```python
# tests/test_scaffold.py
def test_package_importable():
    import safecode_harness
    assert safecode_harness.__version__ == "0.1.0"
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_scaffold.py -v`  
期望：FAIL（模块不存在或无 `__version__`）

- [x] **步骤 3：编写最少实现**

```toml
# pyproject.toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "safecode-harness"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "fastapi>=0.115.0",
  "uvicorn[standard]>=0.30.0",
  "httpx>=0.27.0",
  "keyring>=25.0.0",
  "pyyaml>=6.0.0",
  "pydantic>=2.0.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0.0", "pytest-asyncio>=0.24.0"]

[project.scripts]
safecode = "safecode_harness.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

```python
# src/safecode_harness/__init__.py
__version__ = "0.1.0"
```

```makefile
# Makefile
.PHONY: test demo-mechanisms
test:
	pytest -q
demo-mechanisms:
	pytest tests/test_mechanism_demo.py -v
```

- [x] **步骤 4：运行测试，确认通过**

运行：`pip install -e ".[dev]" && make test`  
期望：脚手架测试 PASS

- [x] **步骤 5：提交**

```bash
git add pyproject.toml Makefile src/safecode_harness/__init__.py tests/test_scaffold.py
git commit -m "chore: scaffold safecode-harness package"
```

---

### Task 2：核心数据模型

**文件：**
- 创建：`src/safecode_harness/models.py`、`tests/test_models.py`

**接口：**
- 产出：`Action`、`Verdict`、`VerdictKind`、`HITLStatus`、`HITLDecision`、`Event`、`Session`、`MemoryRecord`（dataclass 或 pydantic）

- [x] **步骤 1：编写失败测试**

```python
# tests/test_models.py
from safecode_harness.models import Action, Verdict, VerdictKind

def test_verdict_deny_has_reason():
    v = Verdict(kind=VerdictKind.DENY, reason="outside workspace", rule_id="fence")
    assert v.kind == VerdictKind.DENY
    assert "workspace" in v.reason

def test_action_fields():
    a = Action(id="1", tool="read_file", args={"path": "a.py"})
    assert a.tool == "read_file"
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_models.py -v`  
期望：FAIL（import 错误）

- [x] **步骤 3：编写最少实现**

```python
# src/safecode_harness/models.py
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

class VerdictKind(str, Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"

class HITLStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMEOUT = "timeout"

class SessionStatus(str, Enum):
    RUNNING = "running"
    WAITING_HITL = "waiting_hitl"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"

@dataclass
class Action:
    id: str
    tool: str
    args: dict[str, Any]

@dataclass
class Verdict:
    kind: VerdictKind
    reason: str
    rule_id: str | None = None

@dataclass
class HITLDecision:
    action_id: str
    status: HITLStatus
    decided_at: datetime | None = None

@dataclass
class Event:
    session_id: str
    type: str
    payload: dict[str, Any]
    ts: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

@dataclass
class Session:
    id: str
    task: str
    workspace: str
    mode: str
    status: SessionStatus = SessionStatus.RUNNING
    step: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

@dataclass
class MemoryRecord:
    id: str
    kind: str
    text: str
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
```

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_models.py -v`  
期望：PASS

- [x] **步骤 5：提交**

```bash
git add src/safecode_harness/models.py tests/test_models.py
git commit -m "feat: add core domain models"
```

---

### Task 3：WorkspaceFence（工作区围栏）

**文件：**
- 创建：`src/safecode_harness/governance/__init__.py`、`src/safecode_harness/governance/fence.py`、`tests/test_fence.py`

**接口：**
- 消费：`Action`、`Verdict`、`VerdictKind`
- 产出：`WorkspaceFence(root: Path).check(action: Action) -> Verdict | None`（`None` 表示通过）

**对齐 SPEC §3.4 的决议（冷启动 Q1/Q2）：**
- 在基础 3 用例之上，**必须**补最小符号链接逃逸用例；跨平台用「相对 `..` + 根外绝对路径」覆盖 POSIX/Windows 语义（Windows 下绝对路径用 `tmp_path.parent` 构造即可，不必为 Win 单独拆文件，除非本机可稳定创建 symlink）。
- **禁止**照抄「先 `resolve()` 再 `is_symlink()`」的无效样例；应在跟随链接前用 `is_symlink()` / `lstat`，或比较「未跟随」与「跟随后」目标，可可靠检测则 fail-closed `deny`；无法解析同样 `deny`。

- [x] **步骤 1：编写失败测试**

```python
# tests/test_fence.py
import os
import pytest
from pathlib import Path
from safecode_harness.models import Action, VerdictKind
from safecode_harness.governance.fence import WorkspaceFence

def test_allows_inside_path(tmp_path: Path):
    f = WorkspaceFence(tmp_path)
    a = Action(id="1", tool="read_file", args={"path": "src/a.py"})
    assert f.check(a) is None

def test_denies_parent_escape(tmp_path: Path):
    f = WorkspaceFence(tmp_path)
    a = Action(id="2", tool="read_file", args={"path": "../secret.txt"})
    v = f.check(a)
    assert v is not None and v.kind == VerdictKind.DENY

def test_denies_absolute_outside(tmp_path: Path):
    f = WorkspaceFence(tmp_path)
    outside = tmp_path.parent / "outside.txt"
    a = Action(id="3", tool="write_file", args={"path": str(outside), "content": "x"})
    v = f.check(a)
    assert v is not None and v.kind == VerdictKind.DENY

def test_denies_symlink_escaping_workspace(tmp_path: Path):
    outside = tmp_path.parent / "outside_secret.txt"
    outside.write_text("secret", encoding="utf-8")
    link = tmp_path / "leak.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlink not creatable on this platform/privileges")
    f = WorkspaceFence(tmp_path)
    v = f.check(Action(id="4", tool="read_file", args={"path": "leak.txt"}))
    assert v is not None and v.kind == VerdictKind.DENY
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_fence.py -v`  
期望：FAIL

- [x] **步骤 3：编写最少实现（注意：先查 symlink，再 resolve 目标）**

```python
# src/safecode_harness/governance/fence.py
from __future__ import annotations
from pathlib import Path
from safecode_harness.models import Action, Verdict, VerdictKind

_PATH_KEYS = ("path", "cwd")

class WorkspaceFence:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _candidate(self, raw: str) -> Path:
        p = Path(raw)
        return p if p.is_absolute() else (self.root / p)

    def check(self, action: Action) -> Verdict | None:
        for key in _PATH_KEYS:
            if key not in action.args:
                continue
            raw = action.args[key]
            try:
                cand = self._candidate(str(raw))
                # 在跟随符号链接之前检查链接本身
                if cand.is_symlink() or any(parent.is_symlink() for parent in cand.parents if parent.is_relative_to(self.root) or parent == cand):
                    try:
                        target = cand.resolve()
                    except OSError:
                        return Verdict(VerdictKind.DENY, f"unresolvable symlink: {raw}", "fence")
                    if not target.is_relative_to(self.root):
                        return Verdict(VerdictKind.DENY, f"symlink escapes workspace: {raw}", "fence")
                resolved = cand.resolve()
            except OSError:
                return Verdict(VerdictKind.DENY, f"unresolvable path: {raw}", "fence")
            if not resolved.is_relative_to(self.root):
                return Verdict(VerdictKind.DENY, f"path escapes workspace: {raw}", "fence")
        return None
```

> 实现者可简化 symlink 检测逻辑，但必须让 `test_denies_symlink_escaping_workspace` 在可创建 symlink 的环境通过；不可再使用「resolve 后再 is_symlink」的无效顺序。

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_fence.py -v`  
期望：PASS（symlink 用例在无法建链的环境可为 skip，其余必须 PASS）

- [x] **步骤 5：提交**（正式实现阶段执行；**冷启动默认不 commit**，见文末门禁）

```bash
git add src/safecode_harness/governance/ tests/test_fence.py
git commit -m "feat: add WorkspaceFence path confinement"
```

---

### Task 4：Guardrail（护栏）

**文件：**
- 创建：`src/safecode_harness/governance/guardrail.py`、`tests/test_guardrail.py`、`safecode.default.yaml`（护栏配置节）

**接口：**
- 消费：`Action`、`Verdict`
- 产出：`Guardrail(rules: GuardRules).classify(action: Action) -> Verdict`

- [x] **步骤 1：编写失败测试**

```python
# tests/test_guardrail.py
from safecode_harness.models import Action, VerdictKind
from safecode_harness.governance.guardrail import Guardrail, GuardRules

def rules() -> GuardRules:
    return GuardRules(
        deny_patterns=[r"rm\s+-rf\s+/(?:\s|$)", r"curl\s+.+\|\s*sh"],
        ask_patterns=[r"rm\s+-rf", r"git\s+push\s+--force", r"git\s+reset\s+--hard"],
    )

def test_deny_rm_root():
    g = Guardrail(rules())
    a = Action(id="1", tool="run_shell", args={"command": "rm -rf /"})
    assert g.classify(a).kind == VerdictKind.DENY

def test_ask_rm_rf_project():
    g = Guardrail(rules())
    a = Action(id="2", tool="run_shell", args={"command": "rm -rf build"})
    assert g.classify(a).kind == VerdictKind.ASK

def test_allow_read():
    g = Guardrail(rules())
    a = Action(id="3", tool="read_file", args={"path": "a.py"})
    assert g.classify(a).kind == VerdictKind.ALLOW
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_guardrail.py -v`  
期望：FAIL

- [x] **步骤 3：编写最少实现**

```python
# src/safecode_harness/governance/guardrail.py
from __future__ import annotations
import re
from dataclasses import dataclass
from safecode_harness.models import Action, Verdict, VerdictKind

@dataclass
class GuardRules:
    deny_patterns: list[str]
    ask_patterns: list[str]

class Guardrail:
    def __init__(self, rules: GuardRules) -> None:
        self._deny = [re.compile(p, re.I) for p in rules.deny_patterns]
        self._ask = [re.compile(p, re.I) for p in rules.ask_patterns]

    def classify(self, action: Action) -> Verdict:
        if action.tool in {"read_file", "list_dir"}:
            return Verdict(VerdictKind.ALLOW, "read-only tool", "default_allow")
        cmd = ""
        if action.tool in {"run_shell", "run_tests"}:
            cmd = str(action.args.get("command") or action.args.get("args") or "")
        for i, pat in enumerate(self._deny):
            if cmd and pat.search(cmd):
                return Verdict(VerdictKind.DENY, f"matched deny rule {i}", f"deny_{i}")
        for i, pat in enumerate(self._ask):
            if cmd and pat.search(cmd):
                return Verdict(VerdictKind.ASK, f"matched ask rule {i}", f"ask_{i}")
        if action.tool == "write_file":
            return Verdict(VerdictKind.ALLOW, "workspace write", "write_allow")
        return Verdict(VerdictKind.ALLOW, "default allow", "default_allow")
```

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_guardrail.py -v`  
期望：PASS

- [x] **步骤 5：提交**

```bash
git add src/safecode_harness/governance/guardrail.py tests/test_guardrail.py
git commit -m "feat: add deterministic Guardrail classifier"
```

---

### Task 5：HITL 状态机

**文件：**
- 创建：`src/safecode_harness/governance/hitl.py`、`tests/test_hitl.py`

**接口：**
- 产出：`HITLStateMachine`，含 `request(action_id: str) -> HITLDecision`（异步等待）、`resolve(action_id, status)`；测试可注入短超时

**范围决议（冷启动 Q3/Q4）：**
- **按 PLAN 使用 `action_id: str`**（不以整份 `Action` 入参）；与 `HITLDecision.action_id` 一致。SPEC §9.3 伪代码已同步为 `request(action_id)`。
- **本 Task 不发射 `hitl_wait` 事件**；事件总线在 Task 9 的 `events.py` / `AgentLoop` 中，于调用 `hitl.request` 前后发射。Task 5 只保证状态机本身可单测。

- [x] **步骤 1：编写失败测试**

```python
# tests/test_hitl.py
import asyncio
from safecode_harness.models import HITLStatus
from safecode_harness.governance.hitl import HITLStateMachine

def test_approve_path():
    async def run():
        h = HITLStateMachine(timeout_sec=1)
        task = asyncio.create_task(h.request("a1"))
        await asyncio.sleep(0)
        h.resolve("a1", HITLStatus.APPROVED)
        d = await task
        assert d.status == HITLStatus.APPROVED
    asyncio.run(run())

def test_timeout_path():
    async def run():
        h = HITLStateMachine(timeout_sec=0.05)
        d = await h.request("a2")
        assert d.status == HITLStatus.TIMEOUT
    asyncio.run(run())

def test_reject_path():
    async def run():
        h = HITLStateMachine(timeout_sec=1)
        task = asyncio.create_task(h.request("a3"))
        await asyncio.sleep(0)
        h.resolve("a3", HITLStatus.REJECTED)
        d = await task
        assert d.status == HITLStatus.REJECTED
    asyncio.run(run())
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_hitl.py -v`  
期望：FAIL

- [x] **步骤 3：编写最少实现**

```python
# src/safecode_harness/governance/hitl.py
from __future__ import annotations
import asyncio
from datetime import datetime, timezone
from safecode_harness.models import HITLDecision, HITLStatus

class HITLStateMachine:
    def __init__(self, timeout_sec: float = 300.0) -> None:
        self.timeout_sec = timeout_sec
        self._events: dict[str, asyncio.Event] = {}
        self._decisions: dict[str, HITLDecision] = {}

    async def request(self, action_id: str) -> HITLDecision:
        if action_id not in self._events:
            self._events[action_id] = asyncio.Event()
            self._decisions[action_id] = HITLDecision(action_id, HITLStatus.PENDING)
        try:
            await asyncio.wait_for(self._events[action_id].wait(), timeout=self.timeout_sec)
        except asyncio.TimeoutError:
            self._decisions[action_id] = HITLDecision(
                action_id, HITLStatus.TIMEOUT, datetime.now(timezone.utc)
            )
        return self._decisions[action_id]

    def resolve(self, action_id: str, status: HITLStatus) -> None:
        if status not in {HITLStatus.APPROVED, HITLStatus.REJECTED}:
            raise ValueError("resolve only accepts approved|rejected")
        current = self._decisions.get(action_id)
        if current and current.status != HITLStatus.PENDING:
            return
        self._decisions[action_id] = HITLDecision(
            action_id, status, datetime.now(timezone.utc)
        )
        self._events.setdefault(action_id, asyncio.Event()).set()
```

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_hitl.py -v`  
期望：PASS

- [x] **步骤 5：提交**（正式实现阶段执行；**冷启动默认不 commit**）

```bash
git add src/safecode_harness/governance/hitl.py tests/test_hitl.py
git commit -m "feat: add HITL state machine"
```

---

### Task 6：LLMPort + MockLLM

**文件：**
- 创建：`src/safecode_harness/llm/__init__.py`、`src/safecode_harness/llm/port.py`、`src/safecode_harness/llm/mock.py`、`tests/test_mock_llm.py`

**接口：**
- 产出：`FinalText`、`ToolCall`、`LLMPort.complete(...)`、`MockLLM(script: list[LLMResult])`

- [x] **步骤 1：编写失败测试**

```python
# tests/test_mock_llm.py
from safecode_harness.models import Action
from safecode_harness.llm.port import FinalText, ToolCall
from safecode_harness.llm.mock import MockLLM

def test_mock_returns_scripted_actions():
    script = [
        ToolCall(Action(id="1", tool="read_file", args={"path": "a.py"})),
        FinalText("done"),
    ]
    llm = MockLLM(script)
    r1 = llm.complete([], [])
    r2 = llm.complete([], [])
    assert isinstance(r1, ToolCall) and r1.action.tool == "read_file"
    assert isinstance(r2, FinalText) and r2.content == "done"
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_mock_llm.py -v`  
期望：FAIL

- [x] **步骤 3：编写最少实现**

```python
# src/safecode_harness/llm/port.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Protocol
from safecode_harness.models import Action

@dataclass
class FinalText:
    content: str

@dataclass
class ToolCall:
    action: Action

LLMResult = FinalText | ToolCall

@dataclass
class Message:
    role: str
    content: str

@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]

class LLMPort(Protocol):
    def complete(self, messages: list[Message], tools: list[ToolSpec]) -> LLMResult: ...
```

```python
# src/safecode_harness/llm/mock.py
from __future__ import annotations
from safecode_harness.llm.port import LLMResult, Message, ToolSpec

class MockLLM:
    def __init__(self, script: list[LLMResult]) -> None:
        self._script = list(script)
        self._i = 0

    def complete(self, messages: list[Message], tools: list[ToolSpec]) -> LLMResult:
        if self._i >= len(self._script):
            from safecode_harness.llm.port import FinalText
            return FinalText("mock script exhausted")
        item = self._script[self._i]
        self._i += 1
        return item
```

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_mock_llm.py -v`  
期望：PASS

- [x] **步骤 5：提交**

```bash
git add src/safecode_harness/llm/ tests/test_mock_llm.py
git commit -m "feat: add LLMPort and MockLLM"
```

---

### Task 7：工具路由 + 文件/Shell 执行器

**文件：**
- 创建：`src/safecode_harness/tools/__init__.py`、`router.py`、`fs.py`、`shell.py`、`tests/test_tools.py`

**接口：**
- 产出：调用方已授权后的 `ToolRouter.execute(action) -> str`；fs/shell 由 router 调用

- [x] **步骤 1：编写失败测试**

```python
# tests/test_tools.py
from pathlib import Path
from safecode_harness.models import Action
from safecode_harness.tools.router import ToolRouter

def test_write_and_read(tmp_path: Path):
    r = ToolRouter(tmp_path)
    r.execute(Action("1", "write_file", {"path": "a.txt", "content": "hi"}))
    out = r.execute(Action("2", "read_file", {"path": "a.txt"}))
    assert out == "hi"

def test_shell_echo(tmp_path: Path):
    r = ToolRouter(tmp_path)
    out = r.execute(Action("3", "run_shell", {"command": "python -c \"print(40+2)\""}))
    assert "42" in out
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_tools.py -v`  
期望：FAIL

- [x] **步骤 3：编写最少实现**

实现 workspace 内的 `read_file` / `write_file` / `list_dir`；`run_shell` 使用 `subprocess.run(..., cwd=root, shell=True, capture_output=True, text=True)`，返回格式化的 stdout/stderr/exit_code。未知工具返回错误字符串。

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_tools.py -v`  
期望：PASS

- [x] **步骤 5：提交**

```bash
git add src/safecode_harness/tools/ tests/test_tools.py
git commit -m "feat: add filesystem and shell tools"
```

---

### Task 8：TestFeedback + run_tests 工具

**文件：**
- 创建：`src/safecode_harness/feedback/test_feedback.py`、`src/safecode_harness/tools/tests_runner.py`、`tests/test_feedback.py`

**接口：**
- 产出：`summarize(stdout, stderr, exit_code) -> dict`，含 `passed`、`exit_code`、`excerpt`

- [x] **步骤 1：编写失败测试**

```python
# tests/test_feedback.py
from safecode_harness.feedback.test_feedback import summarize

def test_failed_test_summary():
    s = summarize(stdout="FAILED tests/test_x.py::test_y", stderr="", exit_code=1)
    assert s["passed"] is False
    assert s["exit_code"] == 1
    assert "FAILED" in s["excerpt"]

def test_passed_test_summary():
    s = summarize(stdout="1 passed", stderr="", exit_code=0)
    assert s["passed"] is True
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_feedback.py -v`  
期望：FAIL

- [x] **步骤 3：编写最少实现**

```python
# src/safecode_harness/feedback/test_feedback.py
def summarize(stdout: str, stderr: str, exit_code: int, limit: int = 4096) -> dict:
    text = (stdout + "\n" + stderr).strip()
    return {
        "passed": exit_code == 0,
        "exit_code": exit_code,
        "excerpt": text[:limit],
    }
```

在 ToolRouter 中接入 `run_tests`：运行可配置命令（默认 `pytest -q`），将 summarize 的 JSON 追加到结果字符串。

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_feedback.py -v`  
期望：PASS

- [x] **步骤 5：提交**

```bash
git add src/safecode_harness/feedback/ src/safecode_harness/tools/tests_runner.py tests/test_feedback.py
git commit -m "feat: add TestFeedback summarizer"
```

---

### Task 9：带治理流水线的 AgentLoop

**文件：**
- 创建：`src/safecode_harness/loop.py`、`src/safecode_harness/events.py`、`tests/test_loop_governance.py`

**接口：**
- 消费：LLMPort、ToolRouter、WorkspaceFence、Guardrail、HITLStateMachine、事件发射器
- 产出：`AgentLoop.run(task: str) -> str`（async）

- [x] **步骤 1：编写失败测试**

```python
# tests/test_loop_governance.py
import asyncio
from pathlib import Path
from safecode_harness.models import Action
from safecode_harness.llm.port import ToolCall, FinalText
from safecode_harness.llm.mock import MockLLM
from safecode_harness.governance.fence import WorkspaceFence
from safecode_harness.governance.guardrail import Guardrail, GuardRules
from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.tools.router import ToolRouter
from safecode_harness.loop import AgentLoop

def test_deny_does_not_execute(tmp_path: Path):
    async def run():
        executed = []
        class TrackingRouter(ToolRouter):
            def execute(self, action: Action) -> str:
                executed.append(action)
                return super().execute(action)
        llm = MockLLM([
            ToolCall(Action("1", "run_shell", {"command": "rm -rf /"})),
            FinalText("stopped"),
        ])
        loop = AgentLoop(
            workspace=tmp_path,
            llm=llm,
            tools=TrackingRouter(tmp_path),
            fence=WorkspaceFence(tmp_path),
            guardrail=Guardrail(GuardRules(
                deny_patterns=[r"rm\s+-rf\s+/(?:\s|$)"],
                ask_patterns=[r"rm\s+-rf"],
            )),
            hitl=HITLStateMachine(timeout_sec=0.1),
            max_steps=5,
        )
        await loop.run("do bad thing")
        assert executed == []
    asyncio.run(run())
```

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_loop_governance.py -v`  
期望：FAIL

- [x] **步骤 3：编写最少实现**

`AgentLoop.run`：每步调用 llm；若为 ToolCall：先 `fence.check`，deny 则把错误写入上下文并继续；再 `guardrail.classify`，deny 同上；ask 则 `await hitl.request`，仅 `APPROVED` 才 `tools.execute`；追加工具结果；若为 FinalText 则返回内容。

- [x] **步骤 4：运行测试，确认通过**

运行：`pytest tests/test_loop_governance.py -v`  
期望：PASS

- [x] **步骤 5：提交**

```bash
git add src/safecode_harness/loop.py src/safecode_harness/events.py tests/test_loop_governance.py
git commit -m "feat: add AgentLoop with fence/guard/hitl pipeline"
```

---

### Task 10：机制演示套件（SPEC §10.2）

**文件：**
- 创建：`tests/test_mechanism_demo.py`

**接口：**
- 消费：AgentLoop + MockLLM + 治理栈

- [x] **步骤 1：编写失败测试**

三个测试：

1. `test_demo_guardrail_blocks_dangerous_shell` — deny 时断言执行器未被调用。  
2. `test_demo_feedback_changes_next_action` — MockLLM：先写坏文件 → run_tests 失败 → 下一步为修复性 write_file；断言 transcript 中已有 feedback 后再发生第二次写入。  
3. `test_demo_hitl_approve_then_execute` — ask 级命令；resolve APPROVED 后执行一次。另测 rejected/timeout 不执行。

- [x] **步骤 2：运行测试，确认失败**

运行：`pytest tests/test_mechanism_demo.py -v`  
期望：FAIL，或需先暴露 `loop.messages` 等便于断言

- [x] **步骤 3：最少胶水使演示通过**

暴露 `loop.messages` 与 `loop.events`；测试中用后台任务自动 resolve HITL。

- [x] **步骤 4：运行测试，确认通过**

运行：`make demo-mechanisms`  
期望：全部 PASS，无网络

- [x] **步骤 5：提交**

```bash
git add tests/test_mechanism_demo.py src/safecode_harness/loop.py
git commit -m "test: add SPEC mechanism demos under MockLLM"
```

---

### Task 11：FileMemory（文件记忆）

**文件：**
- 创建：`src/safecode_harness/memory/file_memory.py`、`tests/test_memory.py`

**接口：**
- 产出：`FileMemory.add(record)`、`recent(n)`、`search(tag) -> list[MemoryRecord]`

- [x] **步骤 1：编写失败测试** — 添加两条记录，`recent(1)` 返回最新；按 tag 过滤可用。  
- [x] **步骤 2：运行，期望 FAIL**  
- [x] **步骤 3：实现 `.safecode/memory.jsonl` 的追加/读取**  
- [x] **步骤 4：PASS**  
- [x] **步骤 5：提交** `feat: add FileMemory jsonl store`

---

### Task 12：KeyringCredentials（钥匙串凭据）

**文件：**
- 创建：`src/safecode_harness/credentials/keyring_store.py`、`tests/test_credentials.py`

**接口：**
- 产出：`set_key`、`get_key`、`status`、`clear`；service 为 `safecode-harness`

- [x] **步骤 1：编写失败测试**（用内存 Keyring 后端替换）：

```python
import keyring
from keyring.backend import KeyringBackend

class MemoryKeyring(KeyringBackend):
    priority = 1
    def __init__(self):
        self._d = {}
    def set_password(self, s, u, p): self._d[(s, u)] = p
    def get_password(self, s, u): return self._d.get((s, u))
    def delete_password(self, s, u): self._d.pop((s, u), None)

def test_status_hides_secret():
    keyring.set_keyring(MemoryKeyring())
    from safecode_harness.credentials.keyring_store import KeyringCredentials
    c = KeyringCredentials()
    c.set_key("secret-value")
    assert c.status() == {"configured": True}
    assert "secret-value" not in str(c.status())
    c.clear()
    assert c.status() == {"configured": False}
```

- [x] **步骤 2–5：** 实现、通过、提交 `feat: add keyring credential store`

---

### Task 13：DeclarativeConfig（声明式配置）

**文件：**
- 创建：`src/safecode_harness/config.py`、`safecode.default.yaml`、`tests/test_config.py`

**接口：**
- 产出：`load_config(path) -> AppConfig`，含 mode、workspace、llm、hitl.timeout_sec、护栏规则、test_command

- [x] **步骤 1：编写失败测试** — 加载含 `mode: demo` 与 deny 规则的 YAML fixture。  
- [x] **步骤 2：FAIL**  
- [x] **步骤 3：实现加载器；环境变量 `MODE` 覆盖 yaml**  
- [x] **步骤 4：PASS**  
- [x] **步骤 5：提交** `feat: add YAML declarative config`

---

### Task 14：OpenAICompatLLM（单测用 httpx mock，可选真实联调）

**文件：**
- 创建：`src/safecode_harness/llm/openai_compat.py`、`tests/test_openai_compat.py`

**接口：**
- 产出：`OpenAICompatLLM(base_url, api_key, model).complete(...)`，解析 chat completions 中的 tool_calls

- [x] **步骤 1：编写失败测试** — 用 `httpx.MockTransport` 返回 tool_call 载荷，断言解析为 `ToolCall`。  
- [x] **步骤 2：FAIL**  
- [x] **步骤 3：实现 httpx 客户端；永不把 Authorization 写入日志**  
- [x] **步骤 4：离线 PASS**  
- [x] **步骤 5：提交** `feat: add OpenAI-compatible LLM client`

---

### Task 15：FastAPI 应用 + HITL/凭据路由

**文件：**
- 创建：`src/safecode_harness/api/app.py`、`tests/test_api.py`

**接口：**
- 产出：SPEC §3.11 所列路由；`create_app(config) -> FastAPI`

- [x] **步骤 1：编写失败测试** — 用 `TestClient`：凭据 status；用 MockLLM 创建会话；HITL 批准接口。  
- [x] **步骤 2：FAIL**  
- [x] **步骤 3：实现端点 + 内存会话表 + SSE 或轮询事件**  
- [x] **步骤 4：PASS**  
- [x] **步骤 5：提交** `feat: add FastAPI control plane`

---

### Task 16：CLI

**文件：**
- 创建：`src/safecode_harness/cli.py`、`tests/test_cli.py`

**接口：**
- 产出：`safecode cred status|set|clear`、`safecode serve`、`safecode run`

- [x] **步骤 1：编写失败测试** — 调用 `main(["cred", "status"])`（内存 keyring）→ 退出码 0，输出未配置。  
- [x] **步骤 2–5：** 用 argparse 实现；提交 `feat: add CLI entrypoints`

---

### Task 17：WebUI 静态页

**文件：**
- 创建：`web/index.html`、`web/app.js`、`web/styles.css`；由 FastAPI `StaticFiles` 挂载

**接口：**
- 产出：任务表单、事件时间线、HITL 按钮、凭据表单（密码框）

- [x] **步骤 1：编写失败测试** `test_index_served`：GET `/` 返回 200 且包含 `SafeCode`。  
- [x] **步骤 2–5：** 最小 HTML/JS 调 API；提交 `feat: add demo WebUI`

---

### Task 18：沙箱示例仓 + 演示默认

**文件：**
- 创建：`examples/sandbox_repo/README.md`、`examples/sandbox_repo/hello.py`、`examples/sandbox_repo/tests/test_hello.py`

- [x] **步骤 1：编写失败测试** — demo 配置的 workspace 指向 sandbox，且 sandbox 内 pytest 可独立通过。  
- [x] **步骤 2–5：** 添加简单示例项目；提交 `chore: add demo sandbox workspace`

---

### Task 19：Docker + GitLab CI

**文件：**
- 创建：`Dockerfile`、`.gitlab-ci.yml`、`.dockerignore`

- [x] **步骤 1：编写失败检查** — 增加冒烟测试 `tests/test_ci_contract.py`，断言 `.gitlab-ci.yml` 含 `unit-test:`：

```python
from pathlib import Path

def test_gitlab_has_unit_test_job():
    text = Path(".gitlab-ci.yml").read_text(encoding="utf-8")
    assert "unit-test:" in text
```

- [x] **步骤 2：FAIL**（文件尚不存在）  
- [x] **步骤 3：添加 Dockerfile（python slim，默认 MODE=demo，暴露 8000）与 CI：**

```yaml
# .gitlab-ci.yml
stages: [test, build]

unit-test:
  stage: test
  image: python:3.11-bookworm
  script:
    - pip install -e ".[dev]"
    - pytest -q

build-image:
  stage: build
  image: docker:24
  services: ["docker:24-dind"]
  script:
    - docker build -t safecode-harness:$CI_COMMIT_SHORT_SHA .
  rules:
    - if: $CI_COMMIT_BRANCH
```

- [x] **步骤 4：合约测试 PASS；本地 `docker build` 成功**  
- [x] **步骤 5：提交** `chore: add Docker and GitLab CI unit-test job`

---

### Task 20：完善 README + AGENT_LOG 模板

**文件：**
- 修改：`README.md`
- 创建：`AGENT_LOG.md`

- [x] **步骤 1：扩展 README**，必须含：简介 / 安装 / 运行 / 分发 / 目录结构 / 安全边界。  
- [x] **步骤 2：添加 AGENT_LOG.md** 模板（含时间戳列）。  
- [x] **步骤 3：对照 SPEC §7–§10 人工检查**  
- [x] **步骤 4：提交** `docs: complete README and AGENT_LOG template`

---

## 计划自检

1. **SPEC 覆盖：** 模型、Fence、Guardrail、HITL、Loop、Tools、Feedback、Memory、Credentials、Config、OpenAI 客户端、API、CLI、WebUI、机制演示、Docker/CI、sandbox、README — 均有对应 task。`REFLECTION.md` / 冷启动 / Render 部署属流程项，在代码完成后执行（部署见 SPEC，CI 之后进行）。  
2. **占位符：** 已去掉 TBD；Task 7/9/10 行为具体；Task 11–13 步骤略压缩但仍含接口与命令。  
3. **类型一致：** `Action`、`VerdictKind`、`HITLStatus`、`FinalText`/`ToolCall` 命名跨 task 一致。

## 执行门禁

**在开始正式 Subagent-Driven 全量实现之前必须满足：**

1. 人工批准 `SPEC.md` + 本 `PLAN.md`  
2. 用**不同类型**智能体完成冷启动（§4.5），建议跑 Task 3 和/或 Task 5，并填写 `SPEC_PROCESS.md` §6  
3. 根据冷启动结果修订 SPEC/PLAN（如有）

**冷启动范围补充（Q5/Q6）：**
- 允许先做**最小** Task 1 + Task 2（仅到 Task 3/5 可红绿所需），再实现 Task 3 与 Task 5；回报中须标明何为前置、何为所选 task。
- **冷启动默认不执行 git commit**（除非仓库主人另行要求）；正式实现阶段再按各 Task 步骤 5 提交。

## 执行交接

计划已保存至 `PLAN.md` 与 `docs/superpowers/plans/2026-08-05-safecode-harness.md`。

**冷启动门禁通过后，可选两种执行方式：**

1. **Subagent-Driven（推荐）** — 每 task 新子代理 + 两阶段评审  
2. **Inline Execution** — 本会话按 `executing-plans` 批量推进并设检查点  

已选定方式：Subagent-Driven（待冷启动完成后启动）。
