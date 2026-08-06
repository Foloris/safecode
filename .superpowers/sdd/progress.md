# Subagent-Driven Development — Progress Ledger

Branch: `main`  
Plan: `PLAN.md`  
Started: 2026-08-05

## Complete

- Task 1–3,5: cold-start baseline `2d39634`
- Task 4: `afca3b7` Guardrail
- Task 6: `7ef8f2a` MockLLM
- Task 7: `2c85736` Tools
- Task 8: `fa51f71` TestFeedback
- Task 9: `903c834` AgentLoop
- Task 10: `16b06c4` Mechanism demos
- Task 11: `1dd1c39` FileMemory (+ 2026-08-06 loop injection)
- Task 12: `f2154c3` KeyringCredentials
- Task 13: `f641416` DeclarativeConfig
- Task 14: `2453834` OpenAICompatLLM
- Task 15: FastAPI control plane `f0f222e`
- Task 16: CLI entrypoints `a0140d7`
- Task 17: demo WebUI `55008f3` (+ later HITL/trace UX)
- Task 18: sandbox workspace `769a3cf`
- Task 19: Docker + GitLab CI `20eecd5`
- Task 20: README + AGENT_LOG `2ed1d34`

## Still open (course delivery)

- Push to NJU Git + CI `unit-test` pass evidence
- Public WebUI URL (Render / equivalent)
- Student rewrite of `REFLECTION.md` (AI draft at `REFLECTION.md` — must rewrite in own words)

## Latest local commits

- `d7174ea` polish: HITL / live trace / UTF-8 / path / PLAN / REFLECTION draft
- `11ffb3f` fix: FileMemory injection + `tools.paths`

## Minor findings

- FastAPI TestClient StarletteDeprecationWarning
- No git worktree/PR workflow on this branch (documented in AGENT_LOG / REFLECTION)
