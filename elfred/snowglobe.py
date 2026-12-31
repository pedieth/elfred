"""Snow globes: Sprite checkpoints Elfred shakes before he touches anything.

A checkpoint captures the whole Sprite disk (code, memory database, media), so
a bad sweep can be undone with `sprite-env checkpoint restore <id>`.
"""
import json
import subprocess

from . import config

PREFIX = "elfred: "


def _cli(*args, timeout=60):
    try:
        out = subprocess.run(["sprite-env", "checkpoint", *args], capture_output=True, text=True, timeout=timeout)
        return json.loads(out.stdout or "null")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _mine():
    d = _cli("list") or {}
    rows = d.get("checkpoints", []) if isinstance(d, dict) else (d or [])
    out = []
    for c in rows:
        label = str(c.get("name") or c.get("comment") or "")
        if label.startswith(PREFIX):
            out.append({"id": c.get("id"), "local_id": c.get("local_id"), "label": label[len(PREFIX):],
                        "created_ms": c.get("created_at") or 0})
    out.sort(key=lambda r: r["created_ms"], reverse=True)
    return out


def shake(comment):
    """Create a checkpoint and keep only the newest few of Elfred's own."""
    made = _cli("create", "--comment", (PREFIX + comment)[:200], timeout=120)
    try:
        for old in _mine()[config.SNOWGLOBES_KEPT:]:
            _cli("delete", old["local_id"] or old["id"])
    except Exception:
        pass
    return made


def shelf(limit=6):
    return [{"id": r["local_id"] or r["id"], "comment": r["label"], "at_ms": r["created_ms"]} for r in _mine()[:limit]]
