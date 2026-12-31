"""In-memory stand-ins for Box and Workers AI, so tests never touch the network."""
import itertools

_ids = itertools.count(1000)


class FakeBox:
    def __init__(self):
        self.folders = {"0": {"name": "All Files", "parent": None}}
        self.files = {}      # id -> {name, parent, content, description, tags}
        self.comments = []   # (file_id, message)
        self.tasks = []      # (file_id, message, due_at, assignee)
        self.hooks = []
        self.calls = []

    def ensure_folder(self, name, parent_id):
        for fid, f in self.folders.items():
            if f["name"] == name and f["parent"] == parent_id:
                return fid
        fid = str(next(_ids))
        self.folders[fid] = {"name": name, "parent": parent_id}
        return fid

    def add_file(self, name, content, parent):
        fid = str(next(_ids))
        self.files[fid] = {"name": name, "parent": parent, "content": content, "description": "", "tags": []}
        return fid

    def list_files(self, folder_id, limit=200):
        return [{"id": k, "name": v["name"], "size": len(v["content"]), "type": "file"}
                for k, v in self.files.items() if v["parent"] == folder_id]

    def me(self):
        return {"id": "u1", "name": "Test Human"}

    def download(self, file_id):
        self.calls.append(("download", file_id))
        return self.files[file_id]["content"]

    def move(self, file_id, folder_id, new_name=None):
        self.calls.append(("move", file_id, folder_id))
        f = self.files[file_id]
        name = new_name or f["name"]
        if any(v["name"] == name and v["parent"] == folder_id for k, v in self.files.items() if k != file_id):
            return 409, {}
        f["parent"], f["name"] = folder_id, name
        return 200, {"id": file_id}

    def annotate(self, file_id, description=None, tags=None):
        self.files[file_id]["description"] = description
        self.files[file_id]["tags"] = tags
        return {"id": file_id}

    def comment(self, file_id, message):
        self.comments.append((file_id, message))

    def task(self, file_id, message, due_at_iso, assignee_id=None):
        self.tasks.append((file_id, message, due_at_iso, assignee_id))
        return f"t{len(self.tasks)}"

    def upload(self, name, content, parent_id, replace_file_id=None):
        for k, v in self.files.items():
            if v["name"] == name and v["parent"] == parent_id:
                v["content"] = content
                return k
        return self.add_file(name, content, parent_id)

    def ensure_webhook(self, folder_id, address):
        self.hooks.append((folder_id, address))
        return "h1"


class FakeBrain:
    """Replays scripted tool calls; `script` is a list of lists of (name, args)."""

    def __init__(self, script=None, fail=False):
        self.script = list(script or [])
        self.fail = fail
        self.seen = []

    def chat(self, messages, tools=None, model=None, max_tokens=700, temperature=0.3):
        self.seen.append(messages)
        if self.fail:
            raise RuntimeError("snowed in")
        if tools and self.script:
            calls = self.script.pop(0)
            return {"content": "", "tool_calls": [{"id": f"c{i}", "name": n, "args": a} for i, (n, a) in enumerate(calls)]}
        return {"content": "Ho ho ho, the electricity bill is due January ninth.", "tool_calls": []}

    def write(self, system, user, max_tokens=500, temperature=0.6):
        if self.fail:
            raise RuntimeError("snowed in")
        return "Ho ho ho! Elf Radio here. Pay the electricity bill by January ninth. Jingle out!"

    def embed(self, texts):
        if self.fail:
            raise RuntimeError("snowed in")
        out = []
        for t in texts:
            t = t.lower()
            out.append([t.count("power") + t.count("electric"), t.count("gift") + t.count("scarf"), 1.0])
        return out

    def hear(self, audio):
        return "remind me to buy mum a red scarf before the twentieth"

    def speak(self, text):
        return b"ID3fakeaudio"

    def knit(self, prompt):
        return b"\xff\xd8\xff fake jpeg"
