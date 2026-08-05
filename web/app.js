let currentSession = null;
let pollTimer = null;

async function refreshCredStatus() {
  const r = await fetch("/api/credentials/status");
  const data = await r.json();
  document.getElementById("cred-status").textContent =
    "状态：" + (data.configured ? "已配置" : "未配置");
}

async function loadLlmDefaults() {
  const r = await fetch("/api/llm/defaults");
  const data = await r.json();
  const modelEl = document.getElementById("llm-model");
  const baseEl = document.getElementById("llm-base-url");
  if (!modelEl.value) modelEl.value = data.model || "";
  if (!baseEl.value) baseEl.value = data.base_url || "";
  modelEl.placeholder = "模型名（默认 " + (data.model || "") + "）";
  baseEl.placeholder = "Base URL（默认 " + (data.base_url || "") + "）";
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
  const data = await r.json();
  document.getElementById("events").textContent = JSON.stringify(data.events, null, 2);
}

document.getElementById("task-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("session-error");
  errEl.textContent = "";
  const task = document.getElementById("task").value;
  const workspace = document.getElementById("workspace").value || null;
  const use_real_llm = document.getElementById("use-real-llm").checked;
  const model = document.getElementById("llm-model").value.trim() || null;
  const base_url = document.getElementById("llm-base-url").value.trim() || null;
  const r = await fetch("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task, workspace, use_real_llm, model, base_url }),
  });
  const data = await r.json();
  if (!r.ok) {
    errEl.textContent = data.detail || JSON.stringify(data);
    return;
  }
  currentSession = data.id;
  const bits = [
    "session: " + currentSession,
    "LLM: " + (data.llm_mode || "?"),
  ];
  if (data.model) bits.push("model: " + data.model);
  document.getElementById("session-id").textContent = bits.join(" · ");
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollEvents, 800);
  pollEvents();
});

async function hitl(decision) {
  if (!currentSession) return;
  const action_id = document.getElementById("action-id").value;
  await fetch(`/api/sessions/${currentSession}/hitl/${action_id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
  pollEvents();
}

document.getElementById("hitl-approve").addEventListener("click", () => hitl("approve"));
document.getElementById("hitl-reject").addEventListener("click", () => hitl("reject"));

refreshCredStatus();
loadLlmDefaults();
