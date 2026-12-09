"""Event bus: every agent message goes through here.

Each event has an id, timestamp, agent, plain-language text and the reasoning
behind it. Events are kept in memory, persisted to SQLite (so the Activity log
survives a restart) and fanned out to live Server-Sent-Events subscribers.
Settings are persisted in the same SQLite file.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any

_DEFAULT_DB = "/tmp/relieflink.db" if os.environ.get("VERCEL") else os.path.join(os.path.dirname(os.path.abspath(__file__)), "relieflink.db")
DB_PATH = os.environ.get("RELIEFLINK_DB", _DEFAULT_DB)

AGENTS = ["hazard", "inventory", "fleet", "route", "orchestrator", "human", "system"]


class Store:
    """Tiny SQLite wrapper (events + key/value settings)."""

    def __init__(self, path: str = DB_PATH):
        self.path = path
        self.ok = True
        try:
            self.db = sqlite3.connect(path, check_same_thread=False)
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts REAL, agent TEXT, text TEXT,"
                " reasoning TEXT, level TEXT, order_id TEXT)"
            )
            self.db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
            self.db.commit()
        except sqlite3.Error:
            self.ok = False  # the app keeps working in memory only

    def save_event(self, e: dict[str, Any]) -> None:
        if not self.ok:
            return
        try:
            self.db.execute(
                "INSERT OR REPLACE INTO events VALUES (?,?,?,?,?,?,?)",
                (e["id"], e["ts"], e["agent"], e["text"], e["reasoning"], e["level"], e.get("order_id")),
            )
            self.db.commit()
        except sqlite3.Error:
            pass

    def clear_events(self) -> None:
        if self.ok:
            try:
                self.db.execute("DELETE FROM events")
                self.db.commit()
            except sqlite3.Error:
                pass

    def get_kv(self, key: str, default: Any = None) -> Any:
        if not self.ok:
            return default
        try:
            row = self.db.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
            return json.loads(row[0]) if row else default
        except (sqlite3.Error, ValueError):
            return default

    def set_kv(self, key: str, value: Any) -> None:
        if not self.ok:
            return
        try:
            self.db.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value)))
            self.db.commit()
        except sqlite3.Error:
            pass


class EventBus:
    def __init__(self, store: Store | None = None, keep: int = 500):
        self.store = store
        self.keep = keep
        self.events: list[dict[str, Any]] = []
        self._next_id = 1
        self._subs: set[asyncio.Queue] = set()

    # ---- publishing -------------------------------------------------------
    def publish(self, agent: str, text: str, reasoning: str = "", level: str = "info",
                order_id: str | None = None) -> dict[str, Any]:
        """Record an agent message. level: info | success | warning | alert."""
        ev = {
            "id": self._next_id,
            "ts": time.time(),
            "time": datetime.now(timezone.utc).astimezone().strftime("%H:%M:%S"),
            "agent": agent,
            "text": text,
            "reasoning": reasoning or "",
            "level": level,
            "order_id": order_id,
        }
        self._next_id += 1
        self.events.append(ev)
        if len(self.events) > self.keep:
            self.events = self.events[-self.keep:]
        if self.store:
            self.store.save_event(ev)
        self.emit("message", ev)
        return ev

    def emit(self, name: str, data: Any) -> None:
        """Push a raw SSE event (message / state / tick) to every subscriber."""
        payload = {"event": name, "data": data}
        for q in list(self._subs):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                # a stuck client: drop it, it will reconnect and reload state
                self._subs.discard(q)

    # ---- subscribing ------------------------------------------------------
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def clear(self) -> None:
        self.events = []
        if self.store:
            self.store.clear_events()

    def recent(self, n: int = 300) -> list[dict[str, Any]]:
        return self.events[-n:]
