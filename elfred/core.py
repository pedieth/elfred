"""Wiring: Box layout, sweeps, reports, and the instant-wake webhook."""
import os
import threading
import time
import traceback

from . import config, snowglobe
from .agent import Elfred
from .box import Box
from .brain import Brain
from .report import make_report
from .store import Store


class Workshop:
    def __init__(self, box=None, brain=None, store=None, checkpoints=True):
        self.box = box or Box()
        self.brain = brain or Brain()
        self.store = store or Store()
        self.checkpoints = checkpoints
        self.sweep_lock = threading.Lock()
        self.report_lock = threading.Lock()
        self.media_dir = os.path.join(os.path.dirname(self.store.path), "media")
        self.busy = None

    # ---- layout
    def layout(self):
        lay = self.store.get("layout") or {}
        need = ("root", "reports", *config.LISTS)
        if all(k in lay for k in need):
            return lay
        root = self.box.ensure_folder(config.ROOT_NAME, "0")
        lay = {"root": root, "reports": self.box.ensure_folder(config.REPORTS_NAME, root)}
        for key, name in config.LISTS.items():
            lay[key] = self.box.ensure_folder(name, root)
        self.store.put("layout", lay)
        try:
            me = self.box.me()
            self.store.put("me", {"id": me["id"], "name": me.get("name", "")})
        except Exception:
            pass
        self.store.event("setup", "\U0001F3D7\uFE0F Built the North Pole Inbox in Box (Naughty, Nice, Workshop, Elf Reports)")
        return lay

    def ensure_webhook(self):
        # The Sprites Box connector does not expose /2.0/webhooks today, so this is opt-in.
        if not config.BOX_WEBHOOK or not config.PUBLIC_URL or self.store.get("webhook_for") == config.PUBLIC_URL:
            return
        try:
            hid = self.box.ensure_webhook(self.layout()["root"], config.PUBLIC_URL.rstrip("/") + "/hooks/box")
            self.store.put("webhook_for", config.PUBLIC_URL)
            self.store.event("setup", f"\U0001F514 Box webhook {hid} will wake Elfred the moment a letter lands")
        except Exception as e:
            self.store.event("warn", f"No Box webhook ({str(e)[:80]}); Elfred will check on each visit instead")

    # ---- sweeping
    def pending(self):
        lay = self.layout()
        own = (config.SCROLL_NAME, config.ICS_NAME)
        return [f for f in self.box.list_files(lay["root"])
                if f["name"] not in own and not self.store.known(f["id"])
                and (self.store.get("fail:" + f["id"]) or 0) < 2]

    def sweep(self, reason="manual"):
        if not self.sweep_lock.acquire(blocking=False):
            return 0
        done = 0
        try:
            lay = self.layout()
            todo = self.pending()[: config.FILES_PER_SWEEP]
            self.store.put("last_sweep", time.time())
            if not todo:
                return 0
            return self._sweep(lay, todo, reason)
        except Exception as e:
            self.store.event("warn", f"Sweep stumbled: {str(e)[:120]}")
            traceback.print_exc()
            return 0
        finally:
            self.busy = None
            self.sweep_lock.release()

    def _sweep(self, lay, todo, reason):
        done = 0
        for _round in range(3):  # letters that arrive mid-sweep are picked up in the same wake-up
            self.store.event("wake", f"\u2744\uFE0F Woke up ({reason}): {len(todo)} new letter{'s' * (len(todo) != 1)}")
            if self.checkpoints and _round == 0:
                self.busy = "shaking a snow globe"
                snowglobe.shake(f"before sorting {len(todo)} letter(s)")
                self.store.event("globe", "\U0001F52E Shook a snow globe (Sprite checkpoint) so this sweep can be undone")
            elf = Elfred(self.box, self.brain, self.store, lay)
            for item in todo:
                self.busy = f"reading {item['name']}"
                try:
                    elf.handle(item)
                    done += 1
                except Exception as e:
                    self.store.put("fail:" + item["id"], (self.store.get("fail:" + item["id"]) or 0) + 1)
                    self.store.event("warn", f"Could not handle \u201c{item['name']}\u201d ({str(e)[:80]})")
                    traceback.print_exc()
            todo = self.pending()[: config.FILES_PER_SWEEP]
            if not todo:
                break
            reason = "more letters arrived"
        self.busy = "updating the Scroll"
        from .report import ics_calendar, scroll_markdown
        items = self.store.items()
        self.box.upload(config.SCROLL_NAME, scroll_markdown(items).encode(), lay["root"])
        n = sum(1 for i in items if i.get("reminder"))
        if n:
            self.box.upload(config.ICS_NAME, ics_calendar(items).encode(), lay["root"])
        self.store.event("scroll", f"\U0001F4DC Updated Elfred's Scroll" + (f" and {config.ICS_NAME} ({n} reminders)" if n else "")
                         + f" in Box ({done} filed)")
        self.store.put("last_sweep", time.time())
        return done

    def sweep_async(self, reason):
        threading.Thread(target=self.sweep, args=(reason,), daemon=True).start()

    def report(self):
        if not self.report_lock.acquire(blocking=False):
            return None
        try:
            self.busy = "recording Elf Radio and knitting a sweater"
            return make_report(self.box, self.brain, self.store, self.layout(), self.media_dir)
        finally:
            self.busy = None
            self.report_lock.release()

    def ask(self, q):
        return Elfred(self.box, self.brain, self.store, self.layout()).ask(q)
