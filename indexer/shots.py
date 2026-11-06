"""
Screenshots kept in Catalyst Stratus, so they stay with a bug when it moves to someone else.

Flux sends each screenshot here as well as to the person holding the bug. Every ticket card
then links to one page that shows all of that ticket's screenshots.

Layout in the bucket, one folder per project of each org (the folder name is a hash, so
project names never appear in the bucket):
    <folder>/<record id>/<n>-<file name>   the images
    <folder>/<record id>/list.json         that ticket's images, oldest first
    <folder>/tickets.json                  record ids that have images, for clearing a project
Every object is written with a time to live (STRATUS_TTL_DAYS, default 90), so old
screenshots go away on their own; removing a project or sweeping tickets deletes them sooner.

The bucket is reached with the same Zoho Self Client as QuickML, so its refresh token needs
the Stratus.fileop.CREATE and Stratus.fileop.READ scopes, and ZohoCatalyst.buckets.objects.DELETE
for clearing.
"""
import hashlib
import hmac
import json
import re
from urllib.parse import quote, urlparse

import requests

MAX_BYTES = 10 * 1024 * 1024
MAX_PER_TICKET = 30
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
               "gif": "image/gif", "webp": "image/webp"}
RECORD_RE = re.compile(r"^[0-9]{1,30}$")
TOKEN_RE = re.compile(r"^([a-f0-9]{24})\.([0-9]{1,30})\.([a-f0-9]{24})$")


class ShotsError(Exception):
    pass


def configured(cfg):
    return bool(cfg and cfg.get("url") and cfg.get("token"))


def folder(scoped_namespace):
    return hashlib.sha256(scoped_namespace.encode()).hexdigest()[:24]


def image_type(name, given=""):
    """The image type of an upload, from its name or the type it was sent with; None if not an image."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in IMAGE_TYPES:
        return IMAGE_TYPES[ext]
    given = (given or "").split(";")[0].strip().lower()
    return given if given in IMAGE_TYPES.values() else None


def safe_name(name):
    """A file name that Stratus accepts as part of a key."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r'[^A-Za-z0-9._-]+', "-", name).strip("-.") or "screenshot"
    return name[-80:]


def link_token(secret, scoped_namespace, record_id):
    """A link to one ticket's screenshots. It is signed, so it cannot be guessed or changed."""
    base = f"{folder(scoped_namespace)}.{record_id}"
    sig = hmac.new(secret.encode(), ("shots:" + base).encode(), hashlib.sha256).hexdigest()[:24]
    return f"{base}.{sig}"


def read_token(secret, token):
    """(folder, record id) for a valid link token, else None."""
    m = TOKEN_RE.match(token or "")
    if not m:
        return None
    base = f"{m.group(1)}.{m.group(2)}"
    sig = hmac.new(secret.encode(), ("shots:" + base).encode(), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(sig, m.group(3)):
        return None
    return m.group(1), m.group(2)


def _headers(cfg, extra=None):
    h = {"Authorization": f"Zoho-oauthtoken {cfg['token']()}"}
    h.update(extra or {})
    return h


def _url(cfg, key):
    return cfg["url"].rstrip("/") + "/" + quote(key, safe="/._-")


def _put(cfg, key, data, content_type):
    ttl = int(cfg.get("ttl_days") or 90) * 86400
    resp = requests.put(_url(cfg, key), data=data, timeout=30, headers=_headers(cfg, {
        "Content-Type": content_type, "overwrite": "true", "expires-after": str(max(ttl, 60))}))
    if resp.status_code not in (200, 201):
        raise ShotsError(f"Stratus refused the upload ({resp.status_code})")


def _get(cfg, key):
    """(bytes, content type) of an object, or (None, None) when it does not exist."""
    resp = requests.get(_url(cfg, key), timeout=30, headers=_headers(cfg))
    if resp.status_code == 404:
        return None, None
    if resp.status_code != 200:
        raise ShotsError(f"Stratus refused the download ({resp.status_code})")
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")


def _get_json(cfg, key, default):
    data, _ = _get(cfg, key)
    if data is None:
        return default
    try:
        return json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return default


def listing(cfg, folder_name, record_id):
    """The ticket's screenshots, oldest first: [{"key", "name", "type", "size"}]."""
    items = _get_json(cfg, f"{folder_name}/{record_id}/list.json", [])
    return items if isinstance(items, list) else []


def add(cfg, scoped_namespace, record_id, files):
    """Store images for one ticket. files: [(name, content type, bytes)]. Returns the total count."""
    if not RECORD_RE.match(record_id):
        raise ValueError("record_id must be digits")
    fold = folder(scoped_namespace)
    items = listing(cfg, fold, record_id)
    for name, ctype, data in files:
        if len(items) >= MAX_PER_TICKET:
            break
        n = len(items) + 1
        key = f"{fold}/{record_id}/{n}-{safe_name(name)}"
        _put(cfg, key, data, ctype)
        items.append({"key": key, "name": name[:120], "type": ctype, "size": len(data)})
    _put(cfg, f"{fold}/{record_id}/list.json", json.dumps(items).encode(), "application/json")
    known = _get_json(cfg, f"{fold}/tickets.json", [])
    if not isinstance(known, list):
        known = []
    if record_id not in known:
        known.append(record_id)
        _put(cfg, f"{fold}/tickets.json", json.dumps(known).encode(), "application/json")
    return len(items)


def fetch(cfg, folder_name, record_id, number):
    """(bytes, content type, name) of a ticket's nth screenshot (1 is the first), or None."""
    items = listing(cfg, folder_name, record_id)
    if number < 1 or number > len(items):
        return None
    item = items[number - 1]
    data, ctype = _get(cfg, item["key"])
    if data is None:
        return None
    return data, item.get("type") or ctype, item.get("name", "")


def _bucket_name(cfg):
    host = urlparse(cfg["url"]).hostname or ""
    name = host.split(".")[0]
    return name[:-len("-development")] if name.endswith("-development") else name


def _delete(cfg, keys):
    """Delete objects through the Catalyst API. Needs CATALYST_PROJECT_ID; skipped without it."""
    if not keys or not cfg.get("project_id"):
        return False
    api = (cfg.get("api") or "https://api.catalyst.zoho.com").rstrip("/")
    extra = {"Content-Type": "application/json"}
    if "-development." in cfg["url"]:
        extra["Environment"] = "Development"
    ok = True
    for start in range(0, len(keys), 100):
        resp = requests.put(f"{api}/baas/v1/project/{cfg['project_id']}/bucket/object",
                            params={"bucket_name": _bucket_name(cfg)},
                            json={"objects": [{"key": k} for k in keys[start:start + 100]]},
                            headers=_headers(cfg, extra), timeout=30)
        ok = ok and resp.status_code == 200
    return ok


def clear(cfg, scoped_namespace):
    """Delete every screenshot of one project. Returns True when the delete was sent and accepted."""
    fold = folder(scoped_namespace)
    known = _get_json(cfg, f"{fold}/tickets.json", [])
    keys = []
    for record_id in known if isinstance(known, list) else []:
        if RECORD_RE.match(str(record_id)):
            keys += [item["key"] for item in listing(cfg, fold, str(record_id)) if "key" in item]
            keys.append(f"{fold}/{record_id}/list.json")
    keys.append(f"{fold}/tickets.json")
    return _delete(cfg, keys)
