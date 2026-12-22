from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).isoformat()


def default_data_dir() -> Path:
    return Path.home() / ".safecode"


@dataclass
class UserRecord:
    id: str
    username: str


@dataclass
class SessionRecord:
    id: str
    user_id: str
    title: str
    task: str
    workspace: str
    status: str
    llm_mode: str
    model: str
    base_url: str
    mode: str
    created_at: str
    updated_at: str
    event_count: int = 0
    meta: dict[str, Any] | None = None


@dataclass
class SessionBundle:
    session: SessionRecord
    events: list[dict[str, Any]]
    messages: list[dict[str, Any]]


class PersistStore:
    """SQLite-backed users, tokens, and full session traces."""

    TOKEN_DAYS = 30
    PBKDF2_ROUNDS = 120_000

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "harness.db"
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tokens (
                    token TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    task TEXT NOT NULL,
                    workspace TEXT NOT NULL,
                    status TEXT NOT NULL,
                    llm_mode TEXT NOT NULL,
                    model TEXT NOT NULL DEFAULT '',
                    base_url TEXT NOT NULL DEFAULT '',
                    mode TEXT NOT NULL DEFAULT 'local',
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    idx INTEGER NOT NULL,
                    type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    PRIMARY KEY (session_id, idx)
                );
                CREATE TABLE IF NOT EXISTS messages (
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    idx INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    PRIMARY KEY (session_id, idx)
                );
                CREATE TABLE IF NOT EXISTS hitl_decisions (
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    action_id TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    args_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    decided_by TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    decided_at TEXT,
                    PRIMARY KEY (session_id, action_id)
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user
                    ON sessions(user_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_tokens_user ON tokens(user_id);
                CREATE INDEX IF NOT EXISTS idx_hitl_session
                    ON hitl_decisions(session_id, created_at);
                """
            )

    def _hash_password(self, password: str, salt: bytes) -> str:
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            self.PBKDF2_ROUNDS,
        )
        return digest.hex()

    def ensure_user(self, username: str, password: str) -> UserRecord:
        """Create user if missing; return existing record when username already exists."""
        username = username.strip()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, username FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if row is not None:
            return UserRecord(id=row["id"], username=row["username"])
        return self.create_user(username, password)

    def create_user(self, username: str, password: str) -> UserRecord:
        username = username.strip()
        if not username or len(username) < 3 or len(username) > 32:
            raise ValueError("用户名长度需为 3–32 个字符")
        if not all(c.isalnum() or c in "._-" for c in username):
            raise ValueError("用户名仅允许字母、数字、._-")
        if len(password) < 4:
            raise ValueError("密码至少 4 个字符")
        user_id = str(uuid.uuid4())
        salt = secrets.token_bytes(16)
        pw_hash = self._hash_password(password, salt)
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO users (id, username, password_hash, salt, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (user_id, username, pw_hash, salt.hex(), _iso()),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("用户名已存在") from exc
        return UserRecord(id=user_id, username=username)

    def verify_user(self, username: str, password: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, username, password_hash, salt FROM users WHERE username = ?",
                (username.strip(),),
            ).fetchone()
        if row is None:
            return None
        salt = bytes.fromhex(row["salt"])
        if not secrets.compare_digest(
            self._hash_password(password, salt), row["password_hash"]
        ):
            return None
        return UserRecord(id=row["id"], username=row["username"])

    def issue_token(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        now = _utc_now()
        expires = now + timedelta(days=self.TOKEN_DAYS)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tokens (token, user_id, created_at, expires_at) "
                "VALUES (?, ?, ?, ?)",
                (token, user_id, _iso(now), _iso(expires)),
            )
        return token

    def revoke_token(self, token: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM tokens WHERE token = ?", (token,))

    def user_from_token(self, token: str | None) -> UserRecord | None:
        if not token:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT t.token, t.expires_at, u.id, u.username "
                "FROM tokens t JOIN users u ON u.id = t.user_id "
                "WHERE t.token = ?",
                (token,),
            ).fetchone()
        if row is None:
            return None
        expires = datetime.fromisoformat(row["expires_at"])
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < _utc_now():
            self.revoke_token(token)
            return None
        return UserRecord(id=row["id"], username=row["username"])

    def upsert_session(
        self,
        *,
        session_id: str,
        user_id: str,
        title: str,
        task: str,
        workspace: str,
        status: str,
        llm_mode: str,
        model: str = "",
        base_url: str = "",
        mode: str = "local",
        created_at: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        now = _iso()
        created = created_at or now
        meta_json = json.dumps(meta or {}, ensure_ascii=False)
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE sessions SET title=?, task=?, workspace=?, status=?, "
                    "llm_mode=?, model=?, base_url=?, mode=?, meta_json=?, updated_at=? "
                    "WHERE id=? AND user_id=?",
                    (
                        title,
                        task,
                        workspace,
                        status,
                        llm_mode,
                        model,
                        base_url,
                        mode,
                        meta_json,
                        now,
                        session_id,
                        user_id,
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO sessions "
                    "(id, user_id, title, task, workspace, status, llm_mode, model, "
                    "base_url, mode, meta_json, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        session_id,
                        user_id,
                        title,
                        task,
                        workspace,
                        status,
                        llm_mode,
                        model,
                        base_url,
                        mode,
                        meta_json,
                        created,
                        now,
                    ),
                )

    def replace_events(self, session_id: str, events: list[dict[str, Any]]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM events WHERE session_id = ?", (session_id,))
            conn.executemany(
                "INSERT INTO events (session_id, idx, type, payload_json, ts) "
                "VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        session_id,
                        i,
                        e["type"],
                        json.dumps(e.get("payload") or {}, ensure_ascii=False),
                        e.get("ts") or _iso(),
                    )
                    for i, e in enumerate(events)
                ],
            )
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (_iso(), session_id),
            )

    def replace_messages(self, session_id: str, messages: list[dict[str, Any]]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            conn.executemany(
                "INSERT INTO messages (session_id, idx, role, content_json) "
                "VALUES (?, ?, ?, ?)",
                [
                    (
                        session_id,
                        i,
                        m.get("role") or "user",
                        json.dumps(m, ensure_ascii=False),
                    )
                    for i, m in enumerate(messages)
                ],
            )

    def update_session_status(
        self, session_id: str, user_id: str, status: str
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET status = ?, updated_at = ? "
                "WHERE id = ? AND user_id = ?",
                (status, _iso(), session_id, user_id),
            )

    def list_sessions(self, user_id: str) -> list[SessionRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT s.*, "
                "(SELECT COUNT(*) FROM events e WHERE e.session_id = s.id) AS event_count "
                "FROM sessions s WHERE s.user_id = ? ORDER BY s.created_at DESC",
                (user_id,),
            ).fetchall()
        return [self._row_to_session(r) for r in rows]

    def get_session(self, session_id: str, user_id: str) -> SessionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT s.*, "
                "(SELECT COUNT(*) FROM events e WHERE e.session_id = s.id) AS event_count "
                "FROM sessions s WHERE s.id = ? AND s.user_id = ?",
                (session_id, user_id),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_session(row)

    def load_session_bundle(
        self, session_id: str, user_id: str
    ) -> SessionBundle | None:
        session = self.get_session(session_id, user_id)
        if session is None:
            return None
        with self._connect() as conn:
            event_rows = conn.execute(
                "SELECT type, payload_json, ts FROM events "
                "WHERE session_id = ? ORDER BY idx ASC",
                (session_id,),
            ).fetchall()
            msg_rows = conn.execute(
                "SELECT content_json FROM messages "
                "WHERE session_id = ? ORDER BY idx ASC",
                (session_id,),
            ).fetchall()
        events = [
            {
                "type": r["type"],
                "payload": json.loads(r["payload_json"]),
                "ts": r["ts"],
            }
            for r in event_rows
        ]
        messages = [json.loads(r["content_json"]) for r in msg_rows]
        return SessionBundle(session=session, events=events, messages=messages)

    def record_hitl_pending(
        self,
        session_id: str,
        action_id: str,
        tool: str,
        args: dict[str, Any] | None = None,
        created_at: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO hitl_decisions "
                "(session_id, action_id, tool, args_json, status, decided_by, created_at, decided_at) "
                "VALUES (?, ?, ?, ?, ?, '', ?, NULL) "
                "ON CONFLICT(session_id, action_id) DO UPDATE SET "
                "tool=excluded.tool, args_json=excluded.args_json, status=excluded.status, "
                "decided_by='', created_at=excluded.created_at, decided_at=NULL",
                (
                    session_id,
                    action_id,
                    tool or "",
                    json.dumps(args or {}, ensure_ascii=False),
                    "pending",
                    created_at or _iso(),
                ),
            )

    def update_hitl_decision(
        self,
        session_id: str,
        action_id: str,
        status: str,
        decided_by: str = "",
        decided_at: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE hitl_decisions SET status = ?, decided_by = ?, decided_at = ? "
                "WHERE session_id = ? AND action_id = ?",
                (
                    status,
                    decided_by or "",
                    decided_at or _iso(),
                    session_id,
                    action_id,
                ),
            )

    def close_pending_hitl_decisions(
        self,
        session_id: str,
        status: str = "timeout",
        decided_by: str = "",
        decided_at: str | None = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE hitl_decisions SET status = ?, decided_by = ?, decided_at = ? "
                "WHERE session_id = ? AND status = 'pending'",
                (
                    status,
                    decided_by or "",
                    decided_at or _iso(),
                    session_id,
                ),
            )
            return cur.rowcount

    def list_hitl_decisions(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT session_id, action_id, tool, args_json, status, decided_by, "
                "created_at, decided_at FROM hitl_decisions "
                "WHERE session_id = ? ORDER BY created_at ASC, action_id ASC",
                (session_id,),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for r in rows:
            try:
                args = json.loads(r["args_json"] or "{}")
            except json.JSONDecodeError:
                args = {}
            items.append(
                {
                    "session_id": r["session_id"],
                    "action_id": r["action_id"],
                    "tool": r["tool"],
                    "args": args if isinstance(args, dict) else {},
                    "status": r["status"],
                    "decided_by": r["decided_by"] or "",
                    "created_at": r["created_at"],
                    "decided_at": r["decided_at"],
                }
            )
        return items

    def delete_session(self, session_id: str, user_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            )
            return cur.rowcount > 0

    def _row_to_session(self, row: sqlite3.Row) -> SessionRecord:
        meta_raw = row["meta_json"] if "meta_json" in row.keys() else "{}"
        try:
            meta = json.loads(meta_raw or "{}")
        except json.JSONDecodeError:
            meta = {}
        return SessionRecord(
            id=row["id"],
            user_id=row["user_id"],
            title=row["title"],
            task=row["task"],
            workspace=row["workspace"],
            status=row["status"],
            llm_mode=row["llm_mode"],
            model=row["model"] or "",
            base_url=row["base_url"] or "",
            mode=row["mode"] or "local",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            event_count=int(row["event_count"] or 0) if "event_count" in row.keys() else 0,
            meta=meta if isinstance(meta, dict) else {},
        )
