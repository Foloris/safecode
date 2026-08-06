# AGENT_LOG

按时间顺序记录关键实现节点。每条建议包含：时间戳、task 编号、触发的 Superpowers 技能、关键配置、commit、人工干预、教训。

| 时间 | Task | 技能 / 方式 | Commit | 备注 |
|------|------|-------------|--------|------|
| 2026-08-05 | 1–3,5 | 冷启动（异种智能体 / 过程记录为 Claude Code） | `2d39634` | Q1–Q6 澄清后 Fence/HITL 绿 |
| 2026-08-05 | 4 | Subagent-Driven | `afca3b7` | Guardrail |
| 2026-08-05 | 6 | Subagent-Driven | `7ef8f2a` | MockLLM |
| 2026-08-05 | 7 | Subagent-Driven | `2c85736` | Tools |
| 2026-08-05 | 8 | Subagent-Driven | `fa51f71` | TestFeedback |
| 2026-08-05 | 9 | Subagent-Driven | `903c834` | AgentLoop |
| 2026-08-05 | 10 | 控制器收尾提交 | `16b06c4` | 机制演示 3/3 |
| 2026-08-05 | 11–14 | 控制器连续实现 | `1dd1c39`…`2453834` | Memory/Cred/Config/OpenAI |
| 2026-08-05 | 15–20 | 控制器连续实现 | `f0f222e`…`2ed1d34` | API/CLI/WebUI/Sandbox/Docker/Docs |
| 2026-08-05 | UI | 人工 + Agent | `0fa840f`…`ea94367` | Mock/真实切换、模型覆盖、纸质青绿风格 |
| 2026-08-06 | UI/治理体验 | Cursor Agent | `d7174ea` (+ follow-up) | HITL Accept/Deny 弹框；轨迹增量逐步展示；Windows shell UTF-8；路径叠层归一化；FileMemory 注入主循环；PLAN 勾选；REFLECTION 草稿 |

## 流程偏离（须在 REFLECTION 展开）

- 多数实现落在 `main` 连续 commit，未严格按「每 worktree 一 PR」执行；原因：个人项目节奏与冷启动后控制器收尾。
- Task 11 曾「有 FileMemory 模块未接入 loop」，2026-08-06 补注入 recent N + done 摘要落盘。

## 教训

- PLAN 样例中 `resolve()` 后再 `is_symlink()` 无效；冷启动暴露后已修订。
- 国内环境需写明 Python / PyPI 镜像，否则冷启动易卡在装依赖。
- Subagent 长任务易被中断时，控制器可按 PLAN 直接 TDD 推进并保持 commit 粒度。
- 默认 workspace 已是沙箱时，任务文案勿再写 `examples/sandbox_repo/...`，否则模型易路径叠层。
- Windows 下 `subprocess text=True` 默认 GBK，UTF-8 程序输出会丢；需显式多编码解码。
