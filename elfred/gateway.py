"""Sprites connectors: find a gateway URL and call it.

The Sprite never holds a provider key. `sprite-env connectors find` returns a
gateway URL; the gateway recognises this Sprite and attaches the credential
stored in the Fly.io organization, within the connector's access policy.
"""
import json
import os
import subprocess
import urllib.error
import urllib.request

_cache = {}


class GatewayError(RuntimeError):
    pass


def gateway_url(provider):
    if provider in _cache:
        return _cache[provider]
    env = os.environ.get(provider.upper() + "_GATEWAY")
    if env:
        _cache[provider] = env.rstrip("/")
        return _cache[provider]
    try:
        out = subprocess.run(["sprite-env", "connectors", "find", provider],
                             capture_output=True, text=True, timeout=30)
        found = json.loads(out.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise GatewayError(f"cannot look up connector {provider}: {e}") from e
    if found.get("match") != "connected":
        raise GatewayError(f"connector {provider} is not available to this Sprite ({found.get('match')})")
    _cache[provider] = found["connector"]["gateway_base_url"].rstrip("/")
    return _cache[provider]


def request(method, url, body=None, headers=None, timeout=60, raw=False):
    """Small HTTP helper. Returns (status, json-or-bytes, response headers)."""
    headers = dict(headers or {})
    data = None
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload, status, rh = r.read(), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        payload, status, rh = e.read(), e.code, dict(e.headers or {})
    except urllib.error.URLError as e:
        raise GatewayError(f"{method} {url.split('/v1/gateway/')[0]}: {e.reason}") from e
    if raw:
        return status, payload, rh
    try:
        return status, json.loads(payload or b"{}"), rh
    except ValueError:
        return status, {"_raw": payload[:300].decode("utf-8", "replace")}, rh
