"""Elfred's memory: one SQLite file on the Sprite's persistent disk.

It survives sleeps and restarts, and is captured by Sprite checkpoints
("snow globes"), so any sweep can be rolled back with the whole machine.
"""
import json
import os
import sqlite3
import threading
import time

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  file_id TEXT PRIMARY KEY, name TEXT, list TEXT, title TEXT, summary TEXT,
  amount TEXT, due_date TEXT, action TEXT, verdict TEXT, kind TEXT,
  reminder TEXT, copy_name TEXT, related TEXT, excerpt TEXT, embedding TEXT, steps TEXT,
  brain TEXT, filed_at REAL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, kind TEXT, msg TEXT);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS hits (bucket TEXT, at REAL);
CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, script TEXT,
  audio_file_id TEXT, image_file_id TEXT, scroll_file_id TEXT, audio_path TEXT, image_path TEXT);
"""

ITEM_FIELDS = ("file_id", "name", "list", "title", "summary", "amount", "due_date", "action", "verdict",
               "kind", "reminder", "copy_name", "related", "excerpt", "embedding", "steps", "brain", "filed_at")


class Store:
    def __init__(self, path=None):
        self.path = path or config.DB_PATH
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self._lock:
            self.db.executescript(SCHEMA)
            self.db.commit()

    # ---- key/value
    def get(self, k, default=None):
        with self._lock:
            r = self.db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return json.loads(r["v"]) if r else default

    def put(self, k, v):
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (k, json.dumps(v)))
            self.db.commit()

    # ---- items
    def save_item(self, item):
        row = {f: item.get(f) for f in ITEM_FIELDS}
        for f in ("related", "embedding", "steps", "reminder"):
            if not isinstance(row[f], str) and row[f] is not None:
                row[f] = json.dumps(row[f])
        row["filed_at"] = row["filed_at"] or time.time()
        with self._lock:
            self.db.execute(f"INSERT OR REPLACE INTO items ({','.join(ITEM_FIELDS)}) VALUES "
                            f"({','.join('?' * len(ITEM_FIELDS))})", [row[f] for f in ITEM_FIELDS])
            self.db.commit()

    def items(self, limit=500):
        with self._lock:
            rows = self.db.execute("SELECT * FROM items ORDER BY filed_at DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for f in ("related", "embedding", "steps", "reminder"):
                d[f] = json.loads(d[f]) if d[f] else ([] if f in ("related", "steps") else None)
            out.append(d)
        return out

    def known(self, file_id):
        with self._lock:
            return self.db.execute("SELECT 1 FROM items WHERE file_id=?", (file_id,)).fetchone() is not None

    # ---- events (the live feed)
    def event(self, kind, msg):
        with self._lock:
            self.db.execute("INSERT INTO events (at, kind, msg) VALUES (?,?,?)", (time.time(), kind, msg))
            self.db.execute("DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT 300)")
            self.db.commit()

    def events(self, after_id=0, limit=60):
        with self._lock:
            rows = self.db.execute("SELECT * FROM events WHERE id>? ORDER BY id DESC LIMIT ?",
                                   (after_id, limit)).fetchall()
        return [dict(r) for r in rows]

    # ---- rate limits
    def allow(self, bucket, limit, window):
        now = time.time()
        with self._lock:
            self.db.execute("DELETE FROM hits WHERE at<?", (now - 86400 * 2,))
            n = self.db.execute("SELECT COUNT(*) FROM hits WHERE bucket=? AND at>?",
                                (bucket, now - window)).fetchone()[0]
            if n >= limit:
                self.db.commit()
                return False
            self.db.execute("INSERT INTO hits VALUES (?,?)", (bucket, now))
            self.db.commit()
            return True

    # ---- reports
    def add_report(self, **r):
        cols = ("at", "script", "audio_file_id", "image_file_id", "scroll_file_id", "audio_path", "image_path")
        with self._lock:
            cur = self.db.execute(f"INSERT INTO reports ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                                  [r.get(c) for c in cols])
            self.db.commit()
            return cur.lastrowid

    def latest_report(self):
        with self._lock:
            r = self.db.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 1").fetchone()
        return dict(r) if r else None
