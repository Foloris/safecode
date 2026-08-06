# REFLECTION.md

> **学术规范提示：** 课程要求反思报告由学生本人撰写，禁止 AI 代写。下文是基于本仓库真实过程（`SPEC_PROCESS.md` / `AGENT_LOG.md` / 实现经历）整理的**辅助草稿**，请你用自己的话重写、删改、补充个人判断，并在文首保留「AI 辅助润色/提纲」标注。目标篇幅约 **1500–2500 字**。

---

## 1. 项目与我的角色

SafeCode Harness 是一门「用 Superpowers 再造一个 coding agent harness」的练习。我选的主贡献是**治理**：WorkspaceFence、Guardrail、HITL，而不是堆提示词。开发上我主要用 Cursor + Superpowers，冷启动用异种智能体验证 SPEC；自己同时当 PM、评审和最终责任人。

（请改写：你为何选 A 类、个人时间投入、和课程目标的关系。）

## 2. Superpowers 哪些技能有用，哪些偏形式

**发挥较大作用的：**

- **brainstorming**：逼我先定「本地安全 coding agent + 治理加深」，而不是泛泛做 Cursor 克隆。
- **writing-plans**：把 Fence / HITL / Loop 拆成可单测的 task，后面才能用 MockLLM 证明「机制是代码」。
- **test-driven-development**：对护栏尤其关键——先构造 `Action(command="rm -rf /")` 再断言 deny，离开真实 LLM 也能绿。
- **冷启动（§4.5）**：暴露了 PLAN 样例「先 resolve 再 is_symlink」在 Windows 上无效，以及 HITL API 签名不一致等问题。

**偏形式或摩擦大的：**

- 每个 task「两阶段评审 + 新鲜 subagent」在时间紧时容易被控制器直接 TDD 收尾替代，过程完整度与理想流程有落差。
- worktree / PR 纪律：实际多在 `main` 连续 commit，与「每模块一个 PR」不完全一致——这是我主动取舍速度的结果，应在答辩时说清，而不是假装做过。

（请改写：举你印象最深的一次 skill 触发对话。）

## 3. TDD：阻碍还是放大器？

对我而言更像**放大器**，尤其在治理与机制演示上：没有红绿约束，很容易写成「提示词提醒模型小心」。TDD 迫使拦截逻辑落在 `guardrail.classify` / `fence.check` 里。代价是前期冷启动与环境（PyPI 镜像、符号链接权限）会拖慢「第一笔绿」。

（请改写：写一次你自己改测试或推翻实现的例子。）

## 4. Subagent 能自主多久？Task 颗粒度

短 task（Guardrail、MockLLM、单一工具）subagent 较稳；跨 API + WebUI + HITL 弹框的长链路更容易中断或偏 UI。我的经验是：**一个 subagent 一次只碰一个可验证的红绿边界**最稳；UI 观感类改动更适合人机结对。

「规约不清导致偏离」的案例：早期若任务文案写「在 examples/sandbox_repo 下…」，而默认 workspace 已是该目录，模型会 `list_dir("examples/sandbox_repo")` 造成路径叠层。根因是 SPEC/提示未强调「路径相对 workspace 根」，后来用系统提示 + `resolve_in_workspace` 归一化补上。

## 5. Prompt / context 策略

有效做法：

1. 系统提示写明 workspace 绝对路径与「禁止再加沙箱前缀」。
2. 工具 schema 描述里写相对路径约定。
3. 事件轨迹给人类看时避免把 `write_file` 的整段 JSON 转义内容直接甩出，改为可折叠代码块——这不影响机制正确性，但极大影响「机制可演示性」。

## 6. 凭据与分发逼我想清什么

钥匙串强制回答：key 存在哪、谁能读、Docker 里为何改用运行时 env、状态接口为何只返回 `configured: bool`。分发则逼我写清「全新机器如何 `docker build/run` + 如何配 key」，而不是只在本机 venv 里能跑。公网 Render URL 与 registry push 仍是交付缺口，说明「能跑」≠「别人能拿到」。

## 7. 若重做会改什么

- 一开始就强制路径约定与 Windows shell 编码（UTF-8/GBK）进 SPEC，避免演示翻车。
- 更早把 FileMemory 注入主循环，而不是「有模块、未闭环」。
- 用真实 worktree/PR 至少覆盖治理与 API 两条线，方便展示过程证据。
- 预留部署与 `REFLECTION` 时间，避免最后挤兑。

## 8. 对 Superpowers 方法论的批判

它假设：规约可写清、task 可切细、评审可跟上、异种冷启动能代替同侪压力。在本项目里前半成立；后半在「个人 + 截止日期」下，评审与 PR 纪律容易被压缩。它守住了 TDD 与计划骨架，但**不能自动保证**你选对主贡献、也**不能替你**判断 WebUI 是否真能讲清治理故事。工程师的价值仍在：决定做什么、机制落在代码还是提示词、以及演示失败时如何用工程手段修（路径归一化、编码、HITL 弹框）而不是怪模型「不听话」。

---

### 交稿前自检

- [ ] 已用本人语气全文改写，字数约 1500–2500
- [ ] 文首注明是否使用 AI 辅助润色
- [ ] 至少一处「规约不清 → 偏离」的具体案例保留你的原话细节
- [ ] 对 worktree/PR 偏离有诚实说明
- [ ] 不出现真实 API Key
