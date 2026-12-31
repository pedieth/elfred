"""Snow globes: Sprite checkpoints Elfred shakes before he touches anything.

A checkpoint captures the whole Sprite (code, memory database, media), so a
bad sweep can be undone with `sprite-env checkpoint restore <id>`.
"""
import json
import subprocess

from . import config


def _cli(*args, timeout=60):
    try:
        out = subprocess.run(["sprite-env", "checkpoint", *args], capture_output=True, text=True, timeout=timeout)
        return json.loads(out.stdout or "null")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _as_list(d):
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for k in ("checkpoints", "items", "data"):
            if isinstance(d.get(k), list):
                return d[k]
    return []


def shake(comment):
    """Create a checkpoint and keep only the newest few of Elfred's own."""
    made = _cli("create", "--comment", f"elfred: {comment}"[:200], timeout=120)
    try:
        mine = [c for c in _as_list(_cli("list")) if str(c.get("comment", "")).startswith("elfred:")]
        mine.sort(key=lambda c: str(c.get("create_time") or c.get("created_at") or ""), reverse=True)
        for old in mine[config.SNOWGLOBES_KEPT:]:
            if old.get("id"):
                _cli("delete", old["id"])
    except Exception:
        pass
    return made


def shelf(limit=6):
    rows = []
    for c in _as_list(_cli("list")):
        if str(c.get("comment", "")).startswith("elfred:"):
            rows.append({"id": c.get("id"), "comment": c["comment"][8:],
                         "at": c.get("create_time") or c.get("created_at")})
    rows.sort(key=lambda r: str(r["at"] or ""), reverse=True)
    return rows[:limit]
