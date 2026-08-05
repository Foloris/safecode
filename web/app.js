let currentSession = null;
let pollTimer = null;

async function refreshCredStatus() {
  const r = await fetch("/api/credentials/status");
  const data = await r.json();
  document.getElementById("cred-status").textContent =
    "状态：" + (data.configured ? "已配置" : "未配置");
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
  const r = await fetch("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task, workspace, use_real_llm }),
  });
  const data = await r.json();
  if (!r.ok) {
    errEl.textContent = data.detail || JSON.stringify(data);
    return;
  }
  currentSession = data.id;
  document.getElementById("session-id").textContent =
    "session: " + currentSession + " · LLM: " + (data.llm_mode || "?");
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
