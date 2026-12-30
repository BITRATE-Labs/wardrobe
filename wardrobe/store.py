"""Transactional library, additive imports, and per-item history."""

from contextlib import contextmanager
import hashlib
import json
import re
from pathlib import Path
import sqlite3

from . import model as m

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, rev INTEGER NOT NULL,
    data TEXT NOT NULL, extra TEXT NOT NULL, touched TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
    card TEXT NOT NULL REFERENCES cards(id), rev INTEGER NOT NULL, stamp TEXT NOT NULL,
    event TEXT NOT NULL, data TEXT NOT NULL, extra TEXT NOT NULL, PRIMARY KEY(card,rev)
);
"""
FORMAT = "wardrobe.intake/1"


class Conflict(ValueError):
    pass


def home(path):
    folder = Path(path).expanduser().resolve()
    source = Path(__file__).resolve().parent
    if (source.parent / "pyproject.toml").is_file():
        source = source.parent
    m.require(not folder.is_relative_to(source), "Choose a library outside the program folder")
    return folder


@contextmanager
def connect(path):
    root = home(path)
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    db = sqlite3.connect(root / "wardrobe.sqlite3", timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()


def open_write(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")


def unpack(row):
    return {"revision": row["rev"], "kind": row["kind"], "updated": row["touched"],
            "entry": json.loads(row["data"]), "local": json.loads(row["extra"])}


def find(db, identity):
    row = db.execute("SELECT * FROM cards WHERE id=?", (m.key(identity),)).fetchone()
    m.require(row, f"Unknown key {identity}")
    return unpack(row)


def cards(db):
    return [unpack(row) for row in db.execute("SELECT * FROM cards ORDER BY rowid")]


def history(db, identity):
    find(db, identity)
    rows = db.execute("SELECT rev,stamp,event FROM journal WHERE card=? ORDER BY rev DESC", (identity,))
    return [dict(revision=r["rev"], date=r["stamp"], **json.loads(r["event"])) for r in rows]


def activity_index(db, key=None):
    """Keep import housekeeping in full history, separate from the last hands-on edit."""
    query = "SELECT card,rev,stamp,event FROM journal"
    args = ()
    if key is not None:
        query += " WHERE card=?"
        args = (key,)
    out = {}
    for row in db.execute(query + " ORDER BY card,rev DESC", args):
        event = json.loads(row["event"])
        if event.get("origin") == "import":
            continue
        details = [event.get(k) for k in ("project", "version", "test", "next")]
        if row["rev"] == 1 and not any(details):
            continue
        activity = out.setdefault(row["card"], dict(
            lastEdit=event["summary"], lastRevision=row["rev"], editedAt=row["stamp"], editCount=0, words=[]))
        activity["editCount"] += 1
        activity["words"].extend(filter(None, [event["summary"], *details]))
    for activity in out.values():
        activity["editText"] = " ".join(activity.pop("words"))
    return out


def edit_index(db):
    return {key: value["editText"] for key, value in activity_index(db).items()}


def _write(db, kind, entry, local, event, rev=0):
    stamp = m.now()
    k = entry["key"]
    data, ext = m.encode(entry), m.encode(local)
    revision = rev + 1
    if not rev:
        db.execute("INSERT INTO cards VALUES (?,?,?,?,?,?)", (k, kind, revision, data, ext, stamp))
    else:
        changed = db.execute("UPDATE cards SET rev=?,data=?,extra=?,touched=? WHERE id=? AND rev=?",
                             (revision, data, ext, stamp, k, rev))
        if changed.rowcount != 1:
            raise Conflict("This record changed. Reopen it before saving.")
    db.execute("INSERT INTO journal VALUES (?,?,?,?,?,?)", (k, revision, stamp, m.encode(event), data, ext))
    return revision


def split(rows):
    return ([r["entry"] for r in rows if r["kind"] == "item"],
            [r["entry"] for r in rows if r["kind"] == "group"])


def _prepare(payload):
    m.only(payload, ("format", "items", "groups", "local"))
    fmt = payload.get("format")
    m.require(fmt in ("vrdex.library/1", "vrdex.library/2", FORMAT), "Unsupported import format")
    m.require(fmt == FORMAT or "local" not in payload, "Local evidence needs an intake file")
    items = [m.item(row) for row in m.array(payload.get("items", []))]
    groups = [m.group(row) for row in m.array(payload.get("groups", []))]
    m.check_links(items, groups)
    extras = payload.get("local", {})
    m.require(isinstance(extras, dict) and set(extras) <= {x["key"] for x in items + groups},
              "Local evidence refers to an unknown key")
    return [(kind, row, m.extra(extras.get(row["key"], {}))) for kind, rows in (
        ("item", items), ("group", groups)) for row in rows]


def ingest(db, payload, *, preview=False, fill_images=False):
    """Add missing cards. Only private intake can attach evidence to existing cards."""
    incoming = _prepare(payload)
    open_write(db)
    db.execute("SAVEPOINT intake")
    try:
        return _ingest(db, incoming, payload["format"] == FORMAT, preview, fill_images)
    except BaseException:
        db.execute("ROLLBACK TO intake")
        raise
    finally:
        db.execute("RELEASE intake")


def _update_existing(db, prior, entry, ext, result, preview, fill_images):
    current = prior["entry"]
    field = "cover" if prior["kind"] == "group" else "thumbnail"
    changes = []
    if current == entry:
        result["unchanged"] += 1
    elif entry[field] and not current[field] and {**entry, field: ""} == current:
        if fill_images:
            current = entry
            result.setdefault("filled", []).append(entry["key"])
            changes.append("Added missing image")
        else:
            result.setdefault("fillable", []).append(entry["key"])
    else:
        result["different"].append(entry["key"])
    if prior["local"] != ext:
        changes.append("Linked new source evidence")
        result["enriched"] += 1
    if changes and not preview:
        _write(db, prior["kind"], current, ext, {"summary": ". ".join(changes), "origin": "import"}, prior["revision"])


def _ingest(db, incoming, private, preview, fill_images):
    existing = {c["entry"]["key"]: c for c in cards(db)}
    result = {"items": 0, "groups": 0, "unchanged": 0, "different": [], "enriched": 0}
    for kind, entry, local in incoming:
        k = entry["key"]
        prior = existing.get(k)
        if prior:
            m.require(prior["kind"] == kind, f"Key used for a different record type: {k}")
            ext = merge_evidence(prior["local"], local) if private else prior["local"]
            _update_existing(db, prior, entry, ext, result, preview, fill_images)
            continue
        result[kind + "s"] += 1
        if not preview:
            _write(db, kind, entry, local, {"summary": "Added to library"})
    return result


def merge_evidence(previous, incoming):
    out = previous.copy()
    for k in ("sources", "tags", "files"):
        out[k] = list(dict.fromkeys(previous[k] + incoming[k]))
    for k in ("acquired", "context"):
        if not out[k]:
            out[k] = incoming[k]
    return m.extra(out)


def save(db, kind, entry, local, rev, event):
    m.require(kind in ("item", "group"), "Choose an item or a set")
    m.require(type(rev) is int and rev >= 0, "Invalid revision")
    entry = (m.item if kind == "item" else m.group)(entry)
    local = m.extra(local)
    open_write(db)
    identity = entry["key"]
    row = db.execute("SELECT kind,rev FROM cards WHERE id=?", (identity,)).fetchone()
    if (row and (row["rev"] != rev or row["kind"] != kind)) or (not row and rev):
        raise Conflict("This key exists or its revision changed. Reload the record.")
    if kind == "group":
        items, groups = split(cards(db))
        m.check_links(items, [g for g in groups if g["key"] != identity] + [entry])
    m.only(event, ("summary", "project", "version", "test", "next", "artifacts", "links"))
    note = {"summary": m.text(event.get("summary"), 1200, needed=True)}
    for field, limit in (("project", 160), ("version", 120), ("test", 1800), ("next", 1800)):
        if event.get(field):
            note[field] = m.text(event[field], limit)
    if "links" in event:
        note["links"] = m.extra({"files": event["links"]})["files"]
    if event.get("artifacts"):
        files = m.array(event["artifacts"], 64)
        for f in files:
            m.only(f, ("path", "sha256", "bytes"))
            m.text(f.get("path"), 2048, needed=True)
            digest = f.get("sha256")
            m.require(isinstance(digest, str) and re.fullmatch(r"[a-fA-F0-9]{64}", digest),
                      "Expected a SHA-256 file fingerprint")
            m.require(type(f.get("bytes")) is int and f["bytes"] >= 0, "Invalid file size")
        note["artifacts"] = files
    return _write(db, kind, entry, local, note, rev)


def fingerprint(path):
    """Only the CLI reads files explicitly named by its caller."""
    p = Path(path).expanduser().resolve(strict=True)
    m.require(p.is_file(), "Choose a regular file")
    before = p.stat()
    with p.open("rb") as f:
        hash_value = hashlib.file_digest(f, "sha256").hexdigest()
    after = p.stat()
    m.require(before.st_mtime_ns == after.st_mtime_ns and before.st_size == after.st_size,
              "File changed while reading. Try again after saving.")
    return {"path": str(p), "sha256": hash_value, "bytes": after.st_size}


def capture(db, identity, note, files=(), *, revision=None, base="", state="", links=None, picture=None):
    """Append a private finding and optionally advance a named fit."""
    artifacts = [fingerprint(p) for p in files]
    open_write(db)
    current = find(db, identity)
    entry, local, rev = current["entry"], current["local"], current["revision"]
    if revision is not None and rev != revision:
        raise Conflict(f"Expected revision {revision}, found {rev}")
    if picture is not None:
        m.require(revision is not None, "Updating a picture requires --if-revision")
        group = current["kind"] == "group"
        entry["cover" if group else "thumbnail"] = m.preview_file(picture, group)
        local["tags"] = [t for t in local["tags"] if t not in m.RENDER_TAGS]
    references = m.extra({"files": [] if links is None else links})["files"]
    if references:
        note = {**note, "links": references}
    if artifacts:
        note = {**note, "artifacts": artifacts}
    paths = references + [f["path"] for f in artifacts]
    local["files"] = list(dict.fromkeys(local["files"] + paths))
    if base:
        m.require(current["kind"] == "item", "Fits belong to individual items")
        base = m.text(base, 120, needed=True)
        fits = entry["fits"]
        matches = [f for f in fits if f["base"].casefold() == base.casefold()]
        m.require(len(matches) <= 1, "Choose a unique base in the editor first")
        if not matches:
            fits.append(m.fit({"base": base}))
        target = matches[0] if matches else fits[-1]
        if note.get("version"):
            target["revision"] = note["version"]
        if state:
            target["status"] = state
    else:
        m.require(not state, "Specify a base when changing fit status")
    return save(db, current["kind"], entry, local, rev, note)


def restore(db, identity, at, expected):
    open_write(db)
    card = find(db, identity)
    m.require(type(at) is int and 0 < at < card["revision"], "Choose an older revision")
    row = db.execute("SELECT data,extra FROM journal WHERE card=? AND rev=?", (identity, at)).fetchone()
    m.require(row, "Revision not found")
    local = json.loads(row["extra"])
    # Restoring a picture or a fit must never silently opt the card back into sync.
    private = [tag for tag in card["local"]["tags"] if tag.casefold() in m.LOCAL_TAGS]
    local["tags"] = [t for t in local["tags"] if t.casefold() not in m.LOCAL_TAGS] + private
    return save(db, card["kind"], json.loads(row["data"]), local, expected,
                {"summary": f"Restored revision {at}"})


def portable(db):
    items, groups = split(cards(db))
    return {"format": "vrdex.library/2", "items": items, "groups": groups}


def backup(db, destination):
    """Copy committed data and history. Never replace a previous backup."""
    m.require(not db.in_transaction, "Finish the current edit before creating a backup")
    dest = Path(destination).expanduser().resolve()
    home(dest.parent)
    with dest.open("xb"):
        pass
    try:
        copy = sqlite3.connect(dest)
        try:
            db.backup(copy)
            m.require(copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "Invalid backup")
        finally:
            copy.close()
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return str(dest)
