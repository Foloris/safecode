"""Simple web server providing a kanban board UI for boardkit.

Uses only Python standard library (http.server).
Start with: python -m boardkit.web [--port 8080] [--data-file path]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, parse_qs

from .service import Service, NotFoundError
from .store import Store

HERE = os.path.dirname(os.path.abspath(__file__))

# ── HTML template (single-page kanban UI) ─────────────────────────────

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>boardkit 看板</title>
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f0f2f5; color: #333; min-height: 100vh; }
.header { background: #1a73e8; color: #fff; padding: 16px 24px; display: flex; align-items: center; justify-content: space-between; }
.header h1 { font-size: 20px; font-weight: 600; }
.header .board-selector { display: flex; align-items: center; gap: 12px; }
.header select { padding: 6px 12px; border-radius: 6px; border: none; font-size: 14px; }
.header .btn { background: rgba(255,255,255,0.2); color: #fff; border: 1px solid rgba(255,255,255,0.3); padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: 13px; }
.header .btn:hover { background: rgba(255,255,255,0.3); }
.actions { padding: 12px 24px; background: #fff; border-bottom: 1px solid #e0e0e0; display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.actions input, .actions select { padding: 6px 10px; border: 1px solid #ccc; border-radius: 6px; font-size: 13px; }
.actions .btn { background: #1a73e8; color: #fff; border: none; padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: 13px; }
.actions .btn:hover { background: #1557b0; }
.actions .btn-secondary { background: #5f6368; }
.actions .btn-secondary:hover { background: #4a4d52; }
.actions .btn-danger { background: #d93025; }
.actions .btn-danger:hover { background: #b3261e; }
.board-container { display: flex; gap: 16px; padding: 20px 24px; overflow-x: auto; min-height: calc(100vh - 140px); align-items: flex-start; }
.column { background: #ebecf0; border-radius: 10px; min-width: 280px; max-width: 320px; flex-shrink: 0; display: flex; flex-direction: column; }
.column-header { padding: 12px 14px 8px; font-weight: 600; font-size: 14px; color: #172b4d; display: flex; justify-content: space-between; align-items: center; }
.column-header .card-count { background: #dfe1e6; border-radius: 12px; padding: 1px 8px; font-size: 12px; color: #5e6c84; }
.column-body { padding: 4px 8px 8px; min-height: 60px; }
.card { background: #fff; border-radius: 8px; padding: 10px 12px; margin-bottom: 8px; box-shadow: 0 1px 2px rgba(0,0,0,0.1); cursor: pointer; transition: box-shadow 0.15s; }
.card:hover { box-shadow: 0 3px 8px rgba(0,0,0,0.15); }
.card-title { font-size: 14px; font-weight: 500; margin-bottom: 4px; word-break: break-word; }
.card-body { font-size: 12px; color: #5e6c84; margin-bottom: 4px; white-space: pre-wrap; word-break: break-word; }
.card-labels { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 4px; }
.card-label { background: #e8f0fe; color: #1a73e8; font-size: 11px; padding: 1px 6px; border-radius: 4px; }
.card-archived { opacity: 0.5; text-decoration: line-through; }
.card-actions { display: flex; gap: 6px; margin-top: 6px; }
.card-actions button { background: none; border: 1px solid #ddd; border-radius: 4px; padding: 2px 8px; font-size: 11px; cursor: pointer; }
.card-actions button:hover { background: #f0f0f0; }
.modal-overlay { display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.4); z-index: 1000; align-items: center; justify-content: center; }
.modal-overlay.active { display: flex; }
.modal { background: #fff; border-radius: 12px; padding: 24px; min-width: 360px; max-width: 480px; box-shadow: 0 8px 32px rgba(0,0,0,0.2); }
.modal h2 { margin-bottom: 16px; font-size: 18px; }
.modal label { display: block; font-size: 13px; font-weight: 500; margin-bottom: 4px; }
.modal input, .modal textarea, .modal select { width: 100%; padding: 8px 10px; border: 1px solid #ccc; border-radius: 6px; font-size: 13px; margin-bottom: 12px; }
.modal textarea { min-height: 60px; resize: vertical; }
.modal .btn-row { display: flex; gap: 8px; justify-content: flex-end; }
.modal .btn-row .btn { padding: 8px 20px; border-radius: 6px; cursor: pointer; font-size: 13px; }
.toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); background: #323232; color: #fff; padding: 10px 24px; border-radius: 8px; font-size: 13px; z-index: 2000; display: none; }
.toast.show { display: block; animation: fadeIn 0.2s; }
@keyframes fadeIn { from { opacity: 0; transform: translateX(-50%) translateY(10px); } to { opacity: 1; transform: translateX(-50%) translateY(0); } }
.empty-state { padding: 20px; text-align: center; color: #999; font-size: 13px; }
</style>
</head>
<body>
<div class="header">
  <h1>📋 boardkit 看板</h1>
  <div class="board-selector">
    <select id="boardSelect" onchange="loadBoard()"></select>
    <button class="btn" onclick="showCreateBoard()">+ 新建看板</button>
    <button class="btn" onclick="showAddColumn()">+ 添加列</button>
  </div>
</div>
<div class="actions">
  <input id="searchInput" placeholder="搜索卡片..." onkeydown="if(event.key==='Enter')searchCards()">
  <button class="btn" onclick="searchCards()">🔍 搜索</button>
  <button class="btn btn-secondary" onclick="loadBoard()">↻ 刷新</button>
  <label style="font-size:13px;display:flex;align-items:center;gap:4px">
    <input type="checkbox" id="showArchived" onchange="loadBoard()"> 显示已归档
  </label>
</div>
<div class="board-container" id="boardContainer">
  <div class="empty-state">请先选择一个看板</div>
</div>

<!-- Modal -->
<div class="modal-overlay" id="modalOverlay">
  <div class="modal" id="modalContent"></div>
</div>
<div class="toast" id="toast"></div>

<script>
let currentBoard = null;
let boards = [];

function toast(msg) { const t=document.getElementById('toast'); t.textContent=msg; t.classList.add('show'); setTimeout(()=>t.classList.remove('show'),2500); }

async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (body) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  const res = await fetch('/api' + path, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Request failed');
  return data;
}

async function loadBoards() {
  const data = await api('GET', '/boards');
  boards = data.boards;
  const sel = document.getElementById('boardSelect');
  sel.innerHTML = boards.map(b => `<option value="${b.id}">${b.name}</option>`).join('');
  if (boards.length > 0) {
    if (!currentBoard || !boards.find(b=>b.id===currentBoard.id)) {
      currentBoard = boards[0];
      sel.value = currentBoard.id;
    } else {
      sel.value = currentBoard.id;
    }
    loadBoard();
  } else {
    document.getElementById('boardContainer').innerHTML = '<div class="empty-state">暂无看板，请点击「+ 新建看板」</div>';
  }
}

async function loadBoard() {
  const sel = document.getElementById('boardSelect');
  if (!sel.value) return;
  currentBoard = boards.find(b => b.id === sel.value);
  if (!currentBoard) return;
  const data = await api('GET', `/boards/${currentBoard.id}`);
  currentBoard = data.board;
  renderBoard(currentBoard);
}

function renderBoard(board) {
  const container = document.getElementById('boardContainer');
  const showArchived = document.getElementById('showArchived').checked;
  container.innerHTML = '';
  if (!board.columns || board.columns.length === 0) {
    container.innerHTML = '<div class="empty-state">暂无列，请点击「+ 添加列」</div>';
    return;
  }
  board.columns.forEach(col => {
    const div = document.createElement('div');
    div.className = 'column';
    const cardIds = col.card_ids || [];
    const cards = cardIds.map(id => board.cards && board.cards[id]).filter(c => c && (showArchived || !c.archived));
    div.innerHTML = `
      <div class="column-header">
        <span>${escapeHtml(col.name)}</span>
        <span class="card-count">${cards.length}</span>
      </div>
      <div class="column-body" data-column-id="${col.id}">
        ${cards.length === 0 ? '<div class="empty-state">空</div>' : cards.map(c => renderCard(c)).join('')}
      </div>
    `;
    container.appendChild(div);
  });
}

function renderCard(card) {
  const labels = (card.labels || []).map(l => `<span class="card-label">${escapeHtml(l)}</span>`).join('');
  const archivedClass = card.archived ? 'card-archived' : '';
  return `
    <div class="card ${archivedClass}" data-card-id="${card.id}" ondblclick="showEditCard('${card.id}')">
      <div class="card-title">${escapeHtml(card.title)}</div>
      ${card.body ? `<div class="card-body">${escapeHtml(card.body)}</div>` : ''}
      ${labels ? `<div class="card-labels">${labels}</div>` : ''}
      <div class="card-actions">
        <button onclick="event.stopPropagation();showMoveCard('${card.id}')">移动</button>
        <button onclick="event.stopPropagation();${card.archived ? 'restoreCard' : 'archiveCard'}('${card.id}')">${card.archived ? '恢复' : '归档'}</button>
      </div>
    </div>
  `;
}

function escapeHtml(s) { if (!s) return ''; return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

// Search
async function searchCards() {
  const q = document.getElementById('searchInput').value.trim();
  if (!q || !currentBoard) return;
  const data = await api('GET', `/boards/${currentBoard.id}/search?q=${encodeURIComponent(q)}`);
  const board = currentBoard;
  board.cards = {};
  (data.cards || []).forEach(c => { board.cards[c.id] = c; });
  // highlight matched columns
  renderBoard(board);
  toast(`找到 ${data.cards ? data.cards.length : 0} 个结果`);
}

// Create board
async function showCreateBoard() {
  showModal(`
    <h2>新建看板</h2>
    <label>看板名称</label>
    <input id="newBoardName" placeholder="输入看板名称">
    <div class="btn-row">
      <button class="btn btn-secondary" onclick="closeModal()">取消</button>
      <button class="btn" onclick="createBoard()">创建</button>
    </div>
  `);
}
async function createBoard() {
  const name = document.getElementById('newBoardName').value.trim();
  if (!name) return toast('请输入名称');
  await api('POST', '/boards', { name });
  closeModal();
  toast('看板已创建');
  await loadBoards();
}

// Add column
async function showAddColumn() {
  if (!currentBoard) return toast('请先选择看板');
  showModal(`
    <h2>添加列</h2>
    <label>列名称</label>
    <input id="newColName" placeholder="如：待办、进行中">
    <div class="btn-row">
      <button class="btn btn-secondary" onclick="closeModal()">取消</button>
      <button class="btn" onclick="addColumn()">添加</button>
    </div>
  `);
}
async function addColumn() {
  const name = document.getElementById('newColName').value.trim();
  if (!name) return toast('请输入名称');
  await api('POST', `/boards/${currentBoard.id}/columns`, { name });
  closeModal();
  toast('列已添加');
  await loadBoard();
}

// Add card
function showAddCard(columnId) {
  showModal(`
    <h2>新建卡片</h2>
    <label>标题</label>
    <input id="newCardTitle" placeholder="卡片标题">
    <label>正文</label>
    <textarea id="newCardBody" placeholder="可选"></textarea>
    <label>标签（逗号分隔）</label>
    <input id="newCardLabels" placeholder="如: bug, urgent">
    <div class="btn-row">
      <button class="btn btn-secondary" onclick="closeModal()">取消</button>
      <button class="btn" onclick="addCard('${columnId}')">创建</button>
    </div>
  `);
}
async function addCard(columnId) {
  const title = document.getElementById('newCardTitle').value.trim();
  if (!title) return toast('请输入标题');
  const body = document.getElementById('newCardBody').value;
  const labels = document.getElementById('newCardLabels').value.split(',').map(s=>s.trim()).filter(Boolean);
  await api('POST', `/boards/${currentBoard.id}/cards`, { column_id: columnId, title, body, labels });
  closeModal();
  toast('卡片已创建');
  await loadBoard();
}

// Edit card
async function showEditCard(cardId) {
  if (!currentBoard || !currentBoard.cards) return;
  const card = currentBoard.cards[cardId];
  if (!card) return;
  showModal(`
    <h2>编辑卡片</h2>
    <label>标题</label>
    <input id="editCardTitle" value="${escapeHtml(card.title)}">
    <label>正文</label>
    <textarea id="editCardBody">${escapeHtml(card.body)}</textarea>
    <label>标签（逗号分隔）</label>
    <input id="editCardLabels" value="${(card.labels||[]).join(', ')}">
    <div class="btn-row">
      <button class="btn btn-secondary" onclick="closeModal()">取消</button>
      <button class="btn btn-danger" onclick="deleteCard('${cardId}')">删除</button>
      <button class="btn" onclick="editCard('${cardId}')">保存</button>
    </div>
  `);
}
async function editCard(cardId) {
  const title = document.getElementById('editCardTitle').value.trim();
  if (!title) return toast('请输入标题');
  const body = document.getElementById('editCardBody').value;
  const labels = document.getElementById('editCardLabels').value.split(',').map(s=>s.trim()).filter(Boolean);
  await api('PUT', `/boards/${currentBoard.id}/cards/${cardId}`, { title, body, labels });
  closeModal();
  toast('卡片已更新');
  await loadBoard();
}

// Move card
async function showMoveCard(cardId) {
  if (!currentBoard) return;
  const cols = currentBoard.columns || [];
  const options = cols.map(c => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join('');
  showModal(`
    <h2>移动卡片</h2>
    <label>目标列</label>
    <select id="moveTargetCol">${options}</select>
    <label>位置索引（0=最前，留空=最后）</label>
    <input id="moveIndex" type="number" min="0" placeholder="留空即末尾">
    <div class="btn-row">
      <button class="btn btn-secondary" onclick="closeModal()">取消</button>
      <button class="btn" onclick="moveCard('${cardId}')">移动</button>
    </div>
  `);
}
async function moveCard(cardId) {
  const toColumn = document.getElementById('moveTargetCol').value;
  const idx = document.getElementById('moveIndex').value;
  const body = { to_column: toColumn };
  if (idx !== '') body.index = parseInt(idx);
  await api('PUT', `/boards/${currentBoard.id}/cards/${cardId}/move`, body);
  closeModal();
  toast('卡片已移动');
  await loadBoard();
}

async function archiveCard(cardId) {
  await api('PUT', `/boards/${currentBoard.id}/cards/${cardId}/archive`);
  toast('卡片已归档');
  await loadBoard();
}
async function restoreCard(cardId) {
  await api('PUT', `/boards/${currentBoard.id}/cards/${cardId}/restore`);
  toast('卡片已恢复');
  await loadBoard();
}
async function deleteCard(cardId) {
  if (!confirm('确认删除此卡片？')) return;
  await api('DELETE', `/boards/${currentBoard.id}/cards/${cardId}`);
  closeModal();
  toast('卡片已删除');
  await loadBoard();
}

// Modal helpers
function showModal(html) {
  document.getElementById('modalContent').innerHTML = html;
  document.getElementById('modalOverlay').classList.add('active');
}
function closeModal() {
  document.getElementById('modalOverlay').classList.remove('active');
}
document.getElementById('modalOverlay').addEventListener('click', function(e) {
  if (e.target === this) closeModal();
});

// Init
loadBoards();
</script>
</body>
</html>"""


class KanbanHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the kanban API."""

    def __init__(self, *args: Any, service: Service, **kwargs: Any) -> None:
        self.service = service
        super().__init__(*args, **kwargs)

    def _send_json(self, data: Any, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))

    def _send_html(self, html: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def _send_error(self, status: int, msg: str) -> None:
        self._send_json({"error": msg}, status)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _parse_path(self) -> tuple:
        parsed = urlparse(self.path)
        return parsed.path, parse_qs(parsed.query)

    def do_GET(self) -> None:
        path, qs = self._parse_path()
        try:
            if path == "/" or path == "/index.html":
                return self._send_html(HTML)
            elif path == "/api/boards":
                boards = self.service.list_boards()
                self._send_json({"boards": [b.to_dict() for b in boards]})
            elif path.startswith("/api/boards/") and path.endswith("/search"):
                # /api/boards/<id>/search?q=...
                board_id = path.split("/")[3]
                q = qs.get("q", [""])[0]
                cards = self.service.search_cards(board_id, q, include_archived=True)
                self._send_json({"cards": [c.to_dict() for c in cards]})
            elif path.startswith("/api/boards/"):
                board_id = path.split("/")[3]
                board = self.service.get_board(board_id)
                self._send_json({"board": board.to_dict()})
            else:
                self._send_error(404, "Not found")
        except NotFoundError as e:
            self._send_error(404, str(e))
        except Exception as e:
            self._send_error(500, str(e))

    def do_POST(self) -> None:
        path, _ = self._parse_path()
        try:
            body = self._read_body()
            if path == "/api/boards":
                board = self.service.create_board(body.get("name", ""))
                self._send_json({"board": board.to_dict()}, 201)
            elif path.startswith("/api/boards/") and path.endswith("/columns"):
                board_id = path.split("/")[3]
                col = self.service.add_column(board_id, body.get("name", ""))
                self._send_json({"column": col.to_dict()}, 201)
            elif path.startswith("/api/boards/") and path.endswith("/cards"):
                board_id = path.split("/")[3]
                card = self.service.add_card(
                    board_id,
                    body.get("column_id", ""),
                    body.get("title", ""),
                    body.get("body", ""),
                    body.get("labels", []),
                )
                self._send_json({"card": card.to_dict()}, 201)
            else:
                self._send_error(404, "Not found")
        except NotFoundError as e:
            self._send_error(404, str(e))
        except Exception as e:
            self._send_error(500, str(e))

    def do_PUT(self) -> None:
        path, _ = self._parse_path()
        try:
            body = self._read_body()
            parts = path.split("/")
            # /api/boards/<id>/cards/<card_id>/move|archive|restore
            if len(parts) >= 7 and parts[4] == "cards":
                board_id = parts[3]
                card_id = parts[5]
                action = parts[6]
                if action == "move":
                    self.service.move_card(
                        board_id, card_id,
                        body.get("to_column", ""),
                        body.get("index"),
                    )
                    self._send_json({"ok": True})
                elif action == "archive":
                    card = self.service.archive_card(board_id, card_id)
                    self._send_json({"card": card.to_dict()})
                elif action == "restore":
                    card = self.service.restore_card(board_id, card_id)
                    self._send_json({"card": card.to_dict()})
                else:
                    self._send_error(400, f"Unknown action: {action}")
            # /api/boards/<id>/cards/<card_id> (edit)
            elif len(parts) == 6 and parts[4] == "cards":
                board_id = parts[3]
                card_id = parts[5]
                card = self.service.edit_card(
                    board_id, card_id,
                    title=body.get("title"),
                    body=body.get("body"),
                    labels=body.get("labels"),
                )
                self._send_json({"card": card.to_dict()})
            else:
                self._send_error(404, "Not found")
        except NotFoundError as e:
            self._send_error(404, str(e))
        except Exception as e:
            self._send_error(500, str(e))

    def do_DELETE(self) -> None:
        path, _ = self._parse_path()
        try:
            parts = path.split("/")
            if len(parts) == 6 and parts[4] == "cards":
                board_id = parts[3]
                card_id = parts[5]
                # soft-delete via archive
                self.service.archive_card(board_id, card_id)
                self._send_json({"ok": True})
            elif len(parts) == 4:
                board_id = parts[3]
                self.service.delete_board(board_id)
                self._send_json({"ok": True})
            else:
                self._send_error(404, "Not found")
        except NotFoundError as e:
            self._send_error(404, str(e))
        except Exception as e:
            self._send_error(500, str(e))

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write("[boardkit] %s\n" % (format % args))


def create_handler_factory(service: Service):
    """Create a handler class bound to the given service."""

    class Handler(KanbanHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, service=service, **kwargs)

    return Handler


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="boardkit web UI")
    parser.add_argument("--port", type=int, default=8080, help="Port to listen on")
    parser.add_argument("--data-file", default=None, help="Path to data JSON file")
    args = parser.parse_args(argv)

    store = Store(args.data_file) if args.data_file else Store()
    service = Service(store)
    handler_factory = create_handler_factory(service)

    server = HTTPServer(("0.0.0.0", args.port), handler_factory)
    print(f"boardkit web UI running at http://localhost:{args.port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())