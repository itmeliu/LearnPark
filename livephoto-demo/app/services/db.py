"""SQLite persistence for user credit accounts, redeem codes, tasks, and hot settings."""

from __future__ import annotations

import secrets
import sqlite3
import string
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.config import settings
from app.services.prompts import DEFAULT_STYLE_PRESETS, STYLE_PRESET_MAP

_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _ensure_db_dir() -> Path:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    return settings.db_path


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    db_file = _ensure_db_dir()
    conn = sqlite3.connect(str(db_file), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                token TEXT PRIMARY KEY,
                credits INTEGER NOT NULL DEFAULT 0,
                total_redeemed INTEGER NOT NULL DEFAULT 0,
                total_used INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS redeem_codes (
                code TEXT PRIMARY KEY,
                credits INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'unused',
                note TEXT NOT NULL DEFAULT '',
                used_by_token TEXT,
                used_at REAL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                account_token TEXT NOT NULL,
                style_id TEXT NOT NULL,
                style_name TEXT NOT NULL,
                model TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                ark_task_id TEXT DEFAULT '',
                error_msg TEXT DEFAULT '',
                credits_charged INTEGER NOT NULL DEFAULT 1,
                refunded INTEGER NOT NULL DEFAULT 0,
                jpg_file TEXT DEFAULT '',
                mov_file TEXT DEFAULT '',
                mp4_file TEXT DEFAULT '',
                zip_file TEXT DEFAULT '',
                source_file TEXT DEFAULT '',
                width INTEGER DEFAULT 0,
                height INTEGER DEFAULT 0,
                duration_sec REAL DEFAULT 0,
                created_at REAL NOT NULL,
                finished_at REAL
            );

            CREATE INDEX IF NOT EXISTS idx_tasks_account_created
                ON tasks(account_token, created_at DESC);

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at REAL NOT NULL
            );
            """
        )


def ensure_account(token: str) -> dict[str, Any]:
    now = time.time()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM accounts WHERE token = ?", (token,)).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO accounts (token, credits, total_redeemed, total_used, created_at, updated_at) "
                "VALUES (?, 0, 0, 0, ?, ?)",
                (token, now, now),
            )
            row = conn.execute("SELECT * FROM accounts WHERE token = ?", (token,)).fetchone()
        conn.execute("COMMIT")
        return dict(row)


def get_account(token: str) -> dict[str, Any]:
    return ensure_account(token)


def generate_redeem_codes(count: int, credits: int, note: str = "") -> list[dict[str, Any]]:
    count = max(1, min(200, int(count)))
    credits = max(1, min(1000, int(credits)))
    now = time.time()
    created: list[dict[str, Any]] = []
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for _ in range(count):
                for _attempt in range(20):
                    part1 = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
                    part2 = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
                    code = f"LP-{part1}-{part2}"
                    exists = conn.execute("SELECT 1 FROM redeem_codes WHERE code = ?", (code,)).fetchone()
                    if not exists:
                        conn.execute(
                            "INSERT INTO redeem_codes (code, credits, status, note, created_at) VALUES (?, ?, 'unused', ?, ?)",
                            (code, credits, note.strip()[:80], now),
                        )
                        created.append({"code": code, "credits": credits, "status": "unused", "note": note.strip()[:80], "created_at": now})
                        break
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return created


def redeem_code_for_account(token: str, raw_code: str) -> dict[str, Any]:
    code = raw_code.strip().upper().replace(" ", "")
    if not code:
        raise ValueError("请输入有效的兑换码")
    now = time.time()
    ensure_account(token)
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT * FROM redeem_codes WHERE code = ?", (code,)).fetchone()
            if row is None:
                conn.execute("ROLLBACK")
                raise ValueError("兑换码不存在，请核对后重试")
            if row["status"] == "used":
                conn.execute("ROLLBACK")
                raise ValueError("该兑换码已被使用")
            if row["status"] != "unused":
                conn.execute("ROLLBACK")
                raise ValueError("该兑换码已失效")

            added = int(row["credits"])
            conn.execute(
                "UPDATE redeem_codes SET status = 'used', used_by_token = ?, used_at = ? WHERE code = ?",
                (token, now, code),
            )
            conn.execute(
                "UPDATE accounts SET credits = credits + ?, total_redeemed = total_redeemed + ?, updated_at = ? WHERE token = ?",
                (added, added, now, token),
            )
            acc = conn.execute("SELECT * FROM accounts WHERE token = ?", (token,)).fetchone()
            conn.execute("COMMIT")
            return {"added_credits": added, "credits": int(acc["credits"]), "code": code}
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise


def disable_redeem_code(code: str) -> bool:
    code = code.strip().upper()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE redeem_codes SET status = 'disabled' WHERE code = ? AND status = 'unused'",
            (code,),
        )
        conn.execute("COMMIT")
        return cur.rowcount > 0


def list_redeem_codes(status: str = "all", limit: int = 100) -> list[dict[str, Any]]:
    limit = max(1, min(500, int(limit)))
    with get_conn() as conn:
        if status in {"unused", "used", "disabled"}:
            rows = conn.execute(
                "SELECT * FROM redeem_codes WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM redeem_codes ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def charge_and_create_task(
    task_id: str,
    account_token: str,
    style_id: str,
    style_name: str,
    model: str,
    source_file: str,
) -> dict[str, Any]:
    """Atomically deduct 1 credit and insert a queued task."""
    now = time.time()
    ensure_account(account_token)
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            acc = conn.execute("SELECT credits FROM accounts WHERE token = ?", (account_token,)).fetchone()
            if acc is None or int(acc["credits"]) < 1:
                conn.execute("ROLLBACK")
                raise PermissionError("剩余次数不足，请先购买或输入兑换码")

            conn.execute(
                "UPDATE accounts SET credits = credits - 1, total_used = total_used + 1, updated_at = ? WHERE token = ?",
                (now, account_token),
            )
            conn.execute(
                """
                INSERT INTO tasks (
                    task_id, account_token, style_id, style_name, model,
                    status, credits_charged, refunded, source_file, created_at
                ) VALUES (?, ?, ?, ?, ?, 'queued', 1, 0, ?, ?)
                """,
                (task_id, account_token, style_id, style_name, model, source_file, now),
            )
            new_credits = int(acc["credits"]) - 1
            conn.execute("COMMIT")
            return {"task_id": task_id, "credits": new_credits}
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise


def update_task_status(
    task_id: str,
    status: str,
    *,
    ark_task_id: str | None = None,
    error_msg: str | None = None,
    jpg_file: str | None = None,
    mov_file: str | None = None,
    mp4_file: str | None = None,
    zip_file: str | None = None,
    width: int | None = None,
    height: int | None = None,
    duration_sec: float | None = None,
) -> None:
    fields: list[str] = ["status = ?"]
    values: list[Any] = [status]
    if ark_task_id is not None:
        fields.append("ark_task_id = ?")
        values.append(ark_task_id)
    if error_msg is not None:
        fields.append("error_msg = ?")
        values.append(error_msg[:500])
    if jpg_file is not None:
        fields.append("jpg_file = ?")
        values.append(jpg_file)
    if mov_file is not None:
        fields.append("mov_file = ?")
        values.append(mov_file)
    if mp4_file is not None:
        fields.append("mp4_file = ?")
        values.append(mp4_file)
    if zip_file is not None:
        fields.append("zip_file = ?")
        values.append(zip_file)
    if width is not None:
        fields.append("width = ?")
        values.append(width)
    if height is not None:
        fields.append("height = ?")
        values.append(height)
    if duration_sec is not None:
        fields.append("duration_sec = ?")
        values.append(duration_sec)
    if status in {"succeeded", "failed"}:
        fields.append("finished_at = ?")
        values.append(time.time())

    values.append(task_id)
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(f"UPDATE tasks SET {', '.join(fields)} WHERE task_id = ?", values)
        conn.execute("COMMIT")


def refund_failed_task(task_id: str, error_msg: str) -> bool:
    """Atomically mark task failed and refund 1 credit if not yet refunded."""
    now = time.time()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT account_token, credits_charged, refunded FROM tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            if row is None:
                conn.execute("ROLLBACK")
                return False
            refunded_now = False
            if int(row["refunded"]) == 0 and int(row["credits_charged"]) > 0:
                conn.execute(
                    "UPDATE accounts SET credits = credits + ?, total_used = MAX(0, total_used - ?), updated_at = ? WHERE token = ?",
                    (int(row["credits_charged"]), int(row["credits_charged"]), now, row["account_token"]),
                )
                conn.execute(
                    "UPDATE tasks SET status = 'failed', error_msg = ?, refunded = 1, finished_at = ? WHERE task_id = ?",
                    (error_msg[:500], now, task_id),
                )
                refunded_now = True
            else:
                conn.execute(
                    "UPDATE tasks SET status = 'failed', error_msg = ?, finished_at = ? WHERE task_id = ?",
                    (error_msg[:500], now, task_id),
                )
            conn.execute("COMMIT")
            return refunded_now
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise


def get_task(task_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return dict(row) if row else None


def list_account_tasks(account_token: str, limit: int = 20) -> list[dict[str, Any]]:
    cutoff = time.time() - settings.retention_hours * 3600.0
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE account_token = ? AND created_at >= ? ORDER BY created_at DESC LIMIT ?",
            (account_token, cutoff, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_runtime_settings() -> dict[str, str]:
    defaults = {
        "ark_model": settings.ark_model,
        "ark_duration": str(settings.ark_duration),
        "ark_resolution": settings.ark_resolution,
        "contact_wechat": settings.contact_wechat,
    }
    for p in DEFAULT_STYLE_PRESETS:
        defaults[f"prompt_{p.id}"] = p.prompt

    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        for r in rows:
            defaults[r["key"]] = r["value"]
    return defaults


def set_runtime_settings(updates: dict[str, str]) -> dict[str, str]:
    now = time.time()
    allowed_keys = {"ark_model", "ark_duration", "ark_resolution", "contact_wechat"} | {
        f"prompt_{p.id}" for p in DEFAULT_STYLE_PRESETS
    }
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for k, v in updates.items():
                if k in allowed_keys and v is not None:
                    conn.execute(
                        "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                        (k, str(v).strip(), now),
                    )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return get_runtime_settings()


def get_style_prompt(style_id: str) -> tuple[str, str]:
    preset = STYLE_PRESET_MAP.get(style_id) or DEFAULT_STYLE_PRESETS[0]
    cfg = get_runtime_settings()
    prompt = cfg.get(f"prompt_{preset.id}") or preset.prompt
    return preset.name, prompt


def get_admin_stats() -> dict[str, Any]:
    now = time.time()
    today_start = now - (now % 86400)  # approximate UTC; refine with local offset +8h
    local_day_start = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
    with get_conn() as conn:
        total_tasks = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        succeeded_tasks = conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'succeeded'").fetchone()[0]
        failed_tasks = conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'failed'").fetchone()[0]
        today_tasks = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE created_at >= ?", (local_day_start,)
        ).fetchone()[0]
        today_succeeded = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE status = 'succeeded' AND created_at >= ?", (local_day_start,)
        ).fetchone()[0]
        total_accounts = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        unused_codes = conn.execute("SELECT COUNT(*) FROM redeem_codes WHERE status = 'unused'").fetchone()[0]
        used_codes = conn.execute("SELECT COUNT(*) FROM redeem_codes WHERE status = 'used'").fetchone()[0]
        used_credits_sum = conn.execute(
            "SELECT COALESCE(SUM(credits), 0) FROM redeem_codes WHERE status = 'used'"
        ).fetchone()[0]
        recent_tasks = [
            dict(r)
            for r in conn.execute(
                "SELECT task_id, style_name, model, status, error_msg, refunded, duration_sec, created_at "
                "FROM tasks ORDER BY created_at DESC LIMIT 30"
            ).fetchall()
        ]
    return {
        "total_tasks": total_tasks,
        "succeeded_tasks": succeeded_tasks,
        "failed_tasks": failed_tasks,
        "today_tasks": today_tasks,
        "today_succeeded": today_succeeded,
        "total_accounts": total_accounts,
        "unused_codes": unused_codes,
        "used_codes": used_codes,
        "used_credits_sum": used_credits_sum,
        "recent_tasks": recent_tasks,
    }
