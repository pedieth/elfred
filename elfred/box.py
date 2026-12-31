"""Box, through the Sprites Box connector.

The connector forwards reads, downloads, folder creation and uploads (new files
and new versions). It does not forward deletes, moves, comments, tasks, sharing
or webhooks, so Elfred is non-destructive by construction: he never moves or
deletes your originals, he files tidy renamed copies and writes his own notes.
"""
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
