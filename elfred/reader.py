"""Turn whatever lands in the inbox into something the brain can read.

text/markdown/csv/email -> text      PDF -> pdftotext     Word -> document.xml
photo/scan -> the picture itself (for the vision model) + tesseract OCR
voice memo -> Whisper transcript (Workers AI)
"""
import base64
import html
import io
import os
import re
import subprocess
import tempfile
import zipfile

from . import config


def ext_of(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def kind_of(name):
    e = ext_of(name)
    if e in config.IMAGE_EXT:
        return "photo"
    if e in config.AUDIO_EXT:
        return "voice"
    if e == "pdf":
        return "pdf"
    if e == "docx":
        return "doc"
    if e in config.TEXT_EXT:
        return "text"
    return "other"


def _run(cmd, timeout=90):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return ""


def shrink_image(content, max_side=1024):
    """JPEG at most max_side px, if Pillow is installed; else the original when small."""
    try:
        from PIL import Image  # optional dependency
        im = Image.open(io.BytesIO(content))
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        return buf.getvalue(), "image/jpeg"
    except Exception:
        if len(content) <= 1_500_000:
            e = "png" if content[:4] == b"\x89PNG" else "jpeg"
            return content, f"image/{e}"
        return None, None


def read(name, content, brain=None):
    """Return {"kind", "text", "image"} where image is a data URL or None."""
    kind = kind_of(name)
    text, image = "", None
    if kind == "text":
        text = content.decode("utf-8", "replace")
        if ext_of(name) in ("html", "htm", "xml"):
            text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    elif kind in ("pdf", "doc", "photo"):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "in." + ext_of(name))
            with open(p, "wb") as f:
                f.write(content)
            if kind == "pdf":
                text = _run(["pdftotext", "-layout", "-l", "6", p, "-"])
            elif kind == "doc":
                try:
                    with zipfile.ZipFile(p) as z:
                        x = z.read("word/document.xml").decode("utf-8", "replace")
                    text = html.unescape(re.sub(r"<[^>]+>", "", x.replace("</w:p>", "\n")))
                except (zipfile.BadZipFile, KeyError):
                    text = ""
            else:
                text = _run(["tesseract", p, "-", "--psm", "3"])
                small, mime = shrink_image(content)
                if small:
                    image = f"data:{mime};base64,{base64.b64encode(small).decode()}"
    elif kind == "voice" and brain is not None:
        try:
            text = brain.hear(content)
        except Exception as e:  # unreadable audio: Elfred files on the name alone
            text = f"(could not transcribe: {str(e)[:80]})"
    text = re.sub(r"[ \t]+", " ", text).strip()
    return {"kind": kind, "text": text[:12000], "image": image}
