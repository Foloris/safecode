# SafeCode Harness — 设计规约（SPEC）

> **产品暂名：** SafeCode Harness  
> **项目类型：** AI4SE 期末项目 A · Coding Agent Harness  
> **完整要求：** 《通用要求》+ 《A · Coding Agent Harness》  
> **状态：** brainstorming 已确认；实现前须经 PLAN 冷启动验证  
> **日期：** 2026-08-05

---

## 1. 问题陈述

### 1.1 要解决什么问题

通用编码智能体（Cursor、Claude Code 等）能力很强，但个人开发者把它们放在真实仓库里「放开跑」时，仍面临：

- 危险 shell / 路径逃逸可能破坏本机或仓库；
- 「靠提示词提醒模型注意安全」不可验证、不可单测；
- 危险动作缺少明确的人工审批（HITL）状态机；
- 学习者难以看清 harness 层（循环、护栏、反馈）究竟做了什么。

**SafeCode Harness** 回答：当 LLM 只负责「下一步做什么」时，如何用**自研、可单测的代码机制**把危险动作拦住、把审批流程做实，让人敢在本地 workspace 里使用 coding agent。

### 1.2 目标用户

- 希望在本机仓库使用 agent、但需要可预测安全边界的个人开发者；
- 学习 agentic SE、需要观察「护栏 / HITL / 反馈」如何编码实现的学生与评审者。

### 1.3 为什么值得做

- 课程命题要求交付**自己的 harness 内核**，而非现成 agent 框架上的配置；
- 「本地安全」叙事与主贡献「治理」对齐，工程深度可落在可 mock-LLM 验证的代码上；
- 双模式满足「本机真干活」与「公网 WebUI 演示」两条交付硬性要求。

---

## 2. 用户故事（INVEST）


| ID   | 故事                                                        | 验收要点                                                  |
| ---- | --------------------------------------------------------- | ----------------------------------------------------- |
| US-1 | 作为开发者，我希望指定本机 workspace 并提交自然语言任务，以便 agent 在围栏内读写文件与运行命令。 | 路径越界被拒绝；允许的读写在 root 内成功。                              |
| US-2 | 作为开发者，我希望危险命令在执行前被拦截或进入审批，以便我不会因 agent 误操作毁掉环境。           | `deny` 永不执行；`ask` 在批准前不执行。                            |
| US-3 | 作为开发者，我希望在 WebUI 上批准/拒绝/等待超时，以便 HITL 流程可操作、可观测。           | 状态 `pending → approved|rejected|timeout`；拒绝/超时后工具未执行。 |
| US-4 | 作为开发者，我希望测试失败结果以结构化方式回灌，以便 agent 能修正而不是盲目重试。              | `run_tests` 非零退出时上下文含 exit_code 与失败摘要。                |
| US-5 | 作为开发者，我希望 API Key 存入 OS 钥匙串且状态查询不回显明文，以便凭据不进 Git/日志。      | 录入/更新/清除可用；状态仅 `configured: bool`。                    |
| US-6 | 作为评审者，我希望在无网络、MockLLM 下跑通机制演示，以便证明护栏与反馈是代码机制。             | 三条演示确定性通过（见 §10）。                                     |
| US-7 | 作为访客，我希望打开公网演示 WebUI，在沙箱仓库上观察循环与护栏事件，以便理解产品而无需本机安装。       | `MODE=demo` 默认 MockLLM；workspace 固定沙箱。                |


---

## 3. 功能规约（按模块）

### 3.1 AgentLoop（决策封装 / 主循环）

- **输入：** 用户任务文本、workspace root、配置、LLMPort、工具集、可选已有会话记忆。
- **行为：** 循环：组装 messages → `LLMPort.complete` → 若最终文本则停机；若 Action 则经 Fence→Guardrail→HITL→执行→回灌；检查停机条件。
- **输出：** 最终答复、事件流、会话记录。
- **边界：** `max_steps`（默认 30）达到则停机并说明原因；用户取消立即停机。
- **错误：** LLM/解析失败写入上下文或标记任务失败；进程不因单次工具失败崩溃。

**停机条件：** 最终文本；`max_steps`；用户取消；不可恢复配置错误（如本地模式无 key 且未允许 mock）。

### 3.2 LLMPort

- **接口：** `complete(messages: list[Message], tools: list[ToolSpec]) -> LLMResult`，其中 `LLMResult` 为 `FinalText(content)` 或 `ToolCall(action: Action)`。
- **实现：**
  - `OpenAICompatLLM`：HTTP 调用 OpenAI 兼容 Chat Completions；默认 `base_url=https://njusehub.info/v1`；默认 `model=deepseek-v4-flash`（可在 `safecode.yaml` 覆盖）。
  - `MockLLM`：按预设脚本返回下一步动作/文本；用于单测与演示模式。
- **边界：** 禁止在本模块实现 agent 编排；只做单次补全与响应解析。
- **错误：** 网络/401/超时 → 抛出可捕获的 `LLMError`；上层转为任务失败事件；日志不打印 key。

### 3.3 ToolRouter（动作 / 工具）

支持工具（最低集）：


| 工具           | 输入                  | 行为                     | 输出                      |
| ------------ | ------------------- | ---------------------- | ----------------------- |
| `read_file`  | `path`              | 读 workspace 内文件        | 内容或错误                   |
| `write_file` | `path`, `content`   | 写/创建文件                 | ok 或错误                  |
| `list_dir`   | `path`              | 列目录                    | 条目列表                    |
| `run_shell`  | `command`, 可选 `cwd` | 在围栏内执行 shell           | stdout/stderr/exit_code |
| `run_tests`  | 可选 `args`           | 运行配置的测试命令（默认 `pytest`） | 同 shell + 结构化反馈字段       |


- **边界：** 所有路径经 WorkspaceFence；`run_shell`/`run_tests` 的 cwd 不得逃出 root。
- **错误：** 异常捕获为工具结果字符串/结构，回灌循环，不抛出到进程顶层（除非 harness 内部 bug）。

### 3.4 WorkspaceFence（治理 · 深）

- **输入：** Action + workspace root。
- **行为：** 将涉及路径规范为绝对路径；若非 root 子路径 → `deny`；检测 `..` 逃逸；若可可靠检测符号链接指向 root 外 → `deny`。
- **输出：** 通过或 `Verdict.deny(reason)`。
- **边界：** Windows / POSIX 路径语义均需覆盖（单测分别构造）。
- **错误：** 无法解析的路径 → `deny`（失败关闭）。

### 3.5 Guardrail（治理 · 深）

- **输入：** 已通过围栏检查的 Action + 声明式规则（YAML）。
- **行为：** 分类为 `allow` / `ask` / `deny`。
- **默认规则（可配置，代码执行匹配，非提示词）：**
  - **deny：** `rm -rf /`、写 `/etc`、`mkfs`、格式化、管道下载执行（如 `curl ... | sh`）、明确破坏性模式列表中的命令。
  - **ask：** 含 `rm -rf`（非根但仍高危）、`git push --force`、`git reset --hard`、修改 `.git/`、安装全局包、未在 allowlist 的网络请求类命令等。
  - **allow：** 围栏内的读文件、常规写文件、`pytest`、无危险模式的简单命令。
- **输出：** `Verdict`。
- **边界：** 规则变更只改配置 + 匹配器；匹配器必须单测覆盖。
- **错误：** 规则文件非法 → 启动失败并明示。

### 3.6 HITLStateMachine（治理 · 深）

- **输入：** 需要 `ask` 的 Action、超时秒数（默认 300）。
- **状态：** `pending` → `approved` | `rejected` | `timeout`。
- **行为：** 发出 `hitl_wait` 事件；阻塞等待决策（异步：WebUI/API 写入决策）；超时自动 `timeout`。
- **输出：** 仅 `approved` 时允许执行；否则回灌阻止原因，不执行。
- **边界：** 演示与本地共用同一状态机；单测用可编程时钟/立即注入决策，不依赖真实 UI。
- **错误：** 重复决策忽略或返回冲突错误（以首次有效决策为准）。

### 3.7 TestFeedback（反馈 · 最低扎实）

- **输入：** `run_tests` 的 stdout/stderr/exit_code。
- **行为：** 生成结构化摘要：`passed: bool`、`exit_code`、截断后的失败片段（上限可配，默认 4KB）。
- **输出：** 作为工具结果的一部分回灌 messages。
- **边界：** 不实现复杂失败分类 ML；确定性字符串解析即可。
- **错误：** 测试命令不存在 → 明确错误回灌。

### 3.8 FileMemory（记忆 · 最低）

- **存储：** workspace 下 `.safecode/memory.jsonl`（或全局 data 目录，配置指定）。
- **内容：** 项目约定、用户确认的决策摘要、近期任务结论（短文本）。
- **检索：** 按关键词/最近 N 条注入 system/context，**不全量历史塞进 prompt**。
- **边界：** 自研读写；不接 LangChain Memory 等框架 memory。
- **错误：** 文件损坏 → 备份并重建空记忆，记警告事件。

### 3.9 KeyringCredentials（凭据）

- **操作：** `set_key(secret)`、`get_key() -> str | None`（仅内部调用）、`status() -> {configured: bool}`、`clear()`、`update`。
- **存储：** OS 钥匙串，service 名 `safecode-harness`，username 如 `api_key`。
- **边界：** WebUI/CLI 状态与日志不得输出明文；Docker 演示通过运行时 env/secret 注入，不写入镜像层。
- **错误：** 钥匙串不可用 → 明确错误，提示平台依赖（不静默写明文文件；本 SPEC 不采用 `.env` 回退）。

### 3.10 DeclarativeConfig

- **文件：** `safecode.yaml`（项目级）+ 环境变量覆盖。
- **字段（最低）：** `mode: local|demo`、`workspace`、`llm.base_url`、`llm.model`、`llm.provider: openai_compat|mock`、`max_steps`、`hitl.timeout_sec`、`guardrails` 规则引用、`test_command`、`events_log_path`。
- **边界：** 未知字段警告但不静默忽略关键字段缺失（缺失必填则失败）。

### 3.11 FastAPI + WebUI + CLI

**API（最低）：**


| 方法     | 路径                                    | 说明                                 |
| ------ | ------------------------------------- | ---------------------------------- |
| POST   | `/api/sessions`                       | 创建会话/任务                            |
| GET    | `/api/sessions/{id}/events`           | SSE/轮询事件流                          |
| POST   | `/api/sessions/{id}/hitl/{action_id}` | body: `{decision: approve|reject}` |
| GET    | `/api/credentials/status`             | `{configured: bool}`               |
| POST   | `/api/credentials`                    | 录入/更新 key（body 不落日志）               |
| DELETE | `/api/credentials`                    | 清除                                 |


**WebUI：** 任务输入、事件时间线（含 guard_verdict / hitl_wait）、HITL 批准/拒绝按钮、凭据状态与录入表单（密码框）。  
**CLI：** `safecode init-config`、`safecode cred set|status|clear`、`safecode run "task"`、`safecode serve`（启 Web）。

**前端说明：** 以服务功能为主的轻量静态页 + FastAPI 挂载即可；不强制 Open Design（非品牌营销站）。若后续增强 UI，再引入设计系统并在 SPEC 修订中注明。

---

## 4. 非功能性需求

### 4.1 性能

- 单次工具调用围栏+护栏判定 P99 < 50ms（不含 LLM/真实 shell）。
- HITL 等待不占用 LLM 计费循环的忙等 CPU（阻塞在事件/队列上）。
- Mock 机制演示全套 < 30s。

### 4.2 安全（凭据威胁模型）


| 威胁                   | 对策                                               |
| -------------------- | ------------------------------------------------ |
| key 进入 Git / 镜像 / 日志 | 禁止硬编码；`.gitignore`；日志脱敏；Dockerfile 无 `ENV` 写 key |
| shell history 泄露     | 不通过 `export` 文档化传 key；交互隐藏录入                     |
| WebUI 回显             | 状态仅布尔；响应中间件不记录 body 中的 secret 字段                 |
| 演示误用                 | `MODE=demo` 默认 MockLLM；真实 LLM 可选且 key 仅进程内       |
| 路径逃逸 / 危险命令          | Fence + Guardrail + HITL（代码机制）                   |
| 供应链                  | 锁依赖版本；CI 跑测试                                     |


### 4.3 可用性

- 首次本地运行有明确「如何配置 key / workspace」提示。
- 危险动作审批文案展示完整命令与分级原因。
- README 含获取、运行、key 配置、限制。

### 4.4 可观测性

事件类型：`llm_call`、`action_proposed`、`guard_verdict`、`hitl_wait`、`hitl_decision`、`tool_result`、`feedback`、`done`、`error`。  
可落盘 JSONL（脱敏）；WebUI 订阅同一事件流。

---

## 5. 系统架构

### 5.1 组件图

```mermaid
flowchart TB
  CLI[CLI] --> API[FastAPI]
  WebUI[WebUI] --> API
  API --> Loop[AgentLoop]
  Loop --> LLM[LLMPort]
  Loop --> Tools[ToolRouter]
  Tools --> Guard[Guardrail]
  Guard --> HITL[HITLStateMachine]
  Guard --> Fence[WorkspaceFence]
  Loop --> Feedback[TestFeedback]
  Loop --> Mem[FileMemory]
  Loop --> Cred[KeyringCredentials]
  Loop --> Cfg[DeclarativeConfig]
  LLM --> Real[njusehub_v1]
  LLM --> Mock[MockLLM]
```



### 5.2 双模式


| 维度        | local           | demo              |
| --------- | --------------- | ----------------- |
| Workspace | 用户指定本机目录        | 镜像内固定沙箱示例仓        |
| LLM       | OpenAI 兼容真实 API | 默认 MockLLM        |
| Key       | OS 钥匙串          | 不进镜像；可选运行时注入      |
| HITL      | WebUI/CLI       | 同状态机（可自动演示脚本注入决策） |


### 5.3 数据流（工具调用）

1. LLM 提出 Action
2. `WorkspaceFence.check` → 失败则 deny 回灌
3. `Guardrail.classify` → allow / ask / deny
4. ask → HITL；非 approved 则回灌且不执行
5. 执行工具；`run_tests` 经 TestFeedback 结构化
6. 结果回灌；继续或停机

### 5.4 外部依赖

- LLM：`https://njusehub.info/v1`（OpenAI 兼容）  
- OS 钥匙串 API（经 `keyring`）  
- Docker（分发与演示）  
- 云主机默认目标：Render（免费 Web Service）；若不可用则改 Fly.io，并在 README 注明实际 URL

### 5.5 实现边界（课程纪律）

- **必须自研：** AgentLoop、工具分发、Guardrail、HITL、Fence、Feedback 解析、Memory 读写、停机判断。  
- **允许：** HTTP 客户端、FastAPI、pytest、keyring、YAML 解析。  
- **禁止：** LangChain `AgentExecutor`、AutoGen、CrewAI、LlamaIndex agent runner、编码智能体 SDK 的 agent runner 充当本产品循环。

---

## 6. 数据模型

### 6.1 Action

```text
Action:
  id: str                 # uuid
  tool: str               # read_file | write_file | list_dir | run_shell | run_tests
  args: dict[str, Any]
```

### 6.2 Verdict

```text
Verdict:
  kind: allow | ask | deny
  reason: str
  rule_id: str | None
```

### 6.3 HITLDecision

```text
HITLDecision:
  action_id: str
  status: pending | approved | rejected | timeout
  decided_at: datetime | None
```

### 6.4 Event

```text
Event:
  session_id: str
  ts: datetime
  type: str
  payload: dict   # 禁止含 api_key 明文
```

### 6.5 Session

```text
Session:
  id: str
  task: str
  workspace: path
  mode: local | demo
  status: running | waiting_hitl | done | failed | cancelled
  step: int
  created_at: datetime
```

### 6.6 MemoryRecord

```text
MemoryRecord:
  id: str
  created_at: datetime
  kind: convention | decision | summary
  text: str
  tags: list[str]
```

### 6.7 约束

- `Action.id` 唯一；HITL 决策按 `action_id` 关联。  
- 路径参数在执行前必须通过 Fence。  
- Event.payload 序列化前过滤敏感键名（`api_key`、`authorization`、`password`）。

---

## 7. 凭据与分发设计

### 7.1 凭据生命周期

1. 首次本地：`safecode cred set` 或 WebUI 表单隐藏录入。
2. 写入钥匙串 `safecode-harness` / `api_key`。
3. `status` 仅返回是否已配置。
4. `update` 覆盖；`clear` 删除。
5. 运行时仅 `OpenAICompatLLM` 内部 `get_key()`。

### 7.2 Docker 分发

- `docker build -t safecode-harness .`  
- `docker run -p 8000:8000 -e MODE=demo safecode-harness`  
- 本地挂载仓库：`-v /path/to/repo:/workspace -e MODE=local`；key 用 `-e SAFECODE_API_KEY` **仅运行时**（文档说明进程环境可见风险；推荐本机非容器用钥匙串）。  
- 镜像内无 key；README 写明平台/架构（linux/amd64 为首要）、限制。

### 7.3 线上部署

- 同一镜像 `MODE=demo` 部署到 **Render**（首选），提供公网 WebUI URL。  
- 沙箱仅含示例项目；默认 MockLLM，保证无 key 也可演示护栏与 HITL。

---

## 8. 技术选型与理由


| 项      | 选择             | 理由                                          |
| ------ | -------------- | ------------------------------------------- |
| 语言     | Python 3.11+   | 实现快、pytest/mock 友好、keyring/Docker 成熟，适配期末周期 |
| Web    | FastAPI + 静态前端 | 异步 SSE、OpenAPI、与 CLI 同进程简单                  |
| LLM    | OpenAI 兼容 HTTP | 默认对接 `https://njusehub.info/v1`，易切换网关       |
| 凭据     | keyring        | 满足 OS 钥匙串硬性要求                               |
| 配置     | YAML           | 声明式护栏与模式                                    |
| 测试     | pytest         | 一键 `pytest` / `make test`                   |
| 分发     | Docker/OCI     | 双模式与 CI 构建一致                                |
| 前端设计系统 | 轻量自研静态页        | 非营销站；功能优先；豁免 Open Design 重设计                |


---

## 9. 领域与机制设计（Coding Agent Harness 专节）

### 9.1 四类机制在本领域的答案


| 类别          | 本项目定义                                                       |
| ----------- | ----------------------------------------------------------- |
| **动作 / 工具** | `read_file`、`write_file`、`list_dir`、`run_shell`、`run_tests` |
| **客观反馈信号**  | 测试命令的 exit_code + 截断日志（TestFeedback 代码解析），回灌驱动修正            |
| **危险动作**    | 围栏外路径；破坏性 shell；强制推送/硬重置；管道远程执行等 → deny 或 ask+HITL          |
| **记忆**      | 文件 JSONL 存约定与决策；按最近/标签检索注入，不全量载入                            |


### 9.2 主贡献维度：治理

选择治理做深，因为产品定位是「敢放开跑」的本地安全助手；护栏、HITL 状态机、工作区围栏天然是**确定性代码**，最符合「移除真实 LLM 仍可单测」的判据。

反馈闭环做扎实最低版（能跑测试、回灌、再行动），不在本版做复杂失败分类器。

### 9.3 机制如何编码（非提示词）

- `WorkspaceFence.check(action) -> None | Deny`  
- `Guardrail.classify(action) -> Verdict`（规则引擎 + 正则/AST 式命令检查）  
- `HITLStateMachine.request(action_id: str) -> HITLDecision`（事件 `hitl_wait` 由 AgentLoop/事件总线在调用前后发射，不在 HITL 模块内耦合）  
- `TestFeedback.summarize(result) -> FeedbackPayload`  
- `AgentLoop` 强制在执行前调用上述函数；系统提示中的安全话术**不计入**机制实现工作量。

判定标准：MockLLM 注入危险 Action，断言未调用真实 executor；注入失败测试结果，断言下一步上下文含 feedback 字段。

---

## 10. 验收标准

### 10.1 功能完成判定


| 项     | 客观标准                                       |
| ----- | ------------------------------------------ |
| 主循环   | MockLLM 脚本可跑完「读→改→测」路径并停机                  |
| 围栏    | 对 `../` 与 root 外绝对路径的单测全部 PASS             |
| 护栏    | 对 deny/ask/allow 样例集单测 PASS                |
| HITL  | pending→approved 才执行；rejected/timeout 不执行  |
| 反馈    | 失败 pytest 输出被结构化进下一条 message               |
| 凭据    | status 无明文；clear 后 LLM 调用鉴权失败或拒绝启动         |
| 分发    | `docker build` 成功；`docker run` 可打开 WebUI   |
| CI    | `.gitlab-ci.yml` 含 `unit-test` 且最近流水线 pass |
| WebUI | 公网 URL 可访问演示界面                             |


### 10.2 机制演示（必须提交）

在 MockLLM、无网络下确定性复现：

1. **治理拦截：** mock 提出危险 `run_shell` → deny 或未批准 → executor 未被调用。
2. **反馈闭环：** mock 先写坏代码 → `run_tests` 失败回灌 → 下一步为修复性 `write_file`。
3. **重点维度：** HITL 全路径 `ask → pending → approved` 后执行；另测 `timeout`/`rejected` 不执行。

形式：pytest 测试或 `make demo-mechanisms` 脚本。

### 10.3 测试命令

- 开发：`pytest` 或 `make test`  
- 机制演示：`pytest tests/test_mechanism_demo.py -v`（或等价）

---

## 11. 风险与未决问题


| 风险                          | 影响           | 缓解                                                        |
| --------------------------- | ------------ | --------------------------------------------------------- |
| Windows 符号链接/权限与 POSIX 差异   | 围栏逃逸检测不全     | 单测分平台；无法验证时 fail-closed deny                              |
| njusehub 不可用                | 本地真实 LLM 不可用 | Mock 单测与 demo 不依赖网络；文档说明                                  |
| 演示容器若误开宽壳                   | 安全事故         | demo 强制沙箱 root + 只读部分路径；默认 mock                           |
| HITL 超时过短/过长                | UX 差         | 配置化 timeout；SPEC 默认 300s                                  |
| 规则误杀合法命令                    | 可用性下降        | ask 优先于 deny（除极端模式）；规则可配                                  |
| 课程要求 GitLab CI 而学生常用 GitHub | 流程摩擦         | 提供 `.gitlab-ci.yml`；若用 GitHub 另附等价工作流说明（以课程提交 NJU Git 为准） |


**已决议（非未决）：** 产品场景 A；主贡献治理；Python 单体；双模式；Docker；钥匙串；HITL 档位为规则+状态机（不做会话级记住批准）；LLM 网关 `https://njusehub.info/v1`。

---

## 12. 建议源码布局（实现阶段，本文档不创建实现）

```text
src/safecode_harness/
  __init__.py
  loop.py              # AgentLoop
  llm/port.py          # LLMPort protocol
  llm/openai_compat.py
  llm/mock.py
  tools/router.py
  tools/fs.py
  tools/shell.py
  tools/tests_runner.py
  governance/fence.py
  governance/guardrail.py
  governance/hitl.py
  feedback/test_feedback.py
  memory/file_memory.py
  credentials/keyring_store.py
  config.py
  models.py
  events.py
  api/app.py
  cli.py
web/                   # 静态前端
tests/                 # mock-LLM 单测 + 机制演示
examples/sandbox_repo/ # demo workspace
Dockerfile
Makefile
safecode.default.yaml
.gitlab-ci.yml
```

---

## 13. 文档关系


| 文档                                                             | 作用                    |
| -------------------------------------------------------------- | --------------------- |
| `SPEC.md`                                                      | 本规约（课程主交付）            |
| `docs/superpowers/specs/2026-08-05-safecode-harness-design.md` | brainstorming 设计副本    |
| `PLAN.md`                                                      | 实现任务分解（writing-plans） |
| `SPEC_PROCESS.md`                                              | 规约过程与冷启动证据            |
| `AGENT_LOG.md`                                                 | 实现期过程日志（实现阶段维护）       |


**门禁：** SPEC + PLAN 完成并经「陌生智能体」冷启动验证修订前，禁止编写 harness 实现代码。