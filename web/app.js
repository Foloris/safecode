let currentSession = null;
let pollTimer = null;
let lastEvents = [];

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

function eventTitle(ev) {
  const p = ev.payload || {};
  switch (ev.type) {
    case "action_proposed":
      return `action · ${p.tool || "?"} (${p.action_id || ""})`;
    case "guard_verdict":
      return `guard · ${p.kind || "?"}`;
    case "tool_result":
      return `tool · ${p.tool || "?"}`;
    case "hitl_wait":
      return `hitl wait · ${p.action_id || ""}`;
    case "hitl_decision":
      return `hitl · ${p.status || ""}`;
    case "done":
      return "done";
    case "error":
      return "error";
    default:
      return ev.type;
  }
}

function eventBody(ev) {
  const p = ev.payload || {};
  if (ev.type === "action_proposed") {
    return `<pre class="io">${escapeHtml(JSON.stringify(p.args || {}, null, 2))}</pre>`;
  }
  if (ev.type === "guard_verdict") {
    return `<div class="meta">${escapeHtml(p.reason || "")}</div>`;
  }
  if (ev.type === "tool_result") {
    return `<pre class="io">${escapeHtml(p.result || "")}</pre>`;
  }
  if (ev.type === "done") {
    return `<div class="meta">${escapeHtml(p.content || "")}</div>`;
  }
  if (ev.type === "error") {
    return `<pre class="io err">${escapeHtml(p.reason || "")}</pre>`;
  }
  return `<pre class="io">${escapeHtml(JSON.stringify(p, null, 2))}</pre>`;
}

function renderTrace(events, status) {
  const root = document.getElementById("trace");
  if (!events || !events.length) {
    root.className = "trace-empty";
    root.textContent = "暂无事件。";
    return;
  }
  root.className = "trace-root";
  const cards = events
    .map((ev, idx) => {
      const tone = eventTone(ev.type, ev.payload);
      const latest = idx === events.length - 1 ? " is-latest" : "";
      return `
        <article class="step-card status-${tone === "muted" ? "ok" : tone}${latest}">
          <div class="step-head">
            <span class="step-idx">#${idx + 1}</span>
            <span class="badge">${escapeHtml(ev.type)}</span>
            <span class="step-title">${escapeHtml(eventTitle(ev))}</span>
            <span class="pill ${tone === "muted" ? "" : tone}">${escapeHtml(tone)}</span>
          </div>
          <div class="step-body">${eventBody(ev)}</div>
        </article>`;
    })
    .join("");
  root.innerHTML = cards;

  if (status === "done") setPhase("完成", false);
  else if (status === "failed") setPhase("失败", false);
  else if (events.some((e) => e.type === "hitl_wait") && !events.some((e) => e.type === "hitl_decision")) {
    setPhase("等待 HITL", true);
  } else if (status === "running") setPhase("运行中", true);
  else setPhase(status || "运行中", true);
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
  if (!currentSession) return;
  const r = await fetch(`/api/sessions/${currentSession}/events`);
  if (!r.ok) {
    setPhase("session 失效", false);
    return;
  }
  const data = await r.json();
  lastEvents = data.events || [];
  renderTrace(lastEvents, data.status);
  if (data.status === "done" || data.status === "failed") {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = null;
  }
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
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollEvents, 800);
  pollEvents();
});

async function hitl(decision) {
  if (!currentSession) return;
  const action_id = document.getElementById("action-id").value.trim();
  if (!action_id) return;
  await fetch(`/api/sessions/${currentSession}/hitl/${encodeURIComponent(action_id)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
  pollEvents();
}

document.getElementById("hitl-approve").addEventListener("click", () => hitl("approve"));
document.getElementById("hitl-reject").addEventListener("click", () => hitl("reject"));

document.getElementById("new-task-btn").addEventListener("click", () => {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
  currentSession = null;
  document.getElementById("task").value = "";
  document.getElementById("session-id").textContent = "";
  document.getElementById("session-error").textContent = "";
  document.getElementById("action-id").value = "";
  document.getElementById("main-title").textContent = "新任务";
  document.getElementById("trace").className = "trace-empty";
  document.getElementById("trace").textContent =
    "填写任务后点击发送；Mock 会演示 list_dir，真实 LLM 会按模型调用工具。";
  setPhase("待命", false);
});

refreshCredStatus();
loadLlmDefaults();
