"""The daily Elf Report: a Scroll in Box, an "Elf Radio" voice briefing
(Deepgram Aura-2) and an "Ugly Sweater of the Day" knitted from your paperwork
(FLUX.1 schnell). All three are saved to Box."""
import datetime as dt
import os
import re
import time

from . import config


def scroll_markdown(items, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    lines = ["# \U0001F9DD Elfred's Scroll", "",
             f"_Updated {now:%Y-%m-%d %H:%M} UTC by Elfred, Head Elf of Paperwork (Third Class), from a Fly.io Sprite._", ""]
    naughty = sorted([i for i in items if i["list"] == "naughty"], key=lambda i: i["due_date"] or "9999")
    lines += [f"## {config.EMOJI['naughty']} Naughty List (deal with these)", ""]
    for i in naughty:
        due = f" \u2014 due **{i['due_date']}**" if i["due_date"] else ""
        amt = f" \u2014 {i['amount']}" if i["amount"] else ""
        task = f" \u23F0 reminder {i['reminder']['due']}" if i.get("reminder") else ""
        lines.append(f"- **{i['title']}**{amt}{due}.{task} {i['action'] or ''}".rstrip())
    if not naughty:
        lines.append("- Nothing naughty. Suspicious.")
    for key in ("nice", "workshop"):
        lines += ["", f"## {config.EMOJI[key]} {config.LISTS[key]}", ""]
        lines += [f"- **{i['title']}**: {i['summary']}" for i in items if i["list"] == key] or ["- (empty)"]
    lines += ["", "---", "Drop anything into **North Pole Inbox** (photo, PDF, voice memo, note). "
              "Elfred wakes up, reads it, files it and tells you what matters."]
    return "\n".join(lines) + "\n"


def ics_calendar(items, now=None):
    """Reminders as an iCalendar file: open it from Box and they land in your calendar."""
    now = now or dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")

    def esc(t):
        return str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")

    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Elfred//North Pole Inbox//EN",
           "X-WR-CALNAME:Elfred Reminders", "CALSCALE:GREGORIAN"]
    for i in items:
        r = i.get("reminder")
        if not r:
            continue
        day = r["due"].replace("-", "")
        out += ["BEGIN:VEVENT", f"UID:elfred-{i['file_id']}@north-pole", f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{day}", f"SUMMARY:{esc(config.EMOJI.get(i['list'], ''))} {esc(r['message'])}",
                f"DESCRIPTION:{esc(i['title'])} {esc(i.get('amount') or '')} - {esc(i.get('verdict') or '')}",
                "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P1D", f"DESCRIPTION:{esc(r['message'])}", "END:VALARM",
                "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


def radio_script(brain, items):
    upcoming = sorted([i for i in items if i["list"] == "naughty" and i["due_date"]], key=lambda i: i["due_date"])
    facts = {
        "naughty_due": [f"{i['title']} {i['amount']} due {i['due_date']}" for i in upcoming[:4]],
        "nice": [i["title"] for i in items if i["list"] == "nice"][:4],
        "workshop": [i["title"] for i in items if i["list"] == "workshop"][:4],
        "today": dt.date.today().isoformat(),
    }
    system = ("You are Elfred, a theatrical Christmas elf, hosting 'Elf Radio', a 30-second morning briefing "
              "about the listener's own paperwork. Spoken words only: no emojis, no stage directions, no lists "
              "with symbols. 70 to 100 words. Open with a jingle-ish greeting, give the naughty things with "
              "amounts and dates first, then one line on nice things and the workshop, end with a silly sign-off. "
              "Write dates like 'January ninth'. Use only the facts given.")
    text = brain.write(system, str(facts), max_tokens=260, temperature=0.8)
    return re.sub(r"[*_#\[\]]", "", text).strip()


def sweater_prompt(items):
    motifs = []
    for i in items[:12]:
        t = i["title"].lower()
        if i["list"] == "naughty":
            motifs.append(f"a tiny knitted invoice for '{i['title'][:24]}' with a lump of coal")
        elif i["list"] == "nice":
            motifs.append(f"a knitted gift box for '{i['title'][:24]}'")
        else:
            motifs.append(f"a little knitted hammer and '{t[:20]}'")
    motifs = "; ".join(motifs[:6]) or "reindeer and snowflakes"
    return ("Product photo of a gloriously tacky ugly Christmas sweater laid flat on a wooden table, "
            "chunky acrylic knit, clashing red green and gold, pom-poms, tinsel, jingle bells sewn on, "
            "a cross-eyed elf with a clipboard knitted in the center, surrounded by knitted motifs: "
            f"{motifs}. Bright, festive, funny, highly detailed knit texture.")


def make_report(box, brain, store, layout, media_dir):
    items = store.items()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    os.makedirs(media_dir, exist_ok=True)
    out = {"at": time.time()}
    out["scroll_file_id"] = box.upload(config.SCROLL_NAME, scroll_markdown(items).encode(), layout["root"])
    try:
        script = radio_script(brain, items)
        audio = brain.speak(script)
        out["script"] = script
        out["audio_path"] = os.path.join(media_dir, f"elf-radio-{stamp}.mp3")
        with open(out["audio_path"], "wb") as f:
            f.write(audio)
        out["audio_file_id"] = box.upload(f"Elf Radio {stamp}.mp3", audio, layout["reports"])
    except Exception as e:
        store.event("warn", f"Elf Radio is hoarse today ({str(e)[:60]})")
    try:
        img = brain.knit(sweater_prompt(items))
        out["image_path"] = os.path.join(media_dir, f"ugly-sweater-{stamp}.jpg")
        with open(out["image_path"], "wb") as f:
            f.write(img)
        out["image_file_id"] = box.upload(f"Ugly Sweater of the Day {stamp}.jpg", img, layout["reports"])
    except Exception as e:
        store.event("warn", f"The knitting needles jammed ({str(e)[:60]})")
    store.add_report(**out)
    store.event("report", "\U0001F4FB Elf Report is out: Scroll, Elf Radio and today's Ugly Sweater are in Box")
    return out
