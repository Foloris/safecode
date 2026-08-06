let currentSession = null;
let pollTimer = null;
let lastEvents = [];
let pendingHitl = null;
let hitlBusy = false;
let renderedCount = 0;
let revealQueue = [];
let revealing = false;
let pollInFlight = false;
let sessionStatus = null;

const POLL_MS = 300;
const STEP_REVEAL_MS = 220;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function resetTraceState() {
  renderedCount = 0;
  revealQueue = [];
  revealing = false;
  lastEvents = [];
  sessionStatus = null;
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function setPhase(text, busy) {
  const el = document.getElementById("live-phase");
  el.textContent = text;
  el.classList.toggle("is-busy", !!busy);
}

async function refreshCredStatus() {
  const r = await fetch("/api/credentials/status");
  const data = await r.json();
  const text = data.configured ? "凭据已配置" : "未配置 API Key";
  document.getElementById("cred-status").textContent = text;
  document.getElementById("cred-status-main").textContent = "状态：" + text;
}

async function loadLlmDefaults() {
  const r = await fetch("/api/llm/defaults");
  const data = await r.json();
  const modelEl = document.getElementById("llm-model");
  const baseEl = document.getElementById("llm-base-url");
  if (!modelEl.value) modelEl.value = data.model || "";
  if (!baseEl.value) baseEl.value = data.base_url || "";
}

function eventTone(type, payload) {
  if (type === "error") return "bad";
  if (type === "done") return "ok";
  if (type === "hitl_wait") return "warn";
  if (type === "guard_verdict") {
    const k = (payload && payload.kind) || "";
    if (k === "deny") return "bad";
    if (k === "ask") return "warn";
    return "ok";
  }
  if (type === "hitl_decision") {
    const s = (payload && payload.status) || "";
    if (s === "approved") return "ok";
    if (s === "rejected" || s === "timeout") return "bad";
  }
  return "muted";
}

function shortId(id) {
  const s = String(id || "");
  if (s.length <= 14) return s;
  return s.slice(0, 8) + "…" + s.slice(-4);
}

function lineCount(text) {
  if (!text) return 0;
  return String(text).split("\n").length;
}

function codeBlock(label, content, opts) {
  const o = opts || {};
  const text = String(content ?? "");
  const lines = lineCount(text);
  const shouldOpen = Object.prototype.hasOwnProperty.call(o, "open")
    ? !!o.open
    : lines <= 18;
  const open = shouldOpen ? " open" : "";
  const err = o.err ? " err" : "";
  const lang = o.lang ? ` data-lang="${escapeHtml(o.lang)}"` : "";
  return `
    <details class="code-fold"${open}>
      <summary>
        <span class="code-label">${escapeHtml(label)}</span>
        <span class="code-meta">${lines} 行 · 点击展开</span>
      </summary>
      <pre class="io code${err}"${lang}>${escapeHtml(text)}</pre>
    </details>`;
}

function shellBlock(command) {
  return `<pre class="io shell"><span class="prompt">$</span> ${escapeHtml(command)}</pre>`;
}

function pathChip(path) {
  return `<span class="path-chip">${escapeHtml(path)}</span>`;
}

function renderArgs(tool, args) {
  const a = args || {};
  if (tool === "write_file" && typeof a.path === "string") {
    return `
      <div class="arg-row">写入 ${pathChip(a.path)}</div>
      ${codeBlock(a.path, a.content || "", { open: false, lang: "c" })}`;
  }
  if ((tool === "read_file" || tool === "list_dir") && typeof a.path === "string") {
    return `<div class="arg-row">路径 ${pathChip(a.path)}</div>`;
  }
  if ((tool === "run_shell" || tool === "shell") && typeof a.command === "string") {
    return shellBlock(a.command);
  }
  if (tool === "run_tests") {
    return `<div class="arg-row meta">运行测试</div>`;
  }
  const keys = Object.keys(a);
  if (keys.length === 1 && typeof a[keys[0]] === "string" && !a[keys[0]].includes("\n")) {
    return `<div class="arg-row">${escapeHtml(keys[0])} ${pathChip(a[keys[0]])}</div>`;
  }
  return `<pre class="io">${escapeHtml(JSON.stringify(a, null, 2))}</pre>`;
}

function renderToolResult(tool, result) {
  const text = String(result ?? "");
  if (tool === "write_file") {
    return `<div class="result-ok">${escapeHtml(text || "已写入")}</div>`;
  }
  if (tool === "read_file") {
    return codeBlock("文件内容", text, { open: false });
  }
  if (tool === "list_dir") {
    const items = text.split("\n").filter(Boolean);
    return `<ul class="dir-list">${items
      .map((x) => `<li>${escapeHtml(x)}</li>`)
      .join("")}</ul>`;
  }
  if (tool === "run_shell" || tool === "shell") {
    const onlyExit = /^exit_code:\s*\d+\s*$/.test(text.trim());
    if (onlyExit) {
      return `<div class="meta">${escapeHtml(text.trim())}（无 stdout）</div>`;
    }
    const isErr = /\n?exit_code:\s*(?!0\b)\d+/.test(text) || text.startsWith("stderr:");
    return codeBlock("命令输出", text, { open: true, err: isErr && !text.includes("exit_code: 0") });
  }
  if (lineCount(text) > 12) return codeBlock("结果", text, { open: false });
  return `<pre class="io">${escapeHtml(text)}</pre>`;
}

function eventBadge(ev) {
  const p = ev.payload || {};
  switch (ev.type) {
    case "action_proposed":
      return p.tool || "action";
    case "guard_verdict":
      return p.kind || "guard";
    case "tool_result":
      return "result";
    case "hitl_wait":
      return "ask";
    case "hitl_decision":
      return p.status || "hitl";
    default:
      return ev.type;
  }
}

function eventTitle(ev) {
  const p = ev.payload || {};
  switch (ev.type) {
    case "action_proposed": {
      const tool = p.tool || "?";
      const args = p.args || {};
      if (tool === "write_file" && args.path) return `写入 ${args.path}`;
      if (tool === "read_file" && args.path) return `读取 ${args.path}`;
      if (tool === "list_dir") return `列出 ${args.path || "."}`;
      if (tool === "run_shell" || tool === "shell") {
        const cmd = String(args.command || "");
        return cmd.length > 48 ? `执行 ${cmd.slice(0, 48)}…` : `执行 ${cmd || "shell"}`;
      }
      return `调用 ${tool}`;
    }
    case "guard_verdict":
      return p.reason || `护栏 · ${p.kind || "?"}`;
    case "tool_result":
      if (p.tool === "write_file") return String(p.result || "写入完成");
      if (p.tool === "run_shell" || p.tool === "shell") return "命令完成";
      return `${p.tool || "tool"} 结果`;
    case "hitl_wait":
      return `等待批准 · ${shortId(p.action_id)}`;
    case "hitl_decision":
      return `HITL · ${p.status || ""}`;
    case "done":
      return "任务完成";
    case "error":
      return "出错";
    default:
      return ev.type;
  }
}

function eventBody(ev) {
  const p = ev.payload || {};
  if (ev.type === "action_proposed") {
    return renderArgs(p.tool, p.args);
  }
  if (ev.type === "guard_verdict") {
    return `<div class="meta">${escapeHtml(p.reason || "")}</div>`;
  }
  if (ev.type === "tool_result") {
    return renderToolResult(p.tool, p.result);
  }
  if (ev.type === "hitl_wait") {
    return renderArgs(p.tool, p.args);
  }
  if (ev.type === "done") {
    return `<div class="done-msg">${escapeHtml(p.content || "")}</div>`;
  }
  if (ev.type === "error") {
    return `<pre class="io err">${escapeHtml(p.reason || "")}</pre>`;
  }
  return `<pre class="io">${escapeHtml(JSON.stringify(p, null, 2))}</pre>`;
}

function formatCommand(tool, args) {
  const a = args || {};
  if (tool === "write_file" && typeof a.path === "string") {
    const preview = String(a.content || "").slice(0, 400);
    const more = String(a.content || "").length > 400 ? "\n…" : "";
    return `${a.path}\n\n${preview}${more}`;
  }
  if (tool === "shell" || tool === "run_shell") {
    if (typeof a.command === "string") return a.command;
  }
  if (typeof a.command === "string") return a.command;
  if (typeof a.path === "string" && Object.keys(a).length === 1) return a.path;
  return JSON.stringify(a, null, 2);
}

function findPendingHitl(events) {
  const decided = new Set();
  for (const ev of events || []) {
    if (ev.type === "hitl_decision" && ev.payload && ev.payload.action_id) {
      decided.add(ev.payload.action_id);
    }
  }
  for (let i = (events || []).length - 1; i >= 0; i -= 1) {
    const ev = events[i];
    if (ev.type !== "hitl_wait" || !ev.payload || !ev.payload.action_id) continue;
    if (decided.has(ev.payload.action_id)) continue;
    const actionId = ev.payload.action_id;
    let reason = "";
    for (let j = i - 1; j >= 0; j -= 1) {
      const g = events[j];
      if (
        g.type === "guard_verdict" &&
        g.payload &&
        g.payload.action_id === actionId &&
        g.payload.kind === "ask"
      ) {
        reason = g.payload.reason || "";
        break;
      }
    }
    return {
      action_id: actionId,
      tool: ev.payload.tool || "tool",
      args: ev.payload.args || {},
      reason,
    };
  }
  return null;
}

function showHitlDialog(req) {
  pendingHitl = req;
  document.getElementById("hitl-tool").textContent = req.tool || "tool";
  document.getElementById("hitl-action-id").textContent = req.action_id || "";
  document.getElementById("hitl-command").textContent = formatCommand(
    req.tool,
    req.args
  );
  document.getElementById("hitl-reason").textContent =
    req.reason || "护栏要求人工确认后再执行。";
  document.getElementById("hitl-overlay").hidden = false;
  document.getElementById("hitl-approve").disabled = false;
  document.getElementById("hitl-reject").disabled = false;
}

function hideHitlDialog() {
  pendingHitl = null;
  hitlBusy = false;
  document.getElementById("hitl-overlay").hidden = true;
}

function syncHitlDialog(events) {
  const pending = findPendingHitl(events);
  if (!pending) {
    if (!hitlBusy) hideHitlDialog();
    return;
  }
  if (
    !pendingHitl ||
    pendingHitl.action_id !== pending.action_id ||
    document.getElementById("hitl-overlay").hidden
  ) {
    showHitlDialog(pending);
  }
}

function updatePhaseFromState(events, status) {
  if (status === "done") setPhase("完成", false);
  else if (status === "failed") setPhase("失败", false);
  else if (findPendingHitl(events)) setPhase("等待 HITL", true);
  else if (status === "running") setPhase("运行中", true);
  else setPhase(status || "运行中", true);
}

function buildStepCard(ev, idx, isLatest) {
  const tone = eventTone(ev.type, ev.payload);
  const latest = isLatest ? " is-latest" : "";
  return `
    <article class="step-card status-${tone === "muted" ? "ok" : tone}${latest}" data-idx="${idx}">
      <div class="step-head">
        <span class="step-idx">#${idx + 1}</span>
        <span class="badge">${escapeHtml(eventBadge(ev))}</span>
        <span class="step-title">${escapeHtml(eventTitle(ev))}</span>
        <span class="pill ${tone === "muted" ? "" : tone}">${escapeHtml(tone)}</span>
      </div>
      <div class="step-body">${eventBody(ev)}</div>
    </article>`;
}

function ensureTraceRoot() {
  const root = document.getElementById("trace");
  if (!root.classList.contains("trace-root")) {
    root.className = "trace-root";
    root.innerHTML = "";
  }
  return root;
}

function appendStepCard(ev, idx) {
  const root = ensureTraceRoot();
  root.querySelectorAll(".step-card.is-latest").forEach((el) => {
    el.classList.remove("is-latest");
  });
  const wrap = document.createElement("div");
  wrap.innerHTML = buildStepCard(ev, idx, true).trim();
  const card = wrap.firstElementChild;
  root.appendChild(card);
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function drainRevealQueue() {
  if (revealing) return;
  revealing = true;
  try {
    while (revealQueue.length) {
      const item = revealQueue.shift();
      appendStepCard(item.ev, item.idx);
      const visible = lastEvents.slice(0, item.idx + 1);
      syncHitlDialog(visible);
      updatePhaseFromState(visible, sessionStatus);
      if (revealQueue.length) await sleep(STEP_REVEAL_MS);
    }
    syncHitlDialog(lastEvents);
    updatePhaseFromState(lastEvents, sessionStatus);
  } finally {
    revealing = false;
  }
}

function applyEvents(events, status) {
  sessionStatus = status;
  lastEvents = events || [];
  const root = document.getElementById("trace");

  if (!lastEvents.length) {
    if (renderedCount === 0) {
      root.className = "trace-empty";
      root.textContent = status === "running" ? "等待第一步…" : "暂无事件。";
    }
    updatePhaseFromState(lastEvents, status);
    syncHitlDialog([]);
    return;
  }

  if (renderedCount > lastEvents.length) {
    // session replaced / unexpected shrink — full rebuild
    resetTraceState();
    lastEvents = events || [];
    sessionStatus = status;
    root.className = "trace-root";
    root.innerHTML = "";
  }

  for (let i = renderedCount; i < lastEvents.length; i += 1) {
    revealQueue.push({ ev: lastEvents[i], idx: i });
  }
  renderedCount = lastEvents.length;
  drainRevealQueue();
}

document.getElementById("cred-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const api_key = document.getElementById("api-key").value;
  await fetch("/api/credentials", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key }),
  });
  document.getElementById("api-key").value = "";
  refreshCredStatus();
});

document.getElementById("cred-clear").addEventListener("click", async () => {
  await fetch("/api/credentials", { method: "DELETE" });
  refreshCredStatus();
});

async function pollEvents() {
  if (!currentSession || pollInFlight) return;
  pollInFlight = true;
  try {
    const r = await fetch(`/api/sessions/${currentSession}/events`);
    if (!r.ok) {
      setPhase("session 失效", false);
      hideHitlDialog();
      if (pollTimer) clearInterval(pollTimer);
      pollTimer = null;
      return;
    }
    const data = await r.json();
    applyEvents(data.events || [], data.status);
    if (data.status === "done" || data.status === "failed") {
      if (pollTimer) clearInterval(pollTimer);
      pollTimer = null;
    }
  } finally {
    pollInFlight = false;
  }
}

function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollEvents, POLL_MS);
  pollEvents();
}

document.getElementById("task-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("session-error");
  errEl.textContent = "";
  const task = document.getElementById("task").value.trim();
  if (!task) {
    errEl.textContent = "请先填写任务";
    return;
  }
  document.getElementById("main-title").textContent =
    task.length > 28 ? task.slice(0, 28) + "…" : task;
  const workspace = document.getElementById("workspace").value || null;
  const use_real_llm = document.getElementById("use-real-llm").checked;
  const model = document.getElementById("llm-model").value.trim() || null;
  const base_url = document.getElementById("llm-base-url").value.trim() || null;
  hideHitlDialog();
  resetTraceState();
  setPhase("启动中", true);
  const r = await fetch("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task, workspace, use_real_llm, model, base_url }),
  });
  const data = await r.json();
  if (!r.ok) {
    errEl.textContent = data.detail || JSON.stringify(data);
    setPhase("启动失败", false);
    return;
  }
  currentSession = data.id;
  const bits = [
    "session: " + currentSession,
    "LLM: " + (data.llm_mode || "?"),
  ];
  if (data.model) bits.push("model: " + data.model);
  document.getElementById("session-id").textContent = bits.join(" · ");
  document.getElementById("trace").className = "trace-empty";
  document.getElementById("trace").textContent = "会话已创建，等待事件…";
  startPolling();
});

async function hitl(decision) {
  if (!currentSession || !pendingHitl || hitlBusy) return;
  const action_id = pendingHitl.action_id;
  hitlBusy = true;
  document.getElementById("hitl-approve").disabled = true;
  document.getElementById("hitl-reject").disabled = true;
  try {
    await fetch(`/api/sessions/${currentSession}/hitl/${encodeURIComponent(action_id)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
  } finally {
    hitlBusy = false;
    hideHitlDialog();
    pollEvents();
  }
}

document.getElementById("hitl-approve").addEventListener("click", () => hitl("approve"));
document.getElementById("hitl-reject").addEventListener("click", () => hitl("reject"));

document.addEventListener("keydown", (e) => {
  if (document.getElementById("hitl-overlay").hidden) return;
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    hitl("approve");
  } else if (e.key === "Escape") {
    e.preventDefault();
    hitl("reject");
  }
});

document.getElementById("new-task-btn").addEventListener("click", () => {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
  currentSession = null;
  hideHitlDialog();
  resetTraceState();
  document.getElementById("task").value = "";
  document.getElementById("session-id").textContent = "";
  document.getElementById("session-error").textContent = "";
  document.getElementById("main-title").textContent = "新任务";
  document.getElementById("trace").className = "trace-empty";
  document.getElementById("trace").textContent =
    "填写任务后点击发送；Mock 会演示 list_dir，真实 LLM 会按模型调用工具。";
  setPhase("待命", false);
});

refreshCredStatus();
loadLlmDefaults();
