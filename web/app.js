let currentSession = null;
let pollTimer = null;
let eventSource = null;
let lastEvents = [];
let pendingHitl = null;
let hitlBusy = false;
let renderedCount = 0;
let pollInFlight = false;
let sessionStatus = null;
let sessionCatalog = [];
let sessionListTimer = null;
let revealQueue = [];
let revealing = false;
let activeTocTurn = null;
let authToken = localStorage.getItem("safecode_token") || "";
let authUsername = localStorage.getItem("safecode_username") || "demo";

const POLL_MS = 200;
const STEP_REVEAL_MS = 260;
const HISTORY_REVEAL_MS = 140;
const PREVIEW_LINES = 6;
let blockSeq = 0;
let wsPath = ".";
let wsParent = null;
let serverConfig = null;
const WORKSPACE_LS_KEY = "safecode_workspace";
const SIDEBAR_LS_KEY = "safecode_sidebar_collapsed";
const OPS_CONSOLE_LS_KEY = "safecode_ops_console_open";
let opsFilter = "all";
let attachedFiles = [];
let attachPath = ".";
let attachParent = null;
let revealScroll = true;
let historyReplayToken = 0;
let pendingRegenTurn = null;
let toolsSheetMode = null;

function nextBlockId(prefix) {
  blockSeq += 1;
  return `${prefix}-${blockSeq}`;
}

function attrEscape(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;");
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function setAuthSession(token, username) {
  authToken = token || "";
  authUsername = username || "demo";
  if (authToken) {
    localStorage.setItem("safecode_token", authToken);
    localStorage.setItem("safecode_username", authUsername);
  } else {
    localStorage.removeItem("safecode_token");
    localStorage.removeItem("safecode_username");
  }
}

function enterAppShell() {
  document.body.classList.remove("auth-pending");
  const gate = document.getElementById("auth-gate");
  if (gate) gate.hidden = true;
  const shell = document.getElementById("app-shell");
  if (shell) {
    shell.hidden = false;
    shell.classList.remove("is-locked");
  }
  const account = document.getElementById("account-label");
  if (account && !serverConfig) account.textContent = "演示模式";
}

function activeWorkspace() {
  const input = document.getElementById("workspace");
  const raw = input && input.value.trim();
  if (raw) return raw;
  return serverConfig && serverConfig.workspace ? serverConfig.workspace : null;
}

function persistWorkspace(path) {
  const text = String(path || "").trim();
  if (text) localStorage.setItem(WORKSPACE_LS_KEY, text);
  else localStorage.removeItem(WORKSPACE_LS_KEY);
}

function renderWorkspaceUi() {
  const hint = document.getElementById("workspace-hint");
  const rootsEl = document.getElementById("workspace-roots");
  const input = document.getElementById("workspace");
  const applyBtn = document.getElementById("workspace-apply");
  if (!serverConfig) return;
  const editable = !!serverConfig.workspace_editable;
  if (input) {
    input.readOnly = !editable;
    input.placeholder = editable
      ? "例如 C:\\Users\\你\\project（服务器本机路径）"
      : serverConfig.workspace || "演示沙箱";
  }
  if (applyBtn) applyBtn.hidden = !editable;
  if (hint) {
    hint.textContent = editable
      ? "本地模式：填写服务器能访问的本机目录，点「应用」后可在右侧浏览与操作文件。"
      : "演示模式：只能访问服务器沙箱，无法读取你电脑上的本地文件。要操作本机项目请在本机运行 safecode serve。";
  }
  if (rootsEl) {
    const roots = serverConfig.suggested_roots || [];
    if (!editable || !roots.length) {
      rootsEl.hidden = true;
      rootsEl.innerHTML = "";
      return;
    }
    rootsEl.hidden = false;
    rootsEl.innerHTML = roots
      .map(
        (r) =>
          `<button type="button" class="workspace-root-chip" data-path="${attrEscape(
            r.path
          )}">${escapeHtml(r.label)}</button>`
      )
      .join("");
  }
  const account = document.getElementById("account-label");
  if (account) {
    account.textContent = serverConfig.mode === "local" ? "本地模式" : "演示模式";
  }
}

async function loadServerConfig() {
  try {
    const r = await apiFetch("/api/config");
    if (!r.ok) return;
    serverConfig = await r.json();
    const input = document.getElementById("workspace");
    const saved = localStorage.getItem(WORKSPACE_LS_KEY);
    const initial =
      (serverConfig.workspace_editable && saved) ||
      serverConfig.workspace ||
      "";
    if (input && initial) input.value = initial;
    renderWorkspaceUi();
  } catch (err) {
    console.error("loadServerConfig failed:", err);
  }
}

async function applyWorkspace() {
  const path = activeWorkspace();
  if (!path) return;
  persistWorkspace(path);
  wsPath = ".";
  wsParent = null;
  if (toolsSheetMode !== "files" && toolsSheetMode !== "term") return;
  if (toolsSheetMode === "files") {
    await refreshWorkspace(".");
    return;
  }
  const rootLabel = document.getElementById("ws-root-label");
  try {
    const r = await apiFetch(`/api/workspace?${workspaceQuery({})}`);
    const data = await r.json();
    if (rootLabel && r.ok) rootLabel.textContent = data.root || "";
  } catch (_) {
    /* ignore */
  }
}

async function apiFetch(url, options = {}) {
  const opts = { ...options };
  const headers = new Headers(opts.headers || {});
  if (authToken) headers.set("Authorization", `Bearer ${authToken}`);
  if (opts.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  opts.headers = headers;
  return fetch(url, opts);
}

async function refreshCredStatus() {
  const statusEl = document.getElementById("cred-status");
  const mainEl = document.getElementById("cred-status-main");
  try {
    const r = await apiFetch("/api/credentials/status");
    if (!r.ok) {
      const msg = "未配置 API Key";
      if (statusEl) statusEl.textContent = msg;
      if (mainEl) mainEl.textContent = "状态：" + msg;
      return;
    }
    const data = await r.json();
    const text = data.configured ? "凭据已配置" : "未配置 API Key";
    if (statusEl) statusEl.textContent = text;
    if (mainEl) mainEl.textContent = "状态：" + text;
  } catch (err) {
    const msg = "未配置 API Key";
    if (statusEl) statusEl.textContent = msg;
    if (mainEl) mainEl.textContent = "状态：" + msg;
    console.error("refreshCredStatus failed:", err);
  }
}

function resetTraceState() {
  renderedCount = 0;
  lastEvents = [];
  lastDisplaySteps = [];
  sessionStatus = null;
  revealQueue = [];
  revealing = false;
  activeTocTurn = null;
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

async function loadLlmDefaults() {
  try {
    const r = await apiFetch("/api/llm/defaults");
    if (!r.ok) return;
    const data = await r.json();
    const modelEl = document.getElementById("llm-model");
    const baseEl = document.getElementById("llm-base-url");
    if (!modelEl.value) modelEl.value = data.model || "";
    if (!baseEl.value) baseEl.value = data.base_url || "";
  } catch (err) {
    console.error("loadLlmDefaults failed:", err);
  }
}

function eventTone(type, payload) {
  if (type === "error") return "bad";
  if (type === "done") return "ok";
  if (type === "cancelled") return "warn";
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
  const preview = o.previewLines ?? PREVIEW_LINES;
  const shouldOpen = Object.prototype.hasOwnProperty.call(o, "open")
    ? !!o.open
    : lines <= preview;
  const open = shouldOpen ? " open" : "";
  const err = o.err ? " err" : "";
  const lang = o.lang ? ` data-lang="${escapeHtml(o.lang)}"` : "";
  const id = nextBlockId("code");
  const foldClass = lines > preview ? " is-foldable" : "";
  return `
    <details class="code-fold${foldClass}"${open}>
      <summary>
        <span class="code-label">${escapeHtml(label)}</span>
        <span class="code-meta">${lines} 行${lines > preview ? " · 点击展开" : ""}</span>
        <button type="button" class="copy-btn" data-copy-target="${id}" data-copy-text="${attrEscape(text)}">复制</button>
      </summary>
      <pre class="io code${err}" id="${id}"${lang}>${escapeHtml(text)}</pre>
    </details>`;
}

function shellBlock(command) {
  const cmd = String(command ?? "");
  const id = nextBlockId("shell");
  return `
    <div class="copy-block shell-block">
      <div class="copy-block-bar">
        <span class="shell-label">命令</span>
        <button type="button" class="copy-btn" data-copy-text="${attrEscape(cmd)}">复制</button>
      </div>
      <pre class="io shell" id="${id}"><span class="prompt">$</span> ${escapeHtml(cmd)}</pre>
    </div>`;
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
    const exitMatch = text.match(/exit_code:\s*(\d+)/);
    const exitCode = exitMatch ? Number(exitMatch[1]) : 0;
    const failed = exitCode !== 0;
    return codeBlock(failed ? "命令输出（失败）" : "命令输出", text, {
      open: failed,
      err: failed,
      previewLines: PREVIEW_LINES,
    });
  }
  if (lineCount(text) > PREVIEW_LINES) {
    return codeBlock("结果", text, { open: false, previewLines: PREVIEW_LINES });
  }
  const id = nextBlockId("io");
  return `
    <div class="copy-block">
      <div class="copy-block-bar">
        <button type="button" class="copy-btn" data-copy-target="${id}" data-copy-text="${attrEscape(text)}">复制</button>
      </div>
      <pre class="io" id="${id}">${escapeHtml(text)}</pre>
    </div>`;
}

function normalizeProse(text) {
  return String(text ?? "")
    .replace(/\r\n/g, "\n")
    .replace(/\u00a0/g, " ")
    .replace(/[\u200b\u200c\u200d\ufeff]/g, "")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function renderInlineMarkdown(escapedHtml) {
  const slots = [];
  let s = String(escapedHtml ?? "").replace(/`([^`\n]+)`/g, (_, code) => {
    const i = slots.length;
    slots.push(`<code class="md-code">${code}</code>`);
    return `\u0000${i}\u0000`;
  });
  // Strip empty bold markers like ** **
  s = s.replace(/\*\*\s*\*\*/g, "");
  s = s.replace(/\*\*\s*([^*]+?)\s*\*\*/g, "<strong>$1</strong>");
  s = s.replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>");
  s = s.replace(/\u0000(\d+)\u0000/g, (_, i) => slots[Number(i)] || "");
  return s;
}

function isTableSeparator(line) {
  const t = String(line || "").trim();
  if (!/^\|/.test(t)) return false;
  // |---|:---| or | --- | --- |
  const body = t.replace(/^\|/, "").replace(/\|$/, "");
  const cells = body.split("|").map((c) => c.trim());
  if (!cells.length) return false;
  return cells.every((c) => /^:?-{3,}:?$/.test(c));
}

function isTableRow(line) {
  const t = String(line || "").trim();
  return t.startsWith("|") && t.includes("|", 1);
}

function splitTableCells(line) {
  let t = String(line || "").trim();
  if (t.startsWith("|")) t = t.slice(1);
  if (t.endsWith("|")) t = t.slice(0, -1);
  return t.split("|").map((c) => c.trim());
}

function renderMarkdownTable(rows) {
  if (!rows.length) return "";
  const head = rows[0];
  const body = rows.slice(1);
  const th = head
    .map((c) => `<th>${renderInlineMarkdown(escapeHtml(c))}</th>`)
    .join("");
  const trs = body
    .map((row) => {
      const tds = row
        .map((c) => `<td>${renderInlineMarkdown(escapeHtml(c))}</td>`)
        .join("");
      return `<tr>${tds}</tr>`;
    })
    .join("");
  return `<div class="md-table-wrap"><table class="md-table"><thead><tr>${th}</tr></thead><tbody>${trs}</tbody></table></div>`;
}

function renderProseMarkdown(text) {
  const raw = normalizeProse(text);
  if (!raw) return "";
  const lines = raw.split("\n");
  const html = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (/^```/.test(trimmed)) {
      const lang = trimmed.replace(/^```/, "").trim();
      i += 1;
      const codeLines = [];
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1; // closing fence
      const code = escapeHtml(codeLines.join("\n"));
      const langAttr = lang ? ` data-lang="${attrEscape(lang)}"` : "";
      html.push(
        `<pre class="md-fence"${langAttr}><code>${code}</code></pre>`
      );
      continue;
    }

    // Markdown table
    if (
      isTableRow(trimmed) &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      const rows = [splitTableCells(trimmed)];
      i += 2; // skip header + separator
      while (i < lines.length && isTableRow(lines[i].trim()) && !isTableSeparator(lines[i])) {
        rows.push(splitTableCells(lines[i]));
        i += 1;
      }
      // Normalize column count to header width
      const width = rows[0].length;
      const normalized = rows.map((r) => {
        const copy = r.slice(0, width);
        while (copy.length < width) copy.push("");
        return copy;
      });
      html.push(renderMarkdownTable(normalized));
      continue;
    }

    // Headings
    const heading = trimmed.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      const level = Math.min(heading[1].length, 4);
      const title = renderInlineMarkdown(escapeHtml(heading[2]));
      html.push(`<h${level} class="md-h md-h${level}">${title}</h${level}>`);
      i += 1;
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      html.push('<hr class="md-hr" />');
      i += 1;
      continue;
    }

    // Lists (bullet / ordered / checklist-like ✅ lines kept as bullets if prefixed with -)
    const listBuf = [];
    let listKind = null; // "ul" | "ol"
    while (i < lines.length) {
      const ln = lines[i].trim();
      if (!ln) break;
      if (/^```/.test(ln)) break;
      if (isTableRow(ln) && i + 1 < lines.length && isTableSeparator(lines[i + 1])) break;
      if (/^#{1,6}\s+/.test(ln)) break;
      const bullet = ln.match(/^([-*•]|\u2022)\s+(.+)$/);
      const ordered = ln.match(/^(\d+)[.)、]\s+(.+)$/);
      const check = ln.match(/^([✅❌☑☐✔✖])\s+(.+)$/);
      if (bullet) {
        if (listKind && listKind !== "ul") break;
        listKind = "ul";
        listBuf.push(bullet[2]);
        i += 1;
        continue;
      }
      if (ordered) {
        if (listKind && listKind !== "ol") break;
        listKind = "ol";
        listBuf.push(ordered[2]);
        i += 1;
        continue;
      }
      if (check) {
        if (listKind && listKind !== "ul") break;
        listKind = "ul";
        listBuf.push(`${check[1]} ${check[2]}`);
        i += 1;
        continue;
      }
      break;
    }
    if (listBuf.length) {
      const tag = listKind === "ol" ? "ol" : "ul";
      const items = listBuf
        .map((body) => `<li>${renderInlineMarkdown(escapeHtml(body))}</li>`)
        .join("");
      html.push(`<${tag} class="md-list">${items}</${tag}>`);
      continue;
    }

    // Paragraph: gather until blank / structural block
    const paraLines = [];
    while (i < lines.length) {
      const ln = lines[i];
      const t = ln.trim();
      if (!t) break;
      if (/^```/.test(t)) break;
      if (/^#{1,6}\s+/.test(t)) break;
      if (/^(-{3,}|\*{3,}|_{3,})$/.test(t)) break;
      if (isTableRow(t) && i + 1 < lines.length && isTableSeparator(lines[i + 1])) break;
      if (/^([-*•]|\u2022|\d+[.)、]|[✅❌☑☐✔✖])\s+/.test(t)) break;
      paraLines.push(t);
      i += 1;
    }
    if (paraLines.length) {
      const para = paraLines
        .map((ln) => renderInlineMarkdown(escapeHtml(ln)))
        .join("<br />");
      html.push(`<p>${para}</p>`);
    }
  }

  return html.join("");
}

function formatDoneContent(text) {
  const t = normalizeProse(text);
  if (!t) return `<div class="done-msg">（无总结）</div>`;
  const body = renderProseMarkdown(t);
  const long = lineCount(t) > 12 || t.length > 600;
  if (long) {
    return `
      <details class="done-fold" open>
        <summary>
          <span class="code-label">Agent 总结</span>
          <span class="code-meta">${lineCount(t)} 行 · 可折叠</span>
        </summary>
        <div class="done-msg">${body}</div>
      </details>`;
  }
  return `<div class="done-msg">${body}</div>`;
}

function eventBadge(ev) {
  const p = ev.payload || {};
  switch (ev.type) {
    case "user_message":
      return p.turn && p.turn > 1 ? `追问 #${p.turn}` : "用户";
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
    case "context_compacted":
      return "压缩";
    case "cancelled":
      return "paused";
    default:
      return ev.type;
  }
}

function eventTitle(ev) {
  const p = ev.payload || {};
  switch (ev.type) {
    case "user_message": {
      const t = String(p.content || "").trim();
      if (!t) return "用户消息";
      return t.length > 48 ? t.slice(0, 48) + "…" : t;
    }
    case "action_proposed": {
      const tool = p.tool || "?";
      const args = p.args || {};
      if (tool === "write_file" && args.path) return `写入 ${args.path}`;
      if (tool === "apply_patch" && args.path) return `修改 ${args.path}`;
      if (tool === "read_file" && args.path) return `读取 ${args.path}`;
      if (tool === "list_dir") return `列出 ${args.path || "."}`;
      if (tool === "grep_search") return `搜索 ${args.pattern || ""}`;
      if (tool === "find_files") return `查找 ${args.pattern || "*"}`;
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
      if (p.tool === "apply_patch") return String(p.result || "修改完成");
      if (p.tool === "run_shell" || p.tool === "shell") {
        const m = String(p.result || "").match(/exit_code:\s*(\d+)/);
        return m && m[1] !== "0" ? "命令失败" : "命令完成";
      }
      return `${p.tool || "tool"} 结果`;
    case "context_compacted": {
      const saved = Number(p.tokens_saved || 0);
      return saved > 0 ? `上下文压缩 · 节省 ${saved} tokens` : "上下文已压缩";
    }
    case "hitl_wait":
      return `等待批准 · ${shortId(p.action_id)}`;
    case "hitl_decision":
      return `HITL · ${p.status || ""}`;
    case "done":
      return "任务完成";
    case "cancelled":
      return "已暂停";
    case "error":
      return "出错";
    default:
      return ev.type;
  }
}

function eventBody(ev) {
  const p = ev.payload || {};
  if (ev.type === "user_message") {
    const t = String(p.content || "");
    if (lineCount(t) > PREVIEW_LINES || t.length > 320) {
      return codeBlock("用户消息", t, { open: false, previewLines: PREVIEW_LINES });
    }
    return `<div class="done-msg user-msg">${escapeHtml(t)}</div>`;
  }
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
    let html = formatDoneContent(p.content);
    const m = p.metrics;
    if (m && typeof m === "object") {
      const parts = [];
      if (m.steps != null) parts.push(`步数 ${m.steps}`);
      if (m.total_tokens != null) parts.push(`Token ${m.total_tokens}`);
      if (m.tokens_saved > 0) parts.push(`节省 ${m.tokens_saved}`);
      if (m.llm_latency_ms != null) parts.push(`LLM ${Math.round(Number(m.llm_latency_ms))}ms`);
      if (parts.length) {
        html += `<div class="done-metrics">${parts.map((x) => `<span>${escapeHtml(x)}</span>`).join("")}</div>`;
      }
    }
    return html;
  }
  if (ev.type === "context_compacted") {
    const n = Number(p.compressed_messages || 0);
    const before = Number(p.tokens_before || 0);
    const after = Number(p.tokens_after || 0);
    const saved = Number(p.tokens_saved || 0);
    return `<div class="meta">压缩 ${n} 条历史工具输出 · ${before} → ${after} tokens（节省 ${saved}）</div>`;
  }
  if (ev.type === "cancelled") {
    return `<div class="meta">已暂停本回合${p.reason ? " · " + escapeHtml(p.reason) : ""}</div>`;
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
  if (isIdleFinished(sessionStatus)) {
    hideHitlDialog();
    return;
  }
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
  else if (status === "cancelled") setPhase("已暂停", false);
  else if (status === "waiting_hitl" || findPendingHitl(events)) setPhase("等待 HITL", true);
  else if (status === "running") setPhase("运行中", true);
  else setPhase(status || "运行中", true);
  syncComposerMode(status);
}

function sessionTitleOf(s) {
  if (!s) return "新任务";
  const t = (s.title || s.task || "").trim();
  if (!t) return "未命名任务";
  return t.length > 28 ? t.slice(0, 28) + "…" : t;
}

function isBusyStatus(status) {
  if (isIdleFinished(status)) return false;
  return (
    status === "running" ||
    status === "waiting_hitl" ||
    !!findPendingHitl(lastEvents)
  );
}

function isIdleFinished(status) {
  return status === "done" || status === "failed" || status === "cancelled";
}

function syncComposerMode(status) {
  const hasSession = !!currentSession;
  const busy = hasSession && isBusyStatus(status);
  const runBtn = document.getElementById("run-btn");
  const pauseBtn = document.getElementById("pause-btn");
  const taskEl = document.getElementById("task");

  if (runBtn) {
    runBtn.hidden = !!busy;
    runBtn.disabled = hasSession && busy;
    runBtn.textContent = "发送";
  }
  if (pauseBtn) {
    pauseBtn.hidden = !busy;
    pauseBtn.disabled = !busy;
  }
  if (taskEl) {
    taskEl.placeholder = hasSession
      ? "继续提问…"
      : "输入你的问题或任务…";
    taskEl.disabled = !!busy;
  }
  document.querySelector(".app")?.classList.toggle("is-busy", !!busy);
}

function sessionStatusLabel(status) {
  const map = {
    running: "运行中",
    waiting_hitl: "待批准",
    done: "完成",
    failed: "失败",
    cancelled: "已暂停",
  };
  return map[status] || status || "?";
}

function sessionStatusTone(status) {
  if (status === "done") return "ok";
  if (status === "failed") return "bad";
  if (status === "waiting_hitl") return "warn";
  if (status === "cancelled") return "warn";
  return "running";
}

async function refreshSessionList() {
  try {
    const r = await apiFetch("/api/sessions");
    if (!r.ok) return;
    const data = await r.json();
    sessionCatalog = data.sessions || [];
    renderSessionList();
  } catch (err) {
    console.error("refreshSessionList failed:", err);
  }
}

function renderSessionList() {
  const root = document.getElementById("session-list");
  if (!sessionCatalog.length) {
    root.innerHTML =
      '<p class="sidebar-empty">暂无历史任务。</p>';
    return;
  }
  root.innerHTML = sessionCatalog
    .map((s) => {
      const active = s.id === currentSession ? " is-active" : "";
      const title = sessionTitleOf(s);
      const tone = sessionStatusTone(s.status);
      return `<div class="session-item${active}" data-session-id="${attrEscape(s.id)}">
      <button type="button" class="session-item-main" data-session-id="${attrEscape(
        s.id
      )}">
      <span class="session-item-title">${escapeHtml(title)}</span>
      <span class="session-item-meta">
        <span class="session-status ${tone}">${escapeHtml(sessionStatusLabel(s.status))}</span>
        <span class="session-mode">${escapeHtml(s.llm_mode || "")}</span>
      </span>
    </button>
    <button type="button" class="session-delete" data-session-id="${attrEscape(
      s.id
    )}" title="删除任务" aria-label="删除任务">×</button>
    </div>`;
    })
    .join("");
}

async function switchSession(sessionId) {
  if (!sessionId || sessionId === currentSession) return;
  stopEventStream();
  hideHitlDialog();
  historyReplayToken += 1;
  resetTraceState();
  currentSession = sessionId;
  const s = sessionCatalog.find((x) => x.id === sessionId);
  if (s) {
    document.getElementById("main-title").textContent = sessionTitleOf(s);
    document.getElementById("session-id").textContent =
      "session: " + sessionId + " · LLM: " + (s.llm_mode || "?");
  }
  document.getElementById("task").value = "";
  syncComposerMode(s ? s.status : null);
  document.getElementById("trace").className = "trace-empty";
  document.getElementById("trace").textContent = "加载轨迹…";
  renderSessionList();
  if (toolsSheetMode === "files") refreshWorkspace();
  if (s && isIdleFinished(s.status)) {
    try {
      const r = await apiFetch(`/api/sessions/${sessionId}/events`);
      if (r.ok) {
        const data = await r.json();
        await replayTraceStaggered(data.events || [], data.status);
      }
    } catch (err) {
      console.error("switchSession load failed:", err);
    }
  } else {
    startEventStream();
  }
  maybeAutoOpenConsole();
}

function groupEventsForDisplay(events) {
  const steps = [];
  let i = 0;
  while (i < (events || []).length) {
    const ev = events[i];
    if (ev.type === "action_proposed") {
      const actionId = ev.payload && ev.payload.action_id;
      const step = {
        kind: "tool",
        action: ev,
        guard: null,
        hitlWait: null,
        hitlDecision: null,
        result: null,
      };
      i += 1;
      while (i < events.length) {
        const next = events[i];
        const pid = next.payload && next.payload.action_id;
        if (actionId && pid !== actionId) break;
        if (next.type === "guard_verdict") {
          step.guard = next;
          i += 1;
          continue;
        }
        if (next.type === "hitl_wait") {
          step.hitlWait = next;
          i += 1;
          continue;
        }
        if (next.type === "hitl_decision") {
          step.hitlDecision = next;
          i += 1;
          continue;
        }
        if (next.type === "tool_result") {
          step.result = next;
          i += 1;
          break;
        }
        break;
      }
      steps.push(step);
      continue;
    }
    if (ev.type === "step_start") {
      i += 1;
      continue;
    }
    if (ev.type === "user_message") {
      steps.push({ kind: "user_message", event: ev });
      i += 1;
      continue;
    }
    if (ev.type === "done" || ev.type === "error" || ev.type === "cancelled") {
      steps.push({ kind: ev.type, event: ev });
      i += 1;
      continue;
    }
    steps.push({ kind: "raw", event: ev });
    i += 1;
  }
  return annotateTurnSteps(steps);
}

function annotateTurnSteps(steps) {
  let turn = 0;
  let local = 0;
  return (steps || []).map((step) => {
    if (step.kind === "user_message") {
      const fromPayload = step.event && step.event.payload && step.event.payload.turn;
      turn = Number(fromPayload) || turn + 1;
      local = 0;
      return {
        ...step,
        turn,
        localStep: 0,
        idxLabel: `Q${turn}`,
      };
    }
    if (!turn) {
      const payloadTurn =
        (step.action && step.action.payload && step.action.payload.turn) ||
        (step.event && step.event.payload && step.event.payload.turn);
      turn = Number(payloadTurn) || 1;
    }
    const payloadStep =
      (step.action && step.action.payload && step.action.payload.step) ||
      (step.result && step.result.payload && step.result.payload.step) ||
      (step.event && step.event.payload && step.event.payload.step);
    if (payloadStep) local = Number(payloadStep);
    else local += 1;
    return {
      ...step,
      turn,
      localStep: local,
      // DeepSeek-like: question index + per-question step
      idxLabel: `Q${turn}·#${local}`,
    };
  });
}

function collectQuestions(events) {
  const items = [];
  for (const ev of events || []) {
    if (ev.type !== "user_message") continue;
    const turn = Number((ev.payload && ev.payload.turn) || items.length + 1);
    const content = String((ev.payload && ev.payload.content) || "").trim();
    items.push({ turn, content });
  }
  return items;
}

function renderQuestionToc() {
  const list = document.getElementById("toc-list");
  const badge = document.getElementById("toc-count");
  const rail = document.getElementById("toc-rail");
  const drawer = document.getElementById("toc-drawer");
  if (!list) return;
  const questions = collectQuestions(lastEvents);
  if (badge) {
    badge.textContent = questions.length ? String(questions.length) : "";
    badge.hidden = !questions.length;
  }
  if (rail) {
    const drawerOpen = drawer && !drawer.hidden;
    rail.hidden = !questions.length || !!drawerOpen;
  }

  if (!questions.length) {
    list.innerHTML = '<p class="toc-empty">暂无提问</p>';
    return;
  }
  list.innerHTML = questions
    .map((q) => {
      const preview = q.content.length > 72 ? q.content.slice(0, 72) + "…" : q.content;
      const activeClass = activeTocTurn === q.turn ? " is-active" : "";
      return `<button type="button" class="toc-item${activeClass}" data-turn="${q.turn}">
        <span class="toc-item-id">Q${q.turn}</span>
        <span class="toc-item-text">${escapeHtml(preview || "（空消息）")}</span>
      </button>`;
    })
    .join("");
}

function setTocOpen(open) {
  const drawer = document.getElementById("toc-drawer");
  const toggle = document.getElementById("toc-toggle");
  const app = document.querySelector(".app");
  const rail = document.getElementById("toc-rail");
  if (!drawer || !toggle || !app) return;
  if (open) setConsoleOpen(false, false);
  drawer.hidden = !open;
  toggle.setAttribute("aria-expanded", open ? "true" : "false");
  app.classList.toggle("toc-open", !!open);
  document.body.classList.toggle("toc-open", !!open);
  if (rail) rail.hidden = !!open;
  if (open) renderQuestionToc();
}

function jumpToQuestion(turn) {
  const el = document.getElementById(`turn-${turn}`);
  if (!el) return;
  activeTocTurn = turn;
  setTocOpen(true);
  renderQuestionToc();
  el.scrollIntoView({ behavior: "smooth", block: "start" });
  el.classList.add("is-flash");
  setTimeout(() => el.classList.remove("is-flash"), 1200);
}

function toolStepTone(step) {
  const guard = step.guard && step.guard.payload;
  if (guard && guard.kind === "deny") return "bad";
  if (step.hitlDecision) {
    const s = step.hitlDecision.payload && step.hitlDecision.payload.status;
    if (s === "rejected" || s === "timeout") return "bad";
  }
  if (step.hitlWait && !step.hitlDecision) return "warn";
  if (guard && guard.kind === "ask") return "warn";
  if (step.result) {
    const tool = step.result.payload && step.result.payload.tool;
    const text = String((step.result.payload && step.result.payload.result) || "");
    if (tool === "run_shell" || tool === "shell") {
      const m = text.match(/exit_code:\s*(\d+)/);
      if (m && m[1] !== "0") return "bad";
    }
  }
  return "ok";
}

function guardSummary(step) {
  const g = step.guard && step.guard.payload;
  if (!g) return "";
  if (g.kind === "allow") return g.reason || "允许";
  if (g.kind === "deny") return g.reason || "拒绝";
  if (g.kind === "ask") return g.reason || "需人工确认";
  return g.reason || g.kind || "";
}

function toolStepTitle(step) {
  const action = step.action && step.action.payload;
  if (!action) return "工具调用";
  const ev = { type: "action_proposed", payload: action };
  return eventTitle(ev);
}

function toolStepBadge(step) {
  const action = step.action && step.action.payload;
  return (action && action.tool) || "tool";
}

function toolStepBody(step) {
  const action = step.action && step.action.payload;
  const parts = [];
  if (action) parts.push(renderArgs(action.tool, action.args));
  const guard = step.guard && step.guard.payload;
  if (guard && guard.kind !== "allow") {
    parts.push(`<div class="guard-line status-${guard.kind}">${escapeHtml(guardSummary(step))}</div>`);
  }
  if (step.hitlDecision) {
    const s = step.hitlDecision.payload && step.hitlDecision.payload.status;
    parts.push(`<div class="meta">HITL · ${escapeHtml(s || "")}</div>`);
  } else if (step.hitlWait) {
    parts.push(`<div class="meta">等待人工批准…</div>`);
  }
  if (step.result) {
    const p = step.result.payload || {};
    parts.push(renderToolResult(p.tool, p.result));
  } else if (guard && guard.kind === "deny") {
    parts.push(`<div class="result-blocked">未执行（护栏拦截）</div>`);
  } else if (
    step.hitlDecision &&
    ["rejected", "timeout"].includes(step.hitlDecision.payload && step.hitlDecision.payload.status)
  ) {
    parts.push(`<div class="result-blocked">未执行（HITL 未批准）</div>`);
  }
  return parts.join("");
}

function buildGroupedStepCard(step, idx, isLatest) {
  const label = step.idxLabel || String(idx + 1);
  const turnAttr = step.turn ? ` data-turn="${step.turn}"` : "";
  const turnId =
    step.kind === "user_message" && step.turn ? ` id="turn-${step.turn}"` : "";
  const turnAnchor = step.kind === "user_message" ? " is-turn-anchor" : "";
  const idxClass =
    step.kind === "user_message" ? "step-idx turn-label" : "step-idx";

  if (
    step.kind === "done" ||
    step.kind === "error" ||
    step.kind === "cancelled" ||
    step.kind === "user_message"
  ) {
    const ev = step.event;
    const tone =
      step.kind === "user_message"
        ? "ok"
        : step.kind === "cancelled"
          ? "warn"
          : eventTone(ev.type, ev.payload);
    const latest = isLatest ? " is-latest" : "";
    const shown =
      step.kind === "user_message"
        ? label
        : step.turn
          ? `Q${step.turn}`
          : label;
    const canRegen =
      step.kind !== "user_message" && !!step.turn;
    const regenRow = canRegen
      ? `<div class="turn-regen">
          <button type="button" class="regen-turn-btn" data-turn="${step.turn}" title="重新输出该问题">重新输出</button>
        </div>`
      : "";
    return `
      <article class="step-card status-${tone === "muted" ? "ok" : tone}${latest}${turnAnchor}" data-idx="${idx}"${turnAttr}${turnId}>
        <div class="step-head">
          <span class="${idxClass}">${escapeHtml(shown)}</span>
          <span class="badge">${escapeHtml(eventBadge(ev))}</span>
          <span class="step-title">${escapeHtml(eventTitle(ev))}</span>
        </div>
        <div class="step-body">${eventBody(ev)}</div>
        ${regenRow}
      </article>`;
  }
  if (step.kind === "raw") {
    return buildStepCard(step.event, idx, isLatest, label);
  }
  const tone = toolStepTone(step);
  const latest = isLatest ? " is-latest" : "";
  const guard = step.guard && step.guard.payload;
  const guardPill =
    guard && guard.kind !== "allow"
      ? `<span class="pill ${tone === "muted" ? "" : tone}">${escapeHtml(guard.kind)}</span>`
      : "";
  return `
    <article class="step-card status-${tone}${latest}" data-idx="${idx}"${turnAttr}>
      <div class="step-head">
        <span class="step-idx">${escapeHtml(label)}</span>
        <span class="badge">${escapeHtml(toolStepBadge(step))}</span>
        <span class="step-title">${escapeHtml(toolStepTitle(step))}</span>
        ${guardPill}
      </div>
      <div class="step-body">${toolStepBody(step)}</div>
    </article>`;
}

function buildStepCard(ev, idx, isLatest, label) {
  const tone = eventTone(ev.type, ev.payload);
  const latest = isLatest ? " is-latest" : "";
  const shown = label || String(idx + 1);
  return `
    <article class="step-card status-${tone === "muted" ? "ok" : tone}${latest}" data-idx="${idx}">
      <div class="step-head">
        <span class="step-idx">#${escapeHtml(shown)}</span>
        <span class="badge">${escapeHtml(eventBadge(ev))}</span>
        <span class="step-title">${escapeHtml(eventTitle(ev))}</span>
      </div>
      <div class="step-body">${eventBody(ev)}</div>
    </article>`;
}

function sameEvent(a, b) {
  if (!a && !b) return true;
  if (!a || !b) return false;
  return a.type === b.type && JSON.stringify(a.payload) === JSON.stringify(b.payload);
}

function stepsEqual(a, b) {
  if (!a || !b) return a === b;
  if (a.kind !== b.kind) return false;
  if (a.kind === "tool") {
    return (
      sameEvent(a.action, b.action) &&
      sameEvent(a.guard, b.guard) &&
      sameEvent(a.hitlWait, b.hitlWait) &&
      sameEvent(a.hitlDecision, b.hitlDecision) &&
      sameEvent(a.result, b.result)
    );
  }
  return sameEvent(a.event, b.event);
}

function toolStepNeedsRedraw(prev, next) {
  return !stepsEqual(prev, next);
}

function refreshStepCardAt(root, steps, idx, isLatest) {
  const card = root.querySelector(`.step-card[data-idx="${idx}"]`);
  if (!card) return;
  const wrap = document.createElement("div");
  wrap.innerHTML = buildGroupedStepCard(steps[idx], idx, isLatest).trim();
  card.replaceWith(wrap.firstElementChild);
}

function refreshLastStepCard(root, steps) {
  if (!steps.length) return;
  refreshStepCardAt(root, steps, steps.length - 1, true);
}

let lastDisplaySteps = [];

function appendGroupedStepCard(step, idx, isLatest) {
  const root = ensureTraceRoot();
  root.querySelectorAll(".step-card.is-latest").forEach((el) => {
    el.classList.remove("is-latest");
  });
  const wrap = document.createElement("div");
  wrap.innerHTML = buildGroupedStepCard(step, idx, !!isLatest).trim();
  const card = wrap.firstElementChild;
  root.appendChild(card);
  if (revealScroll) {
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}

function getLiveThinkingEvent(events, status) {
  if (isIdleFinished(status)) return null;
  if (!events || !events.length) return null;
  const last = events[events.length - 1];
  if (last.type === "step_start") return last;
  if (last.type === "action_proposed") return null;
  if (last.type === "guard_verdict") {
    const kind = last.payload && last.payload.kind;
    if (kind === "deny" || kind === "ask") return null;
  }
  if (last.type === "hitl_wait") return null;
  if (last.type === "hitl_decision") return null;
  if (last.type === "tool_result") return null;
  return null;
}

function syncLiveThinking(ev) {
  const root = ensureTraceRoot();
  let el = root.querySelector(".live-thinking-card");
  if (!ev) {
    if (el) el.remove();
    return;
  }
  root.querySelectorAll(".step-card.is-latest").forEach((node) => {
    node.classList.remove("is-latest");
  });
  const step = (ev.payload && ev.payload.step) || "?";
  const turn = (ev.payload && ev.payload.turn) || "?";
  const html = `
    <article class="step-card status-muted live-thinking-card is-latest">
      <div class="step-head">
        <span class="step-idx">Q${escapeHtml(String(turn))}·#${escapeHtml(String(step))}</span>
        <span class="badge">llm</span>
        <span class="step-title">问题 ${escapeHtml(String(turn))} · 第 ${escapeHtml(String(step))} 步</span>
        <span class="pill warn">进行中</span>
      </div>
      <div class="step-body"><div class="meta">等待模型响应…</div></div>
    </article>`;
  if (el) {
    el.outerHTML = html;
  } else {
    root.insertAdjacentHTML("beforeend", html);
    root.querySelector(".live-thinking-card")?.scrollIntoView({
      behavior: "smooth",
      block: "nearest",
    });
  }
}

function ensureTraceRoot() {
  const root = document.getElementById("trace");
  if (!root.classList.contains("trace-root")) {
    root.className = "trace-root";
    root.innerHTML = "";
  }
  return root;
}

async function drainRevealQueue(delayMs) {
  if (revealing) return;
  revealing = true;
  const gap = delayMs == null ? STEP_REVEAL_MS : delayMs;
  try {
    while (revealQueue.length) {
      const item = revealQueue.shift();
      const root = ensureTraceRoot();
      const thinking = getLiveThinkingEvent(lastEvents, sessionStatus);
      if (item.mode === "refresh") {
        refreshStepCardAt(root, lastDisplaySteps, item.idx, item.isLatest && !thinking);
      } else {
        appendGroupedStepCard(item.step, item.idx, item.isLatest && !thinking);
      }
      syncLiveThinking(thinking);
      syncHitlDialog(lastEvents);
      updatePhaseFromState(lastEvents, sessionStatus);
      renderQuestionToc();
      if (revealQueue.length) await sleep(gap);
    }
    syncLiveThinking(getLiveThinkingEvent(lastEvents, sessionStatus));
    syncHitlDialog(lastEvents);
    updatePhaseFromState(lastEvents, sessionStatus);
    renderQuestionToc();
  } finally {
    revealing = false;
    if (revealQueue.length) drainRevealQueue(gap);
  }
}

async function replayTraceStaggered(events, status) {
  const token = ++historyReplayToken;
  revealScroll = false;
  revealQueue = [];
  revealing = false;
  renderedCount = 0;
  lastDisplaySteps = [];
  lastEvents = events || [];
  sessionStatus = status;
  const root = document.getElementById("trace");
  root.className = "trace-root";
  root.innerHTML = "";

  const displaySteps = groupEventsForDisplay(lastEvents);
  if (!displaySteps.length) {
    root.className = "trace-empty";
    root.textContent = "暂无事件。";
    revealScroll = true;
    updatePhaseFromState(lastEvents, status);
    renderQuestionToc();
    renderOpsConsole(lastEvents, status);
    return;
  }

  setPhase("回放轨迹", true);
  for (let i = 0; i < displaySteps.length; i += 1) {
    if (token !== historyReplayToken) return;
    lastDisplaySteps = displaySteps.slice(0, i + 1);
    renderedCount = i + 1;
    appendGroupedStepCard(displaySteps[i], i, i === displaySteps.length - 1);
    renderQuestionToc();
    if (i < displaySteps.length - 1) await sleep(HISTORY_REVEAL_MS);
  }
  if (token !== historyReplayToken) return;
  revealScroll = true;
  const last = document.querySelector(".step-card.is-latest");
  if (last) last.scrollIntoView({ behavior: "smooth", block: "nearest" });
  syncHitlDialog(lastEvents);
  updatePhaseFromState(lastEvents, status);
  renderQuestionToc();
  renderOpsConsole(lastEvents, status);
}

function applyEvents(events, status) {
  sessionStatus = status;
  lastEvents = events || [];
  const displaySteps = groupEventsForDisplay(lastEvents);
  const root = document.getElementById("trace");

  if (!lastEvents.length) {
    if (renderedCount === 0) {
      root.className = "trace-empty";
      root.textContent =
        status === "running" || status === "waiting_hitl"
          ? "等待第一步…"
          : "暂无事件。";
    }
    syncLiveThinking(null);
    updatePhaseFromState(lastEvents, status);
    syncHitlDialog([]);
    renderQuestionToc();
    renderOpsConsole(lastEvents, status);
    return;
  }

  ensureTraceRoot();

  if (renderedCount > displaySteps.length) {
    root.innerHTML = "";
    renderedCount = 0;
    lastDisplaySteps = [];
    revealQueue = [];
  }

  const prevSteps = lastDisplaySteps;
  lastDisplaySteps = displaySteps;
  const thinking = getLiveThinkingEvent(lastEvents, status);

  const common = Math.min(renderedCount, displaySteps.length);
  for (let i = 0; i < common; i += 1) {
    if (!stepsEqual(prevSteps[i], displaySteps[i])) {
      // In-place updates (guard/result/HITL) show immediately.
      refreshStepCardAt(
        root,
        displaySteps,
        i,
        i === displaySteps.length - 1 && !thinking && revealQueue.length === 0
      );
    }
  }

  for (let i = renderedCount; i < displaySteps.length; i += 1) {
    revealQueue.push({
      mode: "append",
      step: displaySteps[i],
      idx: i,
      isLatest: i === displaySteps.length - 1,
    });
  }
  renderedCount = displaySteps.length;

  if (revealQueue.length) {
    drainRevealQueue();
  } else {
    syncLiveThinking(thinking);
    syncHitlDialog(lastEvents);
    updatePhaseFromState(lastEvents, status);
  }
  renderQuestionToc();
  renderOpsConsole(lastEvents, status);
}

document.getElementById("cred-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const api_key = document.getElementById("api-key").value;
  await apiFetch("/api/credentials", {
    method: "POST",
    body: JSON.stringify({ api_key }),
  });
  document.getElementById("api-key").value = "";
  refreshCredStatus();
});

document.getElementById("cred-clear").addEventListener("click", async () => {
  await apiFetch("/api/credentials", { method: "DELETE" });
  refreshCredStatus();
});

function stopEventStream() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
  if (eventSource) {
    eventSource.close();
    eventSource = null;
  }
}

async function pollEvents() {
  if (!currentSession || pollInFlight) return;
  pollInFlight = true;
  try {
    const r = await apiFetch(
      `/api/sessions/${currentSession}/events?since=${lastEvents.length}`
    );
    if (!r.ok) {
      setPhase("session 失效", false);
      hideHitlDialog();
      stopEventStream();
      return;
    }
    const data = await r.json();
    const incoming = data.events || [];
    if (incoming.length) {
      lastEvents = lastEvents.concat(incoming);
    }
    applyEvents(lastEvents, data.status);
    refreshSessionList();
    if (isIdleFinished(data.status)) {
      stopEventStream();
    }
  } finally {
    pollInFlight = false;
  }
}

function startPollingFallback() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollEvents, POLL_MS);
  pollEvents();
}

function handleStreamStatus(status) {
  sessionStatus = status;
  applyEvents(lastEvents, status);
  refreshSessionList();
  if (isIdleFinished(status)) {
    stopEventStream();
  }
}

function handleStreamEvent(ev) {
  lastEvents.push(ev);
  applyEvents(lastEvents, sessionStatus);
  if (ev.type === "cancelled") {
    sessionStatus = "cancelled";
  }
}

function startEventStream() {
  stopEventStream();
  if (!currentSession) return;

  if (typeof EventSource === "undefined") {
    startPollingFallback();
    return;
  }

  const tokenQ = authToken ? `&token=${encodeURIComponent(authToken)}` : "";
  const url = `/api/sessions/${currentSession}/events/stream?since=${lastEvents.length}${tokenQ}`;
  eventSource = new EventSource(url);

  eventSource.addEventListener("event", (e) => {
    try {
      handleStreamEvent(JSON.parse(e.data));
    } catch (err) {
      console.error("SSE event parse failed:", err);
    }
  });

  eventSource.addEventListener("status", (e) => {
    try {
      const data = JSON.parse(e.data);
      handleStreamStatus(data.status);
    } catch (err) {
      console.error("SSE status parse failed:", err);
    }
  });

  eventSource.onerror = () => {
    if (!currentSession) return;
    if (isIdleFinished(sessionStatus)) {
      stopEventStream();
      return;
    }
    stopEventStream();
    startPollingFallback();
  };
}

function startPolling() {
  startEventStream();
}

function startSessionListRefresh() {
  if (sessionListTimer) clearInterval(sessionListTimer);
  sessionListTimer = setInterval(refreshSessionList, 2000);
}

function stopSessionListRefresh() {
  if (sessionListTimer) {
    clearInterval(sessionListTimer);
    sessionListTimer = null;
  }
}

document.getElementById("task-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("session-error");
  errEl.textContent = "";
  const rawTask = document.getElementById("task").value.trim();
  if (!rawTask) {
    errEl.textContent = currentSession ? "请先填写追问内容" : "请先填写任务";
    return;
  }
  const task = attachedFiles.length
    ? `[参考文件: ${attachedFiles.join(", ")}]\n${rawTask}`
    : rawTask;

  if (currentSession && isBusyStatus(sessionStatus)) {
    errEl.textContent = "当前回合仍在运行，请先暂停";
    return;
  }

  // Follow-up in the same session
  if (currentSession && isIdleFinished(sessionStatus)) {
    hideHitlDialog();
    setPhase("启动中", true);
    syncComposerMode("running");
    const r = await apiFetch(`/api/sessions/${currentSession}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: task }),
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      errEl.textContent = data.detail || JSON.stringify(data);
      updatePhaseFromState(lastEvents, sessionStatus);
      return;
    }
    document.getElementById("task").value = "";
    autoResizeTask();
    clearAttachedFiles();
    sessionStatus = "running";
    startEventStream();
    refreshSessionList();
    return;
  }

  // Brand-new task / conversation
  if (currentSession) {
    errEl.textContent = "请先点左侧「新建任务」再开新对话";
    return;
  }

  hideHitlDialog();
  resetTraceState();
  setPhase("启动中", true);
  const workspace = activeWorkspace() || null;
  const use_real_llm = document.getElementById("use-real-llm").checked;
  const model = document.getElementById("llm-model").value.trim() || null;
  const base_url = document.getElementById("llm-base-url").value.trim() || null;
  const r = await apiFetch("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task, workspace, use_real_llm, model, base_url }),
  });
  const data = await r.json();
  if (!r.ok) {
    errEl.textContent = data.detail || JSON.stringify(data);
    setPhase("启动失败", false);
    syncComposerMode(null);
    return;
  }
  currentSession = data.id;
  document.getElementById("main-title").textContent = sessionTitleOf(data);
  const bits = [
    "session: " + currentSession,
    "LLM: " + (data.llm_mode || "?"),
  ];
  if (data.model) bits.push("model: " + data.model);
  document.getElementById("session-id").textContent = bits.join(" · ");
  document.getElementById("task").value = "";
  autoResizeTask();
  clearAttachedFiles();
  document.getElementById("trace").className = "trace-empty";
  document.getElementById("trace").textContent = "会话已创建，等待事件…";
  sessionStatus = "running";
  syncComposerMode("running");
  maybeAutoOpenConsole();
  renderOpsConsole(lastEvents, "running");
  startPolling();
  refreshSessionList();
  if (toolsSheetMode === "files") refreshWorkspace();
});

async function pauseSession() {
  if (!currentSession || !isBusyStatus(sessionStatus)) return;
  const errEl = document.getElementById("session-error");
  errEl.textContent = "";
  try {
    const r = await apiFetch(`/api/sessions/${currentSession}/cancel`, { method: "POST" });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      errEl.textContent = data.detail || "暂停失败";
      return;
    }
    sessionStatus = "cancelled";
    setPhase("已暂停", false);
    syncComposerMode("cancelled");
    pollEvents();
    refreshSessionList();
  } catch (err) {
    errEl.textContent = String(err.message || err);
  }
}

function showRegenDialog(turn) {
  pendingRegenTurn = Number(turn) || null;
  const reason = document.getElementById("regen-reason");
  if (reason) {
    const q = pendingRegenTurn ? `Q${pendingRegenTurn}` : "该问题";
    reason.textContent =
      `将重新执行 ${q}。若选择复原，工作区文本文件会回到该问题开始前的快照（该问题及之后的输出会被替换；该问题期间新建的文件会被删除）。`;
  }
  document.getElementById("regen-overlay").hidden = false;
}

function hideRegenDialog() {
  document.getElementById("regen-overlay").hidden = true;
}

/** Keep earlier Qs on screen; drop only the regenerated turn and later cards. */
function trimTraceToKeptEvents(keep) {
  historyReplayToken += 1;
  revealQueue = [];
  revealing = false;
  lastEvents = (lastEvents || []).slice(0, Math.max(0, Number(keep) || 0));
  const displaySteps = groupEventsForDisplay(lastEvents);
  const root = document.getElementById("trace");
  if (!root) return;

  root.querySelectorAll(".live-thinking-card").forEach((el) => el.remove());

  if (!displaySteps.length) {
    renderedCount = 0;
    lastDisplaySteps = [];
    root.className = "trace-empty";
    root.textContent = "重新输出中…";
    updatePhaseFromState(lastEvents, "running");
    renderQuestionToc();
    renderOpsConsole(lastEvents, "running");
    return;
  }

  ensureTraceRoot();
  const stepCards = [...root.querySelectorAll(".step-card:not(.live-thinking-card)")];
  let keepCards = 0;
  const limit = Math.min(stepCards.length, displaySteps.length, lastDisplaySteps.length);
  for (let i = 0; i < limit; i += 1) {
    if (stepsEqual(lastDisplaySteps[i], displaySteps[i])) keepCards = i + 1;
    else break;
  }
  for (let i = keepCards; i < stepCards.length; i += 1) {
    stepCards[i].remove();
  }

  const left = [...root.querySelectorAll(".step-card:not(.live-thinking-card)")];
  left.forEach((card, i) => {
    card.setAttribute("data-idx", String(i));
    card.classList.toggle("is-latest", i === displaySteps.length - 1);
  });

  lastDisplaySteps = displaySteps.slice(0, keepCards);
  renderedCount = keepCards;

  const prevScroll = revealScroll;
  revealScroll = false;
  for (let i = keepCards; i < displaySteps.length; i += 1) {
    appendGroupedStepCard(displaySteps[i], i, i === displaySteps.length - 1);
  }
  lastDisplaySteps = displaySteps;
  renderedCount = displaySteps.length;
  revealScroll = prevScroll;

  updatePhaseFromState(lastEvents, "running");
  renderQuestionToc();
  renderOpsConsole(lastEvents, "running");
}

async function regenerateSession(restoreFiles) {
  if (!currentSession || !isIdleFinished(sessionStatus)) return;
  const turn = pendingRegenTurn;
  hideRegenDialog();
  pendingRegenTurn = null;
  if (!turn) return;
  const errEl = document.getElementById("session-error");
  errEl.textContent = "";
  setPhase("重新输出", true);
  syncComposerMode("running");
  try {
    const r = await apiFetch(`/api/sessions/${currentSession}/regenerate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ restore_files: !!restoreFiles, turn }),
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      errEl.textContent = data.detail || "重新输出失败";
      updatePhaseFromState(lastEvents, sessionStatus);
      return;
    }
    const keep = Number(data.event_count || 0);
    trimTraceToKeptEvents(keep);
    sessionStatus = "running";
    startEventStream();
    refreshSessionList();
    if (restoreFiles && toolsSheetMode === "files") refreshWorkspace();
  } catch (err) {
    errEl.textContent = String(err.message || err);
    updatePhaseFromState(lastEvents, sessionStatus);
  }
}

document.getElementById("pause-btn").addEventListener("click", () => pauseSession());
document.getElementById("trace").addEventListener("click", (ev) => {
  const btn = ev.target && ev.target.closest && ev.target.closest(".regen-turn-btn");
  if (!btn) return;
  const turn = Number(btn.getAttribute("data-turn"));
  if (!turn) return;
  showRegenDialog(turn);
});
document.getElementById("regen-cancel").addEventListener("click", () => {
  pendingRegenTurn = null;
  hideRegenDialog();
});
document.getElementById("regen-keep").addEventListener("click", () => regenerateSession(false));
document.getElementById("regen-restore").addEventListener("click", () => regenerateSession(true));

async function hitl(decision) {
  if (!currentSession || !pendingHitl || hitlBusy) return;
  const action_id = pendingHitl.action_id;
  hitlBusy = true;
  document.getElementById("hitl-approve").disabled = true;
  document.getElementById("hitl-reject").disabled = true;
  try {
    await apiFetch(`/api/sessions/${currentSession}/hitl/${encodeURIComponent(action_id)}`, {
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
  stopEventStream();
  historyReplayToken += 1;
  revealScroll = true;
  currentSession = null;
  hideHitlDialog();
  resetTraceState();
  document.getElementById("task").value = "";
  document.getElementById("session-id").textContent = "";
  document.getElementById("session-error").textContent = "";
  document.getElementById("main-title").textContent = "新任务";
  renderWelcomeState();
  autoResizeTask();
  clearAttachedFiles();
  setPhase("待命", false);
  syncComposerMode(null);
  setTocOpen(false);
  setConsoleOpen(false, false);
  renderQuestionToc();
  renderOpsConsole([], null);
  renderSessionList();
  wsPath = ".";
  if (toolsSheetMode === "files") refreshWorkspace();
});

document.getElementById("session-list").addEventListener("click", async (e) => {
  const del = e.target.closest(".session-delete");
  if (del) {
    e.preventDefault();
    e.stopPropagation();
    const sid = del.getAttribute("data-session-id");
    if (!sid) return;
    const item = sessionCatalog.find((x) => x.id === sid);
    const title = item ? sessionTitleOf(item) : sid;
    if (!window.confirm(`确定删除任务「${title}」？此操作不可恢复。`)) return;
    try {
      const r = await apiFetch(`/api/sessions/${sid}`, { method: "DELETE" });
      if (!r.ok) {
        const detail = await r.json().catch(() => ({}));
        throw new Error(detail.detail || `HTTP ${r.status}`);
      }
      if (currentSession === sid) {
        hideHitlDialog();
        document.getElementById("new-task-btn").click();
      }
      await refreshSessionList();
    } catch (err) {
      console.error("deleteSession failed:", err);
      alert(String(err.message || err));
    }
    return;
  }
  const btn = e.target.closest(".session-item-main");
  if (!btn) return;
  switchSession(btn.getAttribute("data-session-id"));
});

document.getElementById("toc-toggle").addEventListener("click", () => {
  const open = document.getElementById("toc-toggle").getAttribute("aria-expanded") !== "true";
  setTocOpen(open);
});

document.getElementById("toc-close").addEventListener("click", () => setTocOpen(false));

document.getElementById("toc-rail").addEventListener("click", () => setTocOpen(true));

document.getElementById("toc-list").addEventListener("click", (e) => {
  const btn = e.target.closest(".toc-item");
  if (!btn) return;
  const turn = Number(btn.getAttribute("data-turn"));
  if (turn) jumpToQuestion(turn);
});

function workspaceQuery(extra) {
  const q = new URLSearchParams(extra || {});
  if (currentSession) q.set("session_id", currentSession);
  else {
    const ws = activeWorkspace();
    if (ws && serverConfig && serverConfig.workspace_editable) {
      q.set("workspace", ws);
    }
  }
  return q.toString();
}

async function refreshWorkspace(path) {
  if (path != null) wsPath = path;
  const listEl = document.getElementById("ws-list");
  const pathEl = document.getElementById("ws-path");
  const upBtn = document.getElementById("ws-up");
  const rootLabel = document.getElementById("ws-root-label");
  if (!listEl) return;
  showWorkspaceBrowse();
  listEl.innerHTML = '<p class="meta">加载中…</p>';
  try {
    const r = await apiFetch(`/api/workspace/list?${workspaceQuery({ path: wsPath })}`);
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "list failed");
    wsPath = data.path || ".";
    wsParent = data.parent;
    if (pathEl) pathEl.textContent = wsPath;
    if (upBtn) upBtn.disabled = !wsParent && wsPath === ".";
    if (rootLabel) rootLabel.textContent = data.root || "";
    if (!data.entries.length) {
      listEl.innerHTML = '<p class="meta">（空目录）</p>';
      return;
    }
    listEl.innerHTML = data.entries
      .map((e) => {
        const kind = e.type === "dir" ? "DIR" : "FILE";
        return `<button type="button" class="ws-item" data-type="${attrEscape(
          e.type
        )}" data-path="${attrEscape(e.path)}">
          <span class="ws-item-kind">${kind}</span>
          <span>${escapeHtml(e.name)}</span>
        </button>`;
      })
      .join("");
  } catch (err) {
    listEl.innerHTML = `<p class="error">${escapeHtml(err.message || err)}</p>`;
  }
}

function showWorkspaceBrowse() {
  applyToolsView(toolsSheetMode === "term" ? "term" : "files");
}

function showWorkspacePreview() {
  applyToolsView("preview");
}

function applyToolsView(view) {
  const card = document.getElementById("tools-sheet-card");
  const files = document.getElementById("tools-files");
  const term = document.getElementById("tools-term");
  const preview = document.getElementById("ws-preview-panel");
  const head = document.getElementById("tools-sheet-head");
  if (!card) return;

  card.classList.remove(
    "is-previewing",
    "is-term-mode",
    "view-files",
    "view-preview",
    "view-term"
  );
  if (view === "files" || view === "preview" || view === "term") {
    card.classList.add(`view-${view}`);
  }
  if (view === "preview") card.classList.add("is-previewing");
  if (view === "term") card.classList.add("is-term-mode");

  if (files) files.hidden = view !== "files";
  if (term) term.hidden = view !== "term";
  if (preview) preview.hidden = view !== "preview";
  if (head) head.hidden = view === "preview";
}

async function previewWorkspaceFile(path) {
  const nameEl = document.getElementById("ws-file-name");
  const preview = document.getElementById("ws-preview");
  showWorkspacePreview();
  if (nameEl) nameEl.textContent = path;
  if (preview) preview.textContent = "读取中…";
  try {
    const r = await apiFetch(`/api/workspace/file?${workspaceQuery({ path })}`);
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "read failed");
    if (preview) preview.textContent = data.content;
  } catch (err) {
    if (preview) preview.textContent = String(err.message || err);
  }
}

function appendTermLine(text) {
  const out = document.getElementById("term-out");
  if (!out) return;
  out.textContent += (out.textContent.endsWith("\n") || !out.textContent ? "" : "\n") + text;
  out.scrollTop = out.scrollHeight;
}

async function runTerminalCommand(command) {
  const cmd = String(command || "").trim();
  if (!cmd) return;
  appendTermLine(`$ ${cmd}`);
  try {
    const r = await apiFetch("/api/workspace/shell", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        command: cmd,
        session_id: currentSession,
        workspace: currentSession ? null : activeWorkspace(),
      }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "shell failed");
    appendTermLine(data.output || "(no output)");
  } catch (err) {
    appendTermLine(`error: ${err.message || err}`);
  }
}

function setToolsSheet(mode) {
  const sheet = document.getElementById("tools-sheet");
  const title = document.getElementById("tools-sheet-title");
  const refreshBtn = document.getElementById("ws-refresh");
  const rootLabel = document.getElementById("ws-root-label");
  const filesBtn = document.getElementById("dock-files-btn");
  const termBtn = document.getElementById("dock-term-btn");

  if (!mode || mode === toolsSheetMode) {
    toolsSheetMode = null;
    if (sheet) sheet.hidden = true;
    applyToolsView(null);
    filesBtn?.classList.remove("is-active");
    termBtn?.classList.remove("is-active");
    filesBtn?.setAttribute("aria-pressed", "false");
    termBtn?.setAttribute("aria-pressed", "false");
    return;
  }

  toolsSheetMode = mode;
  if (sheet) sheet.hidden = false;
  applyToolsView(mode === "term" ? "term" : "files");
  if (title) title.textContent = mode === "files" ? "工作区" : "终端";
  if (refreshBtn) refreshBtn.hidden = mode !== "files";
  if (rootLabel) rootLabel.hidden = mode !== "files";
  filesBtn?.classList.toggle("is-active", mode === "files");
  termBtn?.classList.toggle("is-active", mode === "term");
  filesBtn?.setAttribute("aria-pressed", mode === "files" ? "true" : "false");
  termBtn?.setAttribute("aria-pressed", mode === "term" ? "true" : "false");
  if (mode === "files") refreshWorkspace();
  if (mode === "term") {
    const input = document.getElementById("term-input");
    if (input) input.focus();
  }
}

document.getElementById("dock-files-btn").addEventListener("click", () => setToolsSheet("files"));
document.getElementById("dock-term-btn").addEventListener("click", () => setToolsSheet("term"));
document.getElementById("tools-sheet-close").addEventListener("click", () => setToolsSheet(null));

document.getElementById("ws-refresh").addEventListener("click", () => refreshWorkspace());
document.getElementById("ws-up").addEventListener("click", () => {
  if (wsParent != null) refreshWorkspace(wsParent);
});
document.getElementById("ws-preview-back").addEventListener("click", () => {
  showWorkspaceBrowse();
});
document.getElementById("ws-list").addEventListener("click", (e) => {
  const btn = e.target.closest(".ws-item");
  if (!btn) return;
  document.querySelectorAll(".ws-item.is-active").forEach((el) => el.classList.remove("is-active"));
  btn.classList.add("is-active");
  const type = btn.getAttribute("data-type");
  const path = btn.getAttribute("data-path");
  if (type === "dir") refreshWorkspace(path);
  else previewWorkspaceFile(path);
});

document.getElementById("term-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("term-input");
  const cmd = input.value.trim();
  if (!cmd) return;
  input.value = "";
  await runTerminalCommand(cmd);
  if (toolsSheetMode === "files") refreshWorkspace();
});

document.getElementById("workspace-apply").addEventListener("click", () => {
  applyWorkspace();
});

document.getElementById("workspace-roots").addEventListener("click", (e) => {
  const btn = e.target.closest(".workspace-root-chip");
  if (!btn) return;
  const path = btn.getAttribute("data-path");
  const input = document.getElementById("workspace");
  if (input && path) input.value = path;
  applyWorkspace();
});

document.getElementById("workspace").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    applyWorkspace();
  }
});

(async function boot() {
  // Clear stale login tokens; API falls back to the shared demo guest.
  setAuthSession("", "demo");
  enterAppShell();
  applySidebarCollapsed(localStorage.getItem(SIDEBAR_LS_KEY) === "1");
  setTocOpen(false);
  renderQuestionToc();
  const empty = document.getElementById("trace");
  if (empty && empty.classList.contains("trace-empty") && !empty.querySelector(".welcome-state")) {
    renderWelcomeState();
  }
  await loadServerConfig();
  await refreshCredStatus();
  await loadLlmDefaults();
  updateSettingsToggleLabel();
  await refreshSessionList();
  startSessionListRefresh();
})();

function renderWelcomeState() {
  const trace = document.getElementById("trace");
  if (!trace) return;
  trace.className = "trace-empty";
  trace.innerHTML = `
    <div class="welcome-state">
      <div class="welcome-mark">S</div>
      <h2>你好，我能为你做些什么？</h2>
    </div>`;
}

function applySidebarCollapsed(collapsed) {
  const app = document.getElementById("app-shell");
  const expandBtn = document.getElementById("sidebar-expand-btn");
  if (app) app.classList.toggle("sidebar-collapsed", !!collapsed);
  document.body.classList.toggle("sidebar-collapsed", !!collapsed);
  if (expandBtn) expandBtn.hidden = !collapsed;
  localStorage.setItem(SIDEBAR_LS_KEY, collapsed ? "1" : "0");
}

function setSettingsOpen(open) {
  const panel = document.getElementById("settings-panel");
  const toggle = document.getElementById("settings-toggle");
  if (!panel || !toggle) return;
  panel.hidden = !open;
  toggle.setAttribute("aria-expanded", open ? "true" : "false");
}

function updateSettingsToggleLabel() {
  const label = document.getElementById("settings-toggle-label");
  const useReal = document.getElementById("use-real-llm");
  const modelEl = document.getElementById("llm-model");
  if (!label) return;
  if (useReal && useReal.checked) {
    const m = (modelEl && modelEl.value.trim()) || "Real LLM";
    label.textContent = m.length > 18 ? m.slice(0, 18) + "…" : m;
  } else {
    label.textContent = "Mock";
  }
}

function autoResizeTask() {
  const el = document.getElementById("task");
  if (!el) return;
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 180) + "px";
}

function renderAttachedFiles() {
  const box = document.getElementById("attached-files");
  if (!box) return;
  if (!attachedFiles.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  box.hidden = false;
  box.innerHTML = attachedFiles
    .map((p) => {
      const name = p.split(/[\\/]/).pop() || p;
      return `<span class="attach-chip" title="${attrEscape(p)}">
        <span class="attach-chip-name">${escapeHtml(name)}</span>
        <button type="button" class="attach-chip-remove" data-path="${attrEscape(p)}" aria-label="移除">×</button>
      </span>`;
    })
    .join("");
}

function clearAttachedFiles() {
  attachedFiles = [];
  renderAttachedFiles();
}

function setAttachPopoverOpen(open) {
  const pop = document.getElementById("attach-popover");
  const btn = document.getElementById("dock-attach-btn");
  if (!pop || !btn) return;
  pop.hidden = !open;
  btn.setAttribute("aria-expanded", open ? "true" : "false");
  if (open) loadAttachList(attachPath);
}

async function loadAttachList(path) {
  attachPath = path || ".";
  const listEl = document.getElementById("attach-list");
  const pathEl = document.getElementById("attach-path");
  const upBtn = document.getElementById("attach-up");
  if (!listEl) return;
  listEl.innerHTML = '<p class="meta" style="padding:0.4rem 0.6rem;">加载中…</p>';
  try {
    const r = await apiFetch(`/api/workspace/list?${workspaceQuery({ path: attachPath })}`);
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "list failed");
    attachPath = data.path || ".";
    attachParent = data.parent;
    if (pathEl) pathEl.textContent = attachPath;
    if (upBtn) upBtn.disabled = !attachParent && attachPath === ".";
    if (!data.entries.length) {
      listEl.innerHTML = '<p class="meta" style="padding:0.4rem 0.6rem;">（空目录）</p>';
      return;
    }
    listEl.innerHTML = data.entries
      .map((e) => {
        const isDir = e.type === "dir";
        const selected = !isDir && attachedFiles.includes(e.path);
        return `<button type="button" class="attach-item${selected ? " is-selected" : ""}" data-type="${attrEscape(e.type)}" data-path="${attrEscape(e.path)}">
          <span class="attach-item-kind">${isDir ? "DIR" : "FILE"}</span>
          <span class="attach-item-name">${escapeHtml(e.name)}</span>
          ${selected ? '<span class="attach-item-check">✓</span>' : ""}
        </button>`;
      })
      .join("");
  } catch (err) {
    listEl.innerHTML = `<p class="error" style="padding:0.4rem 0.6rem;">${escapeHtml(err.message || err)}</p>`;
  }
}

function setConsoleOpen(open, persist = true) {
  const drawer = document.getElementById("ops-console");
  const toggle = document.getElementById("console-toggle");
  const app = document.getElementById("app-shell");
  if (!drawer || !toggle || !app) return;
  if (open) {
    const tocDrawer = document.getElementById("toc-drawer");
    const tocToggle = document.getElementById("toc-toggle");
    if (tocDrawer) tocDrawer.hidden = true;
    if (tocToggle) tocToggle.setAttribute("aria-expanded", "false");
    app.classList.remove("toc-open");
    document.body.classList.remove("toc-open");
  }
  drawer.hidden = !open;
  toggle.setAttribute("aria-expanded", open ? "true" : "false");
  app.classList.toggle("console-open", !!open);
  document.body.classList.toggle("console-open", !!open);
  if (persist) localStorage.setItem(OPS_CONSOLE_LS_KEY, open ? "1" : "0");
  if (open) renderOpsConsole(lastEvents, sessionStatus);
}

function maybeAutoOpenConsole() {
  if (window.innerWidth < 1100) return;
  if (localStorage.getItem(OPS_CONSOLE_LS_KEY) === "0") return;
  setConsoleOpen(true, false);
}

function opsCategoryOf(ev) {
  const t = ev && ev.type;
  if (t === "action_proposed" || t === "tool_result") return "tool";
  if (t === "guard_verdict" || t === "hitl_wait" || t === "hitl_decision") return "guard";
  return "meta";
}

function opsMetaFor(ev) {
  const p = (ev && ev.payload) || {};
  switch (ev && ev.type) {
    case "user_message":
      return { tag: "USER", cls: "tag-user", tone: "info", summary: String(p.content || "").replace(/\s+/g, " ").trim() || "用户消息", detail: String(p.content || "") };
    case "step_start":
      return { tag: "THINK", cls: "tag-think", tone: "info", summary: `Turn ${p.turn || "?"} · Step ${p.step || "?"}`, detail: "" };
    case "action_proposed":
      return { tag: "CALL", cls: "tag-call", tone: "info", summary: `${p.tool || "tool"} ${p.args && (p.args.path || p.args.command) ? String(p.args.path || p.args.command) : ""}`.trim(), detail: JSON.stringify(p.args || {}, null, 2) };
    case "guard_verdict": {
      const k = p.kind || "allow";
      const cls = k === "deny" ? "tag-guard-deny" : "tag-guard";
      const tone = k === "deny" ? "bad" : k === "ask" ? "warn" : "ok";
      return { tag: `GUARD:${String(k).toUpperCase()}`, cls, tone, summary: p.reason || k, detail: JSON.stringify(p, null, 2) };
    }
    case "hitl_wait":
      return { tag: "HITL:WAIT", cls: "tag-hitl", tone: "warn", summary: `等待批准 · ${p.tool || "tool"}`, detail: JSON.stringify(p.args || {}, null, 2) };
    case "hitl_decision": {
      const st = p.status || "";
      const tone = st === "approved" ? "ok" : "bad";
      return { tag: "HITL", cls: "tag-hitl", tone, summary: `决策: ${st}`, detail: JSON.stringify(p, null, 2) };
    }
    case "tool_result": {
      const text = String(p.result || "");
      const bad = (p.tool === "run_shell" || p.tool === "shell") && /exit_code:\s*(?!0\b)\d+/.test(text);
      return { tag: "RESULT", cls: "tag-result", tone: bad ? "bad" : "ok", summary: `${p.tool || "tool"} ${bad ? "失败" : "返回"}`, detail: text.slice(0, 4000) };
    }
    case "context_compacted":
      return { tag: "COMPACT", cls: "tag-compact", tone: "info", summary: `节省 ${Number(p.tokens_saved || 0)} tokens`, detail: JSON.stringify(p, null, 2) };
    case "done":
      return { tag: "DONE", cls: "tag-done", tone: "ok", summary: "任务完成", detail: String(p.content || "").slice(0, 2000) };
    case "cancelled":
      return { tag: "PAUSED", cls: "tag-guard", tone: "warn", summary: p.reason || "已暂停", detail: "" };
    case "error":
      return { tag: "ERROR", cls: "tag-err", tone: "bad", summary: String(p.reason || "出错").replace(/\s+/g, " ").trim(), detail: String(p.reason || "") };
    default:
      return { tag: String((ev && ev.type) || "EVENT").toUpperCase(), cls: "tag-user", tone: "info", summary: String((ev && ev.type) || ""), detail: JSON.stringify(p, null, 2) };
  }
}

function renderOpsConsole(events, status) {
  const stream = document.getElementById("ops-stream");
  const countEl = document.getElementById("console-count");
  const statusEl = document.getElementById("ops-status");
  const liveDot = document.getElementById("ops-live-dot");
  const toggleBtn = document.getElementById("console-toggle");
  const list = events || [];
  const busy = status === "running" || status === "waiting_hitl";

  if (countEl) {
    countEl.textContent = list.length ? String(list.length) : "";
    countEl.hidden = !list.length;
  }
  if (statusEl) {
    const labelMap = { running: "运行中", waiting_hitl: "待批准", done: "完成", failed: "失败", cancelled: "已暂停" };
    statusEl.textContent = status ? (labelMap[status] || status) : "待命";
    statusEl.classList.toggle("is-busy", busy);
  }
  if (liveDot) liveDot.classList.toggle("is-busy", busy);
  if (toggleBtn) toggleBtn.classList.toggle("is-live", busy);

  if (!stream) return;
  const filtered = list
    .map((ev, idx) => ({ ev, seq: idx + 1 }))
    .filter(({ ev }) => opsFilter === "all" || opsCategoryOf(ev) === opsFilter);

  if (!filtered.length && !busy) {
    stream.innerHTML = `<p class="ops-empty">${list.length ? "当前筛选下暂无事件。" : "发送任务后，这里会实时显示模型的操作流。"}</p>`;
    return;
  }

  const nearBottom = stream.scrollHeight - stream.scrollTop - stream.clientHeight < 64;
  const rows = filtered.map(({ ev, seq }) => {
    const m = opsMetaFor(ev);
    const hasDetail = !!m.detail;
    const detailHtml = hasDetail
      ? `<details class="ops-detail"><summary>详情</summary><pre class="ops-pre">${escapeHtml(m.detail)}</pre></details>`
      : "";
    return `<div class="ops-row tone-${m.tone}">
      <div class="ops-row-head">
        <span class="ops-tag ${m.cls}">${escapeHtml(m.tag)}</span>
        <span class="ops-summary" title="${attrEscape(m.summary)}">${escapeHtml(m.summary)}</span>
        <span class="ops-seq">#${seq}</span>
      </div>
      ${detailHtml}
    </div>`;
  });

  if (busy) {
    rows.push(`<div class="ops-live-row">${status === "waiting_hitl" ? "⏸ 等待人工审批…" : "● 正在执行下一步…"}</div>`);
  }
  stream.innerHTML = rows.join("");
  if (nearBottom) stream.scrollTop = stream.scrollHeight;
}

document.getElementById("console-toggle")?.addEventListener("click", () => {
  const drawer = document.getElementById("ops-console");
  setConsoleOpen(drawer ? drawer.hidden : true);
});
document.getElementById("ops-close")?.addEventListener("click", () => setConsoleOpen(false));
document.querySelectorAll(".ops-filter").forEach((btn) => {
  btn.addEventListener("click", () => {
    opsFilter = btn.getAttribute("data-filter") || "all";
    document.querySelectorAll(".ops-filter").forEach((el) => {
      el.classList.toggle("is-active", el === btn);
    });
    renderOpsConsole(lastEvents, sessionStatus);
  });
});

document.getElementById("sidebar-collapse-btn")?.addEventListener("click", () => applySidebarCollapsed(true));
document.getElementById("sidebar-expand-btn")?.addEventListener("click", () => applySidebarCollapsed(false));

document.getElementById("settings-toggle")?.addEventListener("click", () => {
  const panel = document.getElementById("settings-panel");
  setSettingsOpen(panel ? panel.hidden : true);
});
document.getElementById("settings-close")?.addEventListener("click", () => setSettingsOpen(false));
document.getElementById("use-real-llm")?.addEventListener("change", updateSettingsToggleLabel);
document.getElementById("llm-model")?.addEventListener("input", updateSettingsToggleLabel);

document.getElementById("dock-attach-btn")?.addEventListener("click", () => {
  const pop = document.getElementById("attach-popover");
  setAttachPopoverOpen(pop ? pop.hidden : true);
});
document.getElementById("attach-close")?.addEventListener("click", () => setAttachPopoverOpen(false));
document.getElementById("attach-up")?.addEventListener("click", () => {
  if (attachParent != null) loadAttachList(attachParent);
});
document.getElementById("attach-list")?.addEventListener("click", (e) => {
  const btn = e.target.closest(".attach-item");
  if (!btn) return;
  const type = btn.getAttribute("data-type");
  const path = btn.getAttribute("data-path");
  if (!path) return;
  if (type === "dir") {
    loadAttachList(path);
    return;
  }
  const idx = attachedFiles.indexOf(path);
  if (idx >= 0) attachedFiles.splice(idx, 1);
  else attachedFiles.push(path);
  renderAttachedFiles();
  loadAttachList(attachPath);
});
document.getElementById("attached-files")?.addEventListener("click", (e) => {
  const btn = e.target.closest(".attach-chip-remove");
  if (!btn) return;
  const path = btn.getAttribute("data-path");
  attachedFiles = attachedFiles.filter((p) => p !== path);
  renderAttachedFiles();
  const pop = document.getElementById("attach-popover");
  if (pop && !pop.hidden) loadAttachList(attachPath);
});

document.getElementById("task")?.addEventListener("input", autoResizeTask);
document.getElementById("task")?.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    const form = document.getElementById("task-form");
    if (form && typeof form.requestSubmit === "function") form.requestSubmit();
  }
});

document.addEventListener("click", (e) => {
  const settingsPanel = document.getElementById("settings-panel");
  const settingsToggle = document.getElementById("settings-toggle");
  if (
    settingsPanel &&
    !settingsPanel.hidden &&
    !settingsPanel.contains(e.target) &&
    !settingsToggle?.contains(e.target)
  ) {
    setSettingsOpen(false);
  }
  const attachPop = document.getElementById("attach-popover");
  const attachBtn = document.getElementById("dock-attach-btn");
  if (
    attachPop &&
    !attachPop.hidden &&
    !attachPop.contains(e.target) &&
    !attachBtn?.contains(e.target)
  ) {
    setAttachPopoverOpen(false);
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const hitlOverlay = document.getElementById("hitl-overlay");
  if (hitlOverlay && !hitlOverlay.hidden) return;
  const settingsPanel = document.getElementById("settings-panel");
  if (settingsPanel && !settingsPanel.hidden) setSettingsOpen(false);
  const attachPop = document.getElementById("attach-popover");
  if (attachPop && !attachPop.hidden) setAttachPopoverOpen(false);
});

document.addEventListener("click", (e) => {
  const btn = e.target.closest(".copy-btn");
  if (!btn) return;
  e.preventDefault();
  e.stopPropagation();
  const direct = btn.getAttribute("data-copy-text");
  const targetId = btn.getAttribute("data-copy-target");
  const fromEl = targetId ? document.getElementById(targetId) : null;
  let text = direct || (fromEl ? fromEl.textContent : "") || "";
  if (fromEl && fromEl.classList.contains("shell")) {
    text = text.replace(/^\$\s?/, "");
  }
  const label = btn.textContent;
  navigator.clipboard.writeText(text).then(
    () => {
      btn.textContent = "已复制";
      setTimeout(() => {
        btn.textContent = label;
      }, 1200);
    },
    () => {
      btn.textContent = "复制失败";
      setTimeout(() => {
        btn.textContent = label;
      }, 1200);
    }
  );
});
