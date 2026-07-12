#!/usr/bin/env python3
"""Persistent single-worker task broker for the Jarvis/Executor split."""

from __future__ import annotations

import json
import logging
import os
import queue
import sqlite3
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)

TERMINAL_STATES = {"succeeded", "failed", "cancelled", "interrupted"}
VALID_STATES = {"queued", "running", "waiting_user", *TERMINAL_STATES}


@dataclass(frozen=True)
class TaskEvent:
    task_id: str
    status: str
    stage: str
    message: str
    created_at: float


class TaskBroker:
    """SQLite-backed FIFO queue with exactly one Executor worker."""

    def __init__(
        self,
        db_path: str,
        executor_factory: Optional[Callable[[], object]] = None,
        on_event: Optional[Callable[[TaskEvent], None]] = None,
    ) -> None:
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._executor_factory = executor_factory
        self._on_event = on_event
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._executor = None
        self._current_task_id: Optional[str] = None
        self._events: "queue.Queue[TaskEvent]" = queue.Queue()
        self._init_db()
        self._recover_interrupted_tasks()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    instruction TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL DEFAULT '',
                    message TEXT NOT NULL DEFAULT '',
                    result TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    started_at REAL,
                    finished_at REAL,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    attempt INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_tasks_fifo
                    ON tasks(status, created_at, id);
                """
            )

    def _recover_interrupted_tasks(self) -> None:
        now = time.time()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id FROM tasks WHERE status IN ('running','waiting_user')"
            ).fetchall()
            conn.execute(
                """UPDATE tasks
                   SET status='interrupted', stage='recovery',
                       message='服务重启，任务已中断。', error='broker restarted',
                       updated_at=?, finished_at=?
                   WHERE status IN ('running','waiting_user')""",
                (now, now),
            )
        for row in rows:
            self._emit(row["id"], "interrupted", "recovery", "任务因服务重启而中断。")

    def start(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._stop.clear()
        self._worker = threading.Thread(target=self._worker_loop, name="task-broker", daemon=True)
        self._worker.start()
        self._wake.set()

    def stop(self, cancel_running: bool = False) -> None:
        if cancel_running:
            self.cancel_all()
        self._stop.set()
        self._wake.set()
        if self._worker and self._worker is not threading.current_thread():
            self._worker.join(timeout=3)
        self._close_executor()

    def set_event_callback(self, callback: Optional[Callable[[TaskEvent], None]]) -> None:
        self._on_event = callback

    def submit(self, instruction: str, summary: str = "", task_id: Optional[str] = None) -> dict:
        instruction = (instruction or "").strip()
        if not instruction:
            raise ValueError("instruction is required")
        summary = (summary or instruction).strip()[:240]
        now = time.time()
        with self._lock, self._connect() as conn:
            if task_id:
                row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
                if not row:
                    raise KeyError("task not found")
                if row["status"] != "waiting_user":
                    raise ValueError("only waiting_user tasks can be resumed")
                combined = row["instruction"] + "\n\n用户补充信息：\n" + instruction
                conn.execute(
                    """UPDATE tasks SET instruction=?, status='queued', stage='resumed',
                       message='已收到补充信息，重新排队。', updated_at=?, finished_at=NULL,
                       cancel_requested=0 WHERE id=?""",
                    (combined, now, task_id),
                )
                new_id = task_id
            else:
                new_id = uuid.uuid4().hex[:12]
                conn.execute(
                    """INSERT INTO tasks
                       (id,instruction,summary,status,stage,message,created_at,updated_at)
                       VALUES (?,?,?,'queued','queued','已进入队列。',?,?)""",
                    (new_id, instruction, summary, now, now),
                )
            position = self._queue_position(conn, new_id)
        self._wake.set()
        return {"task_id": new_id, "status": "queued", "queue_position": position}

    def _queue_position(self, conn: sqlite3.Connection, task_id: str) -> int:
        row = conn.execute("SELECT created_at,id,status FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row or row["status"] != "queued":
            return 0
        count = conn.execute(
            """SELECT COUNT(*) FROM tasks
               WHERE status='queued' AND (created_at < ? OR (created_at = ? AND id <= ?))""",
            (row["created_at"], row["created_at"], row["id"]),
        ).fetchone()[0]
        return int(count)

    def progress(self, task_id: str, status: str, stage: str, message: str) -> dict:
        if status not in VALID_STATES:
            raise ValueError(f"invalid status: {status}")
        if status == "queued":
            raise ValueError("progress cannot move a task to queued")
        now = time.time()
        finished = now if status in TERMINAL_STATES else None
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not row:
                raise KeyError("task not found")
            if row["status"] in TERMINAL_STATES:
                return self.get(task_id)
            conn.execute(
                """UPDATE tasks SET status=?, stage=?, message=?, updated_at=?,
                   finished_at=COALESCE(?, finished_at) WHERE id=?""",
                (status, (stage or "")[:120], (message or "")[:1000], now, finished, task_id),
            )
        self._emit(task_id, status, stage, message)
        return self.get(task_id)

    def get(self, task_id: str) -> dict:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not row:
                raise KeyError("task not found")
            item = dict(row)
            item["queue_position"] = self._queue_position(conn, task_id)
            item.pop("instruction", None)
            item["cancel_requested"] = bool(item["cancel_requested"])
            return item

    def status(self, task_id: Optional[str] = None) -> dict:
        if task_id:
            return self.get(task_id)
        with self._connect() as conn:
            current = conn.execute(
                """SELECT * FROM tasks WHERE status IN ('running','waiting_user')
                   ORDER BY updated_at DESC LIMIT 1"""
            ).fetchone()
            queued = conn.execute(
                "SELECT * FROM tasks WHERE status='queued' ORDER BY created_at,id"
            ).fetchall()
        def public(row):
            if not row:
                return None
            d = dict(row)
            d.pop("instruction", None)
            d["cancel_requested"] = bool(d["cancel_requested"])
            return d
        return {"current": public(current), "queued": [public(x) for x in queued]}

    def cancel(self, task_id: Optional[str] = None, current: bool = False) -> dict:
        with self._lock, self._connect() as conn:
            if current:
                row = conn.execute(
                    "SELECT id,status FROM tasks WHERE status='running' ORDER BY started_at LIMIT 1"
                ).fetchone()
                if not row:
                    return {"cancelled": []}
                task_id = row["id"]
            if not task_id:
                raise ValueError("task_id or current=true is required")
            row = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not row:
                raise KeyError("task not found")
            if row["status"] in TERMINAL_STATES:
                return {"cancelled": []}
            now = time.time()
            conn.execute(
                """UPDATE tasks SET status='cancelled', stage='cancelled',
                   message='任务已取消。', cancel_requested=1, updated_at=?, finished_at=?
                   WHERE id=?""",
                (now, now, task_id),
            )
        if task_id == self._current_task_id:
            self._abort_executor_current_run()
        self._emit(task_id, "cancelled", "cancelled", "任务已取消。")
        self._wake.set()
        return {"cancelled": [task_id]}

    def cancel_all(self) -> dict:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id FROM tasks WHERE status IN ('queued','running','waiting_user')"
            ).fetchall()
            ids = [row["id"] for row in rows]
            now = time.time()
            conn.execute(
                """UPDATE tasks SET status='cancelled', stage='cancelled',
                   message='任务已取消。', cancel_requested=1, updated_at=?, finished_at=?
                   WHERE status IN ('queued','running','waiting_user')""",
                (now, now),
            )
        self._abort_executor_current_run()
        for task_id in ids:
            self._emit(task_id, "cancelled", "cancelled", "任务已取消。")
        self._wake.set()
        return {"cancelled": ids}

    def drain_events(self) -> list[dict]:
        result = []
        while True:
            try:
                result.append(asdict(self._events.get_nowait()))
            except queue.Empty:
                return result

    def _emit(self, task_id: str, status: str, stage: str, message: str) -> None:
        event = TaskEvent(task_id, status, stage or "", message or "", time.time())
        self._events.put(event)
        callback = self._on_event
        if callback:
            try:
                callback(event)
            except Exception:
                logger.exception("task event callback failed")

    def _next_queued(self) -> Optional[dict]:
        with self._lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM tasks WHERE status='queued' ORDER BY created_at,id LIMIT 1"
            ).fetchone()
            if not row:
                conn.execute("COMMIT")
                return None
            now = time.time()
            conn.execute(
                """UPDATE tasks SET status='running', stage='started', message='任务已开始。',
                   started_at=?, updated_at=?, attempt=attempt+1 WHERE id=? AND status='queued'""",
                (now, now, row["id"]),
            )
            conn.execute("COMMIT")
            # Publish the claimed task while holding the same lock used by
            # cancel()/cancel_all(). This closes the small window where the
            # database already said "running" but cancellation could not yet
            # identify the Executor run to abort.
            self._current_task_id = row["id"]
            return dict(row)

    def _get_executor(self):
        if self._executor is None:
            if not self._executor_factory:
                raise RuntimeError("Executor bridge is not configured")
            self._executor = self._executor_factory()
            precheck = getattr(self._executor, "precheck_async", None)
            if callable(precheck):
                precheck()
        return self._executor

    def _close_executor(self) -> None:
        executor, self._executor = self._executor, None
        if executor:
            close = getattr(executor, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    logger.exception("failed closing executor bridge")

    def _abort_executor_current_run(self) -> None:
        executor = self._executor
        if not executor:
            return
        abort = getattr(executor, "abort_current_run", None)
        if callable(abort):
            abort()
        cancel = getattr(executor, "cancel_current_request", None)
        if callable(cancel):
            cancel()

    def abort_all_executor_runs(self) -> None:
        executor = self._executor
        if executor:
            abort = getattr(executor, "abort_all_runs", None)
            if callable(abort):
                abort()
            cancel = getattr(executor, "cancel_current_request", None)
            if callable(cancel):
                cancel()

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            task = self._next_queued()
            if not task:
                self._wake.wait(1.0)
                self._wake.clear()
                continue
            task_id = task["id"]
            # The task may have been cancelled immediately after it was
            # claimed and before the worker reached this point. Never start an
            # Executor request for a task that is already terminal.
            if self.get(task_id)["status"] != "running":
                self._current_task_id = None
                continue
            # Internal state only; the voice layer deliberately suppresses this
            # generic lifecycle event in favour of concrete progress.
            self._emit(task_id, "running", "started", "")
            try:
                executor = self._get_executor()
                prompt = self._executor_prompt(task)
                reply = executor.send_and_wait_stream(prompt)
                current = self.get(task_id)
                if current["status"] == "cancelled":
                    continue
                if current["status"] == "waiting_user":
                    continue
                if reply:
                    now = time.time()
                    final_result = reply[-20000:].strip()
                    with self._connect() as conn:
                        conn.execute(
                            """UPDATE tasks SET status='succeeded', stage='completed',
                               message=?, result=?, updated_at=?, finished_at=?
                               WHERE id=? AND status NOT IN ('cancelled','waiting_user')""",
                            (final_result[:1000], final_result, now, now, task_id),
                        )
                    if self.get(task_id)["status"] == "succeeded":
                        self._emit(task_id, "succeeded", "completed", final_result)
                else:
                    raise RuntimeError("Executor returned no result")
            except Exception as exc:
                logger.exception("executor task failed: %s", task_id)
                current = self.get(task_id)
                if current["status"] not in TERMINAL_STATES and current["status"] != "waiting_user":
                    msg = "任务失败：Executor 调用失败。"
                    now = time.time()
                    with self._connect() as conn:
                        conn.execute(
                            """UPDATE tasks SET status='failed', stage='failed', message=?, error=?,
                               updated_at=?, finished_at=? WHERE id=?""",
                            (msg, str(exc)[:2000], now, now, task_id),
                        )
                    self._emit(task_id, "failed", "failed", msg)
                self._close_executor()
            finally:
                self._current_task_id = None

    @staticmethod
    def _executor_prompt(task: dict) -> str:
        return f"""你是 Executor，只负责执行，不做寒暄。任务编号：{task['id']}。

执行规则：
1. 使用文件、Shell、代码工具完成任务；不要把逐条工具过程当作回复。
2. 所有给用户的 progress message 和最终结果必须使用自然、简洁的英文，不得包含中文字符。
3. 只在有具体信息的重要阶段调用 task_progress，例如 “Checking the weather for Shanghai now.”；不要说 “Task started” 或 “Task completed”。
4. 需要用户信息或决定时，调用 task_progress(status=waiting_user)，然后停止执行。
5. 失败时调用 task_progress(status=failed) 并说明具体原因；成功时直接给出结果本身，不要加任务开始/完成之类的状态套话。
6. 不得切换模型或供应商，不得泄露任何密钥、令牌或私钥。

任务：
{task['instruction']}
"""
