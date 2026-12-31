"""Box, through the Sprites Box connector."""
import json
import uuid

from . import gateway


class BoxError(RuntimeError):
    pass


def bmp(text):
    """Box rejects characters outside the Basic Multilingual Plane in some fields."""
    return "".join(ch for ch in str(text) if ord(ch) <= 0xFFFF).strip()


class Box:
    def __init__(self, base=None):
        self._base = base

    @property
    def base(self):
        if not self._base:
            self._base = gateway.gateway_url("box")
        return self._base

    def call(self, method, path, body=None, timeout=60, raw=False, ok=(200, 201, 204)):
        status, data, _ = gateway.request(method, self.base + path, body, timeout=timeout, raw=raw)
        if status not in ok:
            raise BoxError(f"Box {method} {path.split('?')[0]} -> {status} {str(data)[:200]}")
        return data

    # ---- folders
    def ensure_folder(self, name, parent_id):
        name = bmp(name)
        status, data, _ = gateway.request("POST", self.base + "/2.0/folders",
                                          {"name": name, "parent": {"id": parent_id}})
        if status in (200, 201):
            return data["id"]
        if status == 409:
            for c in data.get("context_info", {}).get("conflicts", []):
                if c.get("type") == "folder":
                    return c["id"]
        raise BoxError(f"cannot create folder {name!r}: {status} {str(data)[:200]}")

    def list_files(self, folder_id, limit=200):
        d = self.call("GET", f"/2.0/folders/{folder_id}/items?fields=id,name,size,type,created_at&limit={limit}")
        return [e for e in d.get("entries", []) if e.get("type") == "file"]

    # ---- files
    def me(self):
        return self.call("GET", "/2.0/users/me?fields=id,name,login")

    def download(self, file_id):
        return self.call("GET", f"/2.0/files/{file_id}/content", raw=True, timeout=120)

    def move(self, file_id, folder_id, new_name=None):
        body = {"parent": {"id": folder_id}}
        if new_name:
            body["name"] = new_name
        status, data, _ = gateway.request("PUT", self.base + f"/2.0/files/{file_id}", body)
        return status, data

    def _emoji_safe(self, method, path, body, text_key):
        """Try with emoji first (they make Elfred Elfred); retry BMP-only if Box refuses."""
        try:
            return self.call(method, path, body)
        except BoxError as e:
            if " 400 " not in str(e):
                raise
            body = dict(body, **{text_key: bmp(body[text_key])})
            return self.call(method, path, body)

    def annotate(self, file_id, description=None, tags=None):
        body = {"description": (description or "")[:256]}
        if tags is not None:
            body["tags"] = [bmp(t) for t in tags[:10] if bmp(t)]
        return self._emoji_safe("PUT", f"/2.0/files/{file_id}?fields=id", body, "description")

    def comment(self, file_id, message):
        return self._emoji_safe("POST", "/2.0/comments", {"item": {"type": "file", "id": file_id},
                                                          "message": message[:1000]}, "message")

    def task(self, file_id, message, due_at_iso, assignee_id=None):
        t = self._emoji_safe("POST", "/2.0/tasks", {"item": {"type": "file", "id": file_id}, "action": "complete",
                                                    "message": message[:250], "due_at": due_at_iso}, "message")
        if assignee_id:
            self.call("POST", "/2.0/task_assignments", {"task": {"type": "task", "id": t["id"]},
                                                        "assign_to": {"id": assignee_id}})
        return t["id"]

    def upload(self, name, content, parent_id, replace_file_id=None):
        """Multipart upload; Box wants the attributes part before the file part."""
        boundary = "elfred" + uuid.uuid4().hex
        attrs = json.dumps({"name": bmp(name), "parent": {"id": parent_id}})
        body = b"".join([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"attributes\"\r\n\r\n{attrs}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"f\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n".encode(),
            content, f"\r\n--{boundary}--\r\n".encode()])
        path = f"/upload/files/{replace_file_id}/content" if replace_file_id else "/upload/files/content"
        status, data, _ = gateway.request("POST", self.base + path, body, timeout=120,
                                          headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        if status in (200, 201):
            return data["entries"][0]["id"]
        if status == 409 and not replace_file_id:
            conflict = data.get("context_info", {}).get("conflicts", {})
            if isinstance(conflict, dict) and conflict.get("id"):
                return self.upload(name, content, parent_id, replace_file_id=conflict["id"])
        raise BoxError(f"upload {name!r} -> {status} {str(data)[:200]}")

    # ---- webhooks (instant wake)
    def ensure_webhook(self, folder_id, address):
        hooks = self.call("GET", "/2.0/webhooks?limit=100").get("entries", [])
        for h in hooks:
            if h.get("target", {}).get("id") == folder_id and h.get("address") == address:
                return h["id"]
        status, data, _ = gateway.request("POST", self.base + "/2.0/webhooks", {
            "target": {"id": folder_id, "type": "folder"}, "address": address,
            "triggers": ["FILE.UPLOADED"]})
        if status in (200, 201):
            return data["id"]
        raise BoxError(f"webhook -> {status} {str(data)[:200]}")
