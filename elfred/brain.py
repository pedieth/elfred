"""Workers AI, through the Sprites Cloudflare Workers AI connector.

One connector gives Elfred his whole body: a tool-calling brain that can also
see (Llama 4 Scout), a writer (Llama 3.3 70B), ears (Whisper), a voice
(Deepgram Aura-2), knitting needles (FLUX.1 schnell) and a memory (BGE embeddings).
"""
import base64
import json
import math

from . import config, gateway


class BrainError(RuntimeError):
    pass


class Brain:
    def __init__(self, base=None, account=None):
        self._base = base
        self.account = account or config.CF_ACCOUNT_ID

    @property
    def base(self):
        if not self._base:
            self._base = gateway.gateway_url("cloudflare_workers_ai")
        return self._base

    def run(self, model, body, timeout=120, raw=False):
        if not self.account:
            raise BrainError("CF_ACCOUNT_ID is not set")
        url = f"{self.base}/accounts/{self.account}/ai/run/{model}"
        status, data, headers = gateway.request("POST", url, body, timeout=timeout, raw=raw)
        if status != 200:
            raise BrainError(f"{model} -> {status} {str(data)[:200]}")
        if raw:
            ctype = next((v for k, v in headers.items() if k.lower() == "content-type"), "")
            return data, ctype
        if isinstance(data, dict) and data.get("success") is False:
            raise BrainError(f"{model}: {data.get('errors')}")
        return data.get("result", data)

    # ---- thinking
    def chat(self, messages, tools=None, model=None, max_tokens=700, temperature=0.3):
        body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature}
        if tools:
            body["tools"] = tools
        r = self.run(model or config.AGENT_MODEL, body)
        if "choices" in r:
            msg = (r["choices"] or [{}])[0].get("message") or {}
            calls = []
            for c in msg.get("tool_calls") or []:
                fn = c.get("function") or {}
                args = fn.get("arguments") or "{}"
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                calls.append({"id": c.get("id") or fn.get("name"), "name": fn.get("name"), "args": args})
            return {"content": msg.get("content") or "", "tool_calls": calls}
        # older Workers AI response shape
        calls = [{"id": c.get("name"), "name": c.get("name"), "args": c.get("arguments") or {}}
                 for c in r.get("tool_calls") or []]
        resp = r.get("response")
        return {"content": resp if isinstance(resp, str) else json.dumps(resp or ""), "tool_calls": calls}

    def write(self, system, user, max_tokens=500, temperature=0.6):
        out = self.chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                        model=config.WRITER_MODEL, max_tokens=max_tokens, temperature=temperature)
        return out["content"].strip()

    # ---- senses
    def hear(self, audio_bytes):
        r = self.run(config.EAR_MODEL, {"audio": base64.b64encode(audio_bytes).decode()})
        return (r.get("text") or "").strip()

    def speak(self, text):
        data, ctype = self.run(config.VOICE_MODEL, {"text": text[:1900], "speaker": config.VOICE_SPEAKER},
                               raw=True)
        if "audio" not in ctype and not data[:3] == b"ID3" and not data[:2] == b"\xff\xfb":
            raise BrainError(f"voice returned {ctype or 'no audio'}: {data[:120]!r}")
        return data

    def knit(self, prompt):
        r = self.run(config.KNITTING_MODEL, {"prompt": prompt[:2000], "steps": 6})
        img = r.get("image")
        if not img:
            raise BrainError("no image")
        return base64.b64decode(img)

    def embed(self, texts):
        r = self.run(config.EMBED_MODEL, {"text": [t[:2000] for t in texts]})
        return r.get("data") or []


def cosine(a, b):
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
