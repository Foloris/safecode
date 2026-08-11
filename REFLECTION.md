# [REFLECTION.md](http://REFLECTION.md)

> **AI 辅助说明**：本文在本人过程材料（`SPEC_PROCESS.md`、`AGENT_LOG.md`、开发日志与答辩提纲）基础上整理成文，并经 AI 辅助润色与结构调整；观点、取舍与案例均为本人判断。

---

## 1. 项目与我的角色

我选择 A 类 Coding Agent Harness，是因为课程命题「Agent = LLM + Harness」比再做一个业务应用更贴合 AI4SE：真正要交的不是提示词，而是可单测的循环、工具、治理与反馈。产品叙事定为「本地安全 coding 助手」——让人敢在指定 workspace 里把 agent 放开跑——因此主贡献锁定为**治理**：WorkspaceFence、Guardrail、HITL，而不是六个维度平均用力。

开发上我以 Cursor Agent + Superpowers 为主干，冷启动用异种智能体（过程记录为 Claude Code）仅凭 SPEC/PLAN 试跑；自己同时承担 PM、评审与最终责任人。时间主要花在：规约阶段的场景与主角抉择、冷启动修订、治理与 MockLLM 红绿、以及后期 WebUI/演示体验与 Windows 现实问题（路径叠层、shell 编码）。这与课程目标一致：训练的是「做什么」和「做对了吗」的判断力，而不是把作业外包给模型。

## 2. Superpowers：哪些有用，哪些偏形式

**发挥较大作用的：**

- **brainstorming**：最有价值的是逼我二选一。我一度想「治理 + 反馈都深」，智能体追问后改成治理为主、反馈做扎实最低版——否则机制演示与评分焦点都会散。
- **writing-plans**：把 Fence / Guardrail / HITL / Loop 拆成「可先写失败测试」的 task，后面才能用 MockLLM 证明「机制在代码里」。
- **test-driven-development**：对护栏尤其关键。先构造 `Action(command="rm -rf /")` 再断言 deny，离开真实 LLM 也能绿；这直接对应 A 文件「移除 LLM 后还能测吗」的硬标准。
- **冷启动（§4.5）**：这是规约阶段最像「同侪评审」的一步。异种 agent 卡在 Windows 上「先 resolve 再 is_symlink」无效、以及 HITL API 签名不一致——这些在我与主 agent 的共享语境里几乎看不见。

**偏形式或摩擦大的：**

- 「每个 task 两阶段评审 + 永远新鲜 subagent」在时间紧时容易被控制器直接按 PLAN 做 TDD 收尾替代；纪律骨架还在，过程完整度与理想 Superpowers 流程有落差。
- **worktree / 每模块一 PR**：实际多为 `main` 上连续 commit。这是我主动用速度换流程纯度的结果，答辩时应诚实说明，而不是假装做过完整 PR 矩阵。

印象最深的一次 skill 对话，是 brainstorming 把「本地安全」与「公网 WebUI」拆开追问，逼出双模式（`local` 真仓库 / `demo` 沙箱 + Mock）——既满足课程公网演示，又不牺牲「钥匙串 + 真 workspace」的安全叙事。

## 3. TDD：阻碍还是放大器？

对我而言更像**放大器**，尤其在治理与机制演示上。没有红绿约束，很容易写成系统提示里的「请不要执行危险命令」；TDD 迫使拦截落在 `guardrail.classify` / `fence.check` / HITL 状态迁移上，机制演示用例才能 3/3 确定复现。

代价也很真实：冷启动与环境（PyPI 镜像、符号链接权限、Windows 编码）会拖慢「第一笔绿」。我自己改过/推翻过的例子包括：HITL 模块一度耦合事件发射，与 SPEC「HITL 只管状态、事件由 Loop 发」不一致，测试与实现一起改到解耦；以及 Task 11 曾有 `FileMemory` 模块却未注入主循环——单测绿了模块，但产品闭环假绿，后来才补上 recent N + done 摘要落盘。这说明 TDD 保护的是「函数行为」，不自动保证「接进主循环」。

## 4. Subagent 能自主多久？Task 颗粒度

短 task（Guardrail、MockLLM、单一工具）subagent 较稳，能较长时间自主推进。跨 API + WebUI + HITL 弹框的长链路更容易中断或偏 UI 观感。我的经验是：**一个 subagent 一次只碰一个可验证的红绿边界**最稳；UI 交互更适合人机结对。

**规约不清导致偏离的具体案例：** 默认 workspace 已是 `examples/sandbox_repo`，但任务/提示若仍写「在 examples/sandbox_repo 下…」，模型会 `list_dir("examples/sandbox_repo")`，相对根再叠一层路径，工具失败或写错位置。根因不是模型「笨」，而是 SPEC/系统提示未强调「路径一律相对当前 workspace 根、禁止再加沙箱前缀」。后来用系统提示写明绝对路径约定，并在 `resolve_in_workspace` 做冗余前缀剥离，演示才稳定。这个案例让我确认：harness 的路径语义必须是代码契约，不能指望模型每次猜对。

## 5. 有效的 prompt / context 策略

三件最有效：

1. **系统提示写死 workspace 绝对路径 + 禁止再加沙箱前缀**——直接针对路径叠层。
2. **工具 schema 用相对路径约定**，与 Fence 解析一致，减少「参数看起来合法、实际逃逸/叠层」。
3. **WebUI 轨迹渲染**：`write_file` 大段 content 不要以转义 JSON 甩在时间线上，改为可折叠代码块——这不改变机制正确性，但极大影响「机制可演示性」；评审者看不到护栏事件，就等于治理故事讲不清。

另外，工具缺参（如 `write_file` 只有 content 无 path）若直接 KeyError 打成会话失败，模型无法自纠；改为返回明确错误字符串回灌后，循环才能继续——这也是 harness 层该兜住的工程，而不是怪 LLM。

## 6. 凭据与分发逼我想清什么

钥匙串迫使回答：key 存在哪、谁能读、状态接口为何只返回 `configured: bool`、Docker 里为何改用运行时环境变量注入并承认「进程环境可见」。分发则逼我写清「全新机器如何 `docker build/run` + 如何配 key」，而不是只在本机 venv 能跑。

坦白缺口：公网 Render URL 与镜像 registry 推送若未在截止前落成，就说明「能跑」≠「别人能打开」；课程清单要求可访问 WebUI，这是交付上必须补齐或明确降级说明的一项。CI 已有 `unit-test`（pytest），镜像构建在共享 Runner 上曾受 DinD 限制，改为手动/`allow_failure`——这也是「分发理想」撞上「学校 Runner 现实」后的工程取舍。

## 7. 若重做会改什么

- 一开始就把路径约定与 Windows shell UTF-8/GBK 写进 SPEC，避免演示翻车后再补丁。
- 更早强制「模块单测绿 ≠ 已接入 Loop」的验收项，避免 Memory 假绿。
- 至少对治理与 API 两条线走真实 worktree/PR，方便展示过程证据。
- 预留部署与 `REFLECTION` 时间，避免最后挤兑公网 URL。

## 8. 对 Superpowers 方法论的批判

它假设：规约可写清、task 可切细、评审可跟上、异种冷启动能代替同侪压力。在本项目里，前半基本成立——没有 brainstorming + PLAN，我很难把「治理深」落到可 mock 的状态机。后半在「个人 + 截止日期」下，两阶段评审与 PR 纪律容易被压缩；冷启动很有用，但仍替代不了真人挑刺产品叙事。

Superpowers 守住了 TDD 与计划骨架，但**不能自动保证**你选对主贡献，也**不能替你**判断 WebUI 是否真能讲清治理故事。工程师的价值仍在：决定做什么、机制落在代码还是提示词、以及演示失败时用工程手段修（路径归一化、编码、HITL 弹框、缺参回灌），而不是怪模型「不听话」。

---

### 交稿前自检

- 本人观点成文，字数约 1500–2500
- 文首注明 AI 辅助润色
- 保留「规约不清 → 路径叠层」具体案例
- 对 worktree/PR 偏离有诚实说明
- 不出现真实 API Key