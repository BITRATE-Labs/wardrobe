"""Portable item metadata. File locations and edit records stay in the local library."""

import base64
from datetime import datetime, timezone
import json
import re
from urllib.parse import urlsplit

TYPES = {
    "Clothing": ["Sets", "Tops", "Bottoms", "Dresses", "Layers", "Underlayers", "Footwear", "Feet", "Suits"],
    "Accessories": ["Accessories", "Jewelry", "Hats", "Glasses", "Props", "Flow toys", "Ears & tails"],
    "Avatars": ["Avatars", "Bodies", "Heads", "Hair", "Appearance", "Animations", "Avatar systems"],
    "Worlds": ["Worlds", "Environments", "Furniture", "Architecture", "Nature", "Lighting", "Stage & DJ",
               "World props", "World systems", "Games", "Video & audio"],
    "Resources": ["Materials", "Shaders", "Effects", "Textures", "Icons", "Tools", "Packages", "Other"],
}
KINDS = {category: kind for kind, cats in TYPES.items() for category in cats}
STATUS = ("planned", "fitted", "tested")
ITEM_FIELDS = ("key", "title", "category", "creator", "sourceUrl", "stockVersion", "notes", "fits", "thumbnail")
GROUP_FIELDS = ("key", "title", "items", "groups", "cover")
EXTRA_FIELDS = ("tags", "sources", "acquired", "files", "context")
HELD = "Removed on VRDex"
LOCAL_TAGS = frozenset({"local only", HELD.casefold()})
RENDER_TAGS = ("Mesh preview", "Poiyomi preview", "Studio finish", "Estimated finish")
MAX_FILE = 64 * 1024 * 1024


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def text(value, limit, *, needed=False):
    require(isinstance(value, str) and "\0" not in value, "Expected text")
    value = value.strip()
    require(not needed or value, "A value is required")
    require(len(value.encode("utf-16-le")) // 2 <= limit, f"Limit is {limit} characters")
    return value


def key(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,119}", value),
            "Use a stable key with letters, numbers, underscores, dots or hyphens")
    return value


def url(value):
    value = text(value, 500)
    if value:
        parts = urlsplit(value)
        require(parts.scheme == "https" and parts.hostname and parts.username is None and
                "\\" not in value and not re.search(r"[\s\x00-\x1f]", value),
                "Use the public HTTPS product page")
        require(not parts.query and not parts.fragment, "Remove tracking and private download parameters")
        require(not re.search(r"(?i)/(?:download|account|library|checkout|orders?|receipt|invoice|purchases?)(?:/|$)",
                              parts.path), "Use the listing, not an account or download link")
        _ = parts.port
    return value


def photo(value, limit):
    if value == "":
        return value
    prefix = "data:image/webp;base64,"
    require(isinstance(value, str) and len(value) <= limit and value.startswith(prefix), "Expected a small WebP")
    raw = base64.b64decode(value[len(prefix):], validate=True)
    require(len(raw) >= 30 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" and
            int.from_bytes(raw[4:8], "little") + 8 == len(raw), "Invalid WebP")
    return value


def preview_file(path, group):
    """Read a static WebP without transferring embedded metadata."""
    limit = 48000 if group else 18000
    require(path.is_file() and path.stat().st_size <= limit, "Choose a small WebP thumbnail")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    # A preview must be a single VP8/VP8L image, with optional transparency.
    chunks = []
    pos = 12
    while pos + 8 <= len(raw):
        name = raw[pos:pos + 4]
        size = int.from_bytes(raw[pos + 4:pos + 8], "little")
        chunks.append(name)
        pos += 8 + size + (size % 2)
    valid = ([b"VP8 "], [b"VP8L"], [b"VP8X", b"ALPH", b"VP8 "], [b"VP8X", b"VP8L"])
    require(pos == len(raw) and chunks in valid, "Use a static WebP without embedded metadata")
    return photo("data:image/webp;base64," + base64.b64encode(raw).decode("ascii"), limit)


def array(value, limit=10000):
    require(isinstance(value, list) and len(value) <= limit, f"Expected a list of at most {limit} entries")
    return value


def only(row, allowed):
    require(isinstance(row, dict) and row.keys() <= set(allowed), "Unexpected fields in record")


def fit(row):
    only(row, ("base", "status", "revision", "notes"))
    state = row.get("status", "planned")
    require(state in STATUS, "Unknown fit status")
    return {"base": text(row.get("base"), 120, needed=True), "status": state,
            "revision": text(row.get("revision", ""), 80), "notes": text(row.get("notes", ""), 1200)}


def item(row):
    only(row, ITEM_FIELDS)
    data = {
        "key": key(row.get("key")), "title": text(row.get("title"), 120, needed=True),
        "category": text(row.get("category", "Other"), 60), "creator": text(row.get("creator", ""), 120),
        "sourceUrl": url(row.get("sourceUrl", "")), "stockVersion": text(row.get("stockVersion", ""), 80),
        "notes": text(row.get("notes", ""), 1200),
        "fits": [fit(f) for f in array(row.get("fits", []), 12)],
        "thumbnail": photo(row.get("thumbnail", ""), 18000),
    }
    require(len(encode(data).encode()) <= 32768, "Item exceeds 32 KiB")
    return data


def group(row):
    only(row, GROUP_FIELDS)
    result = {"key": key(row.get("key")), "title": text(row.get("title"), 120, needed=True),
              "cover": photo(row.get("cover", ""), 48000)}
    for field in ("items", "groups"):
        refs = [key(k) for k in array(row.get(field, []))]
        require(len(set(refs)) == len(refs), "Duplicate link")
        result[field] = refs
    return result


def extra(row):
    only(row, EXTRA_FIELDS)
    result = {}
    for label, limit in [("tags", 80), ("files", 2048), ("sources", 240)]:
        result[label] = list(dict.fromkeys(text(v, limit, needed=True) for v in array(row.get(label, []))))
    result["acquired"] = text(row.get("acquired", ""), 30)
    result["context"] = text(row.get("context", ""), 8000)
    return result


def check_links(items, groups):
    by_key = {g["key"]: g for g in groups}
    require(len(by_key) == len(groups), "Duplicate set")
    keys = {i["key"] for i in items}
    require(len(keys) == len(items), "Duplicate item")
    require(not keys.intersection(by_key), "A set and an item share the same key")
    complete = set()

    def visit(k, stack):
        require(k in by_key, f"Unknown set {k}")
        require(k not in stack and len(stack) < 64, "Circular or very deep nesting")
        if k in complete:
            return
        g = by_key[k]
        require(set(g["items"]) <= keys, f"Missing piece in {k}")
        for child in g["groups"]:
            visit(child, stack | {k})
        complete.add(k)

    for k in by_key:
        visit(k, set())


def read_file(path):
    require(path.stat().st_size <= MAX_FILE, "File exceeds 64 MiB")
    return json.loads(path.read_text(encoding="utf-8-sig"))
