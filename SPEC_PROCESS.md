# SafeCode Harness — 规约过程文档（SPEC_PROCESS）

> 记录与 Superpowers `brainstorming` 协作生成 SPEC / PLAN 的过程。  
> 日期：2026-08-05

---

## 1. 启动与上下文

- **主开发智能体：** Cursor Agent + Superpowers 插件  
- **技能：** `brainstorming` →（SPEC 批准后）`writing-plans`  
- **输入材料：**
  - `AI4SE_Final_Project_通用要求.md`
  - `AI4SE_Final_Project_A_Coding_Agent_Harness.md`
- **工作区初始状态：** 仅有上述两份要求文档，无实现代码（绿场）。

智能体先阅读通用要求与 A 文件，确认项目类型为 **Coding Agent Harness**，并列出硬约束：自研主循环、mock-LLM 可测机制、六维最低实现 + 一维做深、凭据、分发、WebUI/线上 URL、GitLab `unit-test`、TDD、完整交付清单。

---

## 2. Brainstorming 关键节点

### 2.1 智能体追问得好的问题（摘要）

1. **核心使用场景**是什么（本地安全 / 教学拆解 / 无人值守修测试）——迫使先回答「为何有人用」，而非直接堆功能。  
2. **主贡献维度**只能有一个做深——纠正「治理+反馈都深」导致两边都不够分的风险。  
3. **本地助手 vs 公网 WebUI** 如何拼——暴露课程交付与产品叙事的张力，引出双模式。  
4. **HITL 深度档位**——把「主贡献」落到可单测的状态机，而不是口头安全。

### 2.2 至少三轮关键迭代与决策

#### 迭代轮次 1 — 产品场景

- **智能体提案：** A 本地安全 / B 教学演示 / C 无人值守修测试 / D 其它  
- **我的选择：** **A（本地安全 coding 助手）**  
- **决策：** 产品卖点 = 危险动作拦截 + HITL，让人敢放开跑。  
- **修正了什么：** 避免一上来做成「又一个 Cursor 克隆」或纯教学玩具。

#### 迭代轮次 2 — 主贡献与「AB」歧义

- **智能体提案：** 治理 / 反馈 / 工具 / 记忆  
- **我的首次回复：** `AB`（想同时做深治理与反馈）  
- **智能体追问：** 课程要求单一主贡献；给出 A 治理主 / B 反馈主 / C 双主角但分主次  
- **我的选择：** **A（治理为主）**；反馈做扎实最低版  
- **决策：** SPEC「领域与机制设计」以 Guardrail + HITL + WorkspaceFence 为 main contribution。  
- **AI 建议采纳：** 必须单主角，否则评分与机制演示焦点涣散。  
- **我推翻的：** 「两个都深」的初衷——改为治理深、反馈够用。

#### 迭代轮次 3 — 双模式与工程约束打包确认

连续确认：

| 问题 | 我的选择 | 影响 |
|------|----------|------|
| 技术栈 | Python | FastAPI + pytest + keyring |
| 本地 vs 线上 | **双模式 A** | local 真仓库 + demo 沙箱 Mock |
| LLM | `https://njusehub.info/v1`（OpenAI 兼容） | `OpenAICompatLLM` + Mock |
| 分发 | Docker | 一镜像双模式 |
| 凭据 | OS 钥匙串 | 无 `.env` 回退（SPEC 写明） |
| HITL 深度 | 规则护栏 + 状态机（不做会话记忆批准） | 主贡献范围锁定 |
| 架构方案 | 单体 Python 服务（方案 1） | 拒绝库/UI 拆分与队列拆分 |

- **AI 建议采纳：** 单体 + 双模式 + Docker，最贴合期末周期与课程判据。  
- **我确认推翻的方案：** 纯隧道临时 URL（不稳）、云端沙箱为主（稀释「本地」叙事）、worker 队列（过度设计）。

#### 设计分段签字

智能体按 §1 架构 → §2 模块 → §3 数据流/错误 → §4 安全分发 → §5 测试与验收 分段呈现；我均回复 **通过 / ok**，整份设计确认。

---

## 3. 哪些建议采纳 / 哪些修正

| 来源 | 内容 | 结果 | 原因 |
|------|------|------|------|
| AI | 场景选「本地安全」并对齐治理主贡献 | 采纳 | 与题目「机制须为代码」和产品叙事一致 |
| AI | 不要双主角同等深度 | 采纳 | 课程 A.4-D 明确要求一个 main contribution |
| AI | 双模式解决 WebUI 硬性交付 | 采纳 | 否则本地产品无法诚实提供公网 URL |
| AI | 方案 1 单体 Python | 采纳 | 可测性与工作量平衡最优 |
| 我 | 指定 njusehub 网关而非泛化 OpenAI | 采纳并写入 SPEC | 课程/学校实际可用端点 |
| 我 | 初衷 AB 都深 | **修正为仅治理深** | 避免浅尝两头 |
| AI | HITL 可加会话级记住批准（档位 B） | **未采纳** | 控制主贡献范围，YAGNI |

---

## 4. Spec 自检记录（2026-08-05）

落盘后对 `SPEC.md` 做了快速自检并已就地修正：

1. **Placeholder scan：** 将模型默认值明确为 `gpt-4o-mini`（可配置覆盖）；将线上部署默认平台明确为 Render。  
2. **Internal consistency：** 双模式 / 治理主贡献 / 禁止高层 agent 框架 / mock 单测 前后一致。  
3. **Scope check：** 单一产品单体仓库，可纳入一份 PLAN。  
4. **Ambiguity check：** HITL 不做会话级记住批准；凭据不做 `.env` 回退——已写死，避免实现期分歧。

请人工审查 `SPEC.md`；若无修改意见，视为规约签字，进入 `PLAN.md` 执行准备（仍须冷启动验证后才写实现）。

---

## 5. 对 brainstorming 技能的反思（初稿）

**做得好的地方：**

- 强制「一次一问」和多选，减少空泛闲聊，决策可追溯。  
- 在架构方案阶段才给 2–3 选项，避免过早锁实现细节。  
- 分段设计签字降低「一整份 SPEC 一次性翻车」的风险。  
- HARD-GATE（先设计后实现）与课程门禁一致。

**让我不满或需注意的地方：**

- 用户用 `A`/`AB` 简答时，字母选项在不同问题间复用，偶发歧义（如方案用 1/2/3 时仍回 `A`）——需智能体复述确认（本次将 `A` 解释为推荐方案 1）。  
- 过程对「交付清单里的 WebUI」追问偏晚；若更早提出，双模式会更快收敛。  
- 技能默认要把设计 commit 进 git；与「仅在用户要求时 commit」的个人规则可能冲突——本次文档落盘后是否提交由我显式决定。

---

## 6. 冷启动试运行（已完成 · 2026-08-05）

> 按通用要求 §4.5：使用**与主开发不同**的智能体类型，全新 session，仅凭 `SPEC.md` + `PLAN.md` 实现 1–2 个 task，遇不确定即暂停。  
> **提示词模板：** [`docs/COLD_START_PROMPT.md`](docs/COLD_START_PROMPT.md)  
> **实现方式（已选定）：** Subagent-Driven（`subagent-driven-development`）

| 字段 | 内容 |
|------|------|
| 第二智能体类型 | **Claude Code**（与主开发 Cursor 不同类型；本记录按课程冷启动填写） |
| 选取的 PLAN task | **Task 3** WorkspaceFence；**Task 5** HITL 状态机；前置最小 **Task 1** 脚手架、**Task 2** 模型 |
| 暂停并提问的位置 | 动手前集中澄清 **Q1–Q6**（测试范围、symlink 实现、HITL 事件范围、`action_id`、不 commit、允许最小前置）。环境侧因无 Python 3.11+ / PyPI 慢暂停，后安装 Python 3.12.10 并用清华 PyPI |
| 暴露的 SPEC 缺陷 | PLAN Task 3 初版样例「`resolve()` 后再 `is_symlink()`」与 SPEC「可可靠检测则 deny」冲突；SPEC §9.3 曾写 `request(action)` 与 PLAN `action_id` 不一致（已修订）；国内安装环境未写入 PLAN（已补镜像说明） |
| 与原意不一致的解读 | Fence：symlink 为真时先解析目标再判逃逸，非 symlink 用 `resolve`+`is_relative_to`（父级 symlink 由最终 resolve 兜住）。HITL：严格不发 `hitl_wait`。跨平台：相对 `..` + `tmp_path.parent` 绝对路径，未为 Win 单独拆文件 |
| 产出差距 | 含修订后 symlink 测例；未 commit；未做 Task 4+；`pyproject.toml` 已声明 `safecode` 入口但 `cli.py` 尚无（不影响本冷启动测例） |
| 对 SPEC/PLAN 的修订 | 见下「修订摘要」；Q1–Q6 决议表见本节末 |

### 测试证据

```text
py -3.12 -m pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
py -3.12 -m pytest tests/test_scaffold.py tests/test_models.py tests/test_fence.py tests/test_hitl.py -v
→ 10 passed in 0.14s
  （含 test_denies_symlink_escaping_workspace PASSED）
```

### 修订摘要（冷启动驱动）

1. PLAN Task 3：补 symlink 用例；禁止无效 `resolve→is_symlink` 顺序；给出 fail-closed 实现指引。  
2. PLAN Task 5：明确不发 `hitl_wait`；签名为 `request(action_id)`。  
3. SPEC §9.3：改为 `request(action_id: str) -> HITLDecision`。  
4. PLAN 全局约束：增加国内 Python/PyPI 镜像说明。  
5. 冷启动默认不 git commit；允许最小 Task 1+2 前置。

### 冷启动澄清决议（Q1–Q6）

| 问题 | 决议 |
|------|------|
| Q1 Task 3 测试范围 | **B**：补最小符号链接 + 跨平台路径用例，对齐 SPEC §3.4 |
| Q2 symlink 样例 | **B**：保持接口；禁止 resolve 后再 is_symlink；可可靠检测则 fail-closed deny |
| Q3 hitl_wait | **是**：Task 5 不发事件，留给 Task 9 / `events.py` |
| Q4 request 签名 | **是**：按 PLAN 用 `action_id: str`（SPEC §9.3 已改） |
| Q5 git commit | **是**：冷启动默认不 commit |
| Q6 前置 | **允许**最小 Task 1+2，再做 3 与 5；回报中标明前置 |

**结论：** 冷启动门禁已通过并关闭（2026-08-05）。文档与测试证据见上。已进入 **Subagent-Driven**：Task 1/2/3/5 记入进度账本为 complete；下一实现任务为 **Task 4 Guardrail**。`cli.py` 延后至 Task 16。

---

## 7. 产出物索引

| 文件 | 状态 |
|------|------|
| `SPEC.md` | 已落盘；冷启动后 §9.3 已对齐 |
| `docs/superpowers/specs/2026-08-05-safecode-harness-design.md` | 设计副本 |
| `PLAN.md` | 已落盘；Task 3/5/门禁/镜像说明已按冷启动修订 |
| `docs/superpowers/plans/2026-08-05-safecode-harness.md` | PLAN 副本 |
| 实现代码 | 冷启动已产出 Task 1–3、5；**冷启动门禁已关闭**；已进入 Subagent-Driven（自 Task 4 起） |
| `AGENT_LOG.md` | 已建立；含规约/冷启动/SDD 启动记录 |
| `.superpowers/sdd/progress.md` | SDD 进度账本 |
