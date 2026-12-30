"""Local connection, synchronized revisions and field-level conflict review."""

from dataclasses import asdict
import json
from pathlib import Path

from . import merge, model as m, remote, store, vault


def settings(db):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='wardrobe_sync'").fetchone()
    if not exists:
        return {}
    row = db.execute("SELECT config FROM wardrobe_sync WHERE id=1").fetchone()
    return json.loads(row[0]) if row else {}


def stamp(db):
    return db.execute("SELECT coalesce(sum(rev),0) FROM cards").fetchone()[0]


def status(db):
    conf = settings(db)
    current = stamp(db)
    return dict(connected=bool(conf.get("secret")), paused=conf.get("paused", False), stamp=current,
                dirty=conf.get("checked") != current,
                last=conf.get("last", ""), issue=conf.get("issue", ""), conflicts=conf.get("pending", []),
                uploaded=conf.get("uploaded", 0), downloaded=conf.get("downloaded", 0))


def _config(db, conf):
    db.execute("UPDATE wardrobe_sync SET config=? WHERE id=1", (m.encode(conf),))


def policy(folder):
    path = Path(folder) / "sync-policy.json"
    data = m.read_file(path) if path.exists() else {}
    merge.Privacy(data, {})
    return data


def set_connection(db, account, name, rules):
    store.open_write(db)
    old = settings(db)
    m.require(not old or old["account"] == account, "Reconnect with the original VRDex account.")
    if old:
        m.require(rules == old["policy"], "Check the local privacy settings before reconnecting.")
        _config(db, {**old, "secret": name, "issue": "", "paused": False})
    else:
        db.execute("CREATE TABLE IF NOT EXISTS wardrobe_sync (id INTEGER PRIMARY KEY, config TEXT NOT NULL,"
                   " snapshot TEXT NOT NULL, conflicts TEXT NOT NULL)")
        conf = dict(account=account, secret=name, policy=rules)
        db.execute("INSERT INTO wardrobe_sync VALUES(1,?,?,?)",
                   (m.encode(conf), m.encode(asdict(remote.Snapshot(account, -1, -1, {}))), "{}"))
    return old.get("secret")


def authorize(db, folder, account, token):
    account = m.key(account)
    rules = policy(folder)
    client = remote.Client(token)
    remote.account_head(client, account, -1)
    name = vault.save(folder, token)
    try:
        previous = set_connection(db, account, name, rules)
        db.commit()
    except Exception:
        vault.drop(folder, name)
        raise
    vault.drop(folder, previous)


def control(db, folder, action):
    store.open_write(db)
    conf = settings(db)
    m.require(conf.get("secret"), "Connect a VRDex account first.")
    if action == "forget":
        old = conf.pop("secret")
        _config(db, {**conf, "paused": True, "issue": ""})
        db.commit()
        vault.drop(folder, old)
    else:
        m.require(action in ("pause", "resume"), "Unknown sync action")
        _config(db, {**conf, "paused": action == "pause", "issue": ""})


def _read(db):
    row = db.execute("SELECT snapshot,conflicts FROM wardrobe_sync WHERE id=1").fetchone()
    return remote.Snapshot(**json.loads(row[0])), json.loads(row[1])


def _save(db, conf, snapshot, pending):
    conf["pending"] = list(pending)
    conf["version"] = snapshot.version
    db.execute("UPDATE wardrobe_sync SET config=?,snapshot=?,conflicts=? WHERE id=1",
               (m.encode(conf), m.encode(asdict(snapshot)), m.encode(pending)))


def _download(db, key, card, entry, held=False):
    local = card["local"].copy() if card else m.extra({})
    if held:
        local["tags"] = [*local["tags"], merge.HELD]
    if card and card["entry"] == entry and not held:
        return False
    kind = "group" if merge.group(entry) else "item"
    previous = card["entry"] if card else {}
    fields = [k for k, value in entry.items() if value != previous.get(k)]
    if "thumbnail" in fields or "cover" in fields:
        local["tags"] = [t for t in local["tags"] if t not in m.RENDER_TAGS]
    summary = "Updated on VRDex · " + ", ".join(fields) if card else "Added from VRDex"
    if held:
        summary = "Removed on VRDex. Kept the local copy."
    store._write(db, kind, entry, local, {"origin": "sync", "summary": summary},
                 card["revision"] if card else 0)
    return True


def _plan(cards, previous, pending, snapshot, rules):
    baseline = previous.records.copy()
    for key, problem in pending.items():
        if problem["base"] is not None:
            baseline[key] = problem["base"]
        else:
            baseline.pop(key, None)
    return merge.reconcile(cards, baseline, snapshot.records, rules)


def _unchanged(db, client, conf):
    # An idle check needs one small header and no picture or history reads.
    if conf.get("checked") != stamp(db) or "version" not in conf:
        return False
    head = remote.account_head(client, conf["account"], conf["version"])
    if head["version"] != conf["version"]:
        return False
    store.open_write(db)
    if settings(db) != conf or conf["checked"] != stamp(db):
        db.rollback()
        return False
    _config(db, {**conf, "last": m.now(), "issue": ""})
    return True


def synchronize(db, client, conf):
    # Never hold SQLite's writer lock during network I/O. If the editor changed
    # something during transfer, the next pass merges from the last agreed state.
    if _unchanged(db, client, conf):
        return status(db)
    db.execute("BEGIN")
    try:
        current = stamp(db)
        previous, pending = _read(db)
        cards = {c["entry"]["key"]: c for c in store.cards(db)}
    finally:
        db.rollback()
    remote_copy = remote.fetch(client, previous)
    result = _plan(cards, previous, pending, remote_copy, conf["policy"])
    uploaded = sum(v != remote_copy.records.get(k) for k, v in result.remote.items())
    committed = remote.push(client, remote_copy, result.remote)
    store.open_write(db)
    if current != stamp(db) or settings(db) != conf:
        raise remote.SyncError("Local edits arrived during sync. Checking again.", 3)
    downloaded = sum(_download(db, k, cards.get(k), row, k in result.held)
                     for k, row in result.local.items())
    conf.update(last=m.now(), issue="", uploaded=uploaded, downloaded=downloaded, checked=stamp(db))
    for key, issue in result.conflicts.items():
        issue["revision"] = cards[key]["revision"]
    _save(db, conf, committed, result.conflicts)
    return status(db)


def _problem(db, key):
    conf = settings(db)
    m.require(key in conf.get("pending", []), "This difference has already been resolved.")
    snapshot, pending = _read(db)
    card = store.find(db, key)
    m.require(card["revision"] == pending[key]["revision"], "The local version changed. Sync again first.")
    return conf, snapshot, pending, card


def difference(db, key):
    conf, snapshot, pending, card = _problem(db, key)
    data = pending[key]
    fields = data["fields"]
    private = merge.Privacy(conf["policy"], {c["entry"]["key"]: c for c in store.cards(db)})
    ours = private.separate(card["entry"])
    return dict(key=key, title=card["entry"]["title"], revision=card["revision"], version=snapshot.version,
                fields=fields, local={f: ours[f] for f in fields},
                cloud={f: snapshot.records[key][f] for f in fields})


def resolve(db, body):
    store.open_write(db)
    key = m.key(body.get("key"))
    conf, snapshot, pending, card = _problem(db, key)
    m.require(card["revision"] == body.get("revision") and snapshot.version == body.get("version"),
              "A version changed. Review both copies again.")
    choice = body.get("choice")
    m.require(choice in ("local", "cloud"), "Choose which value to keep.")
    cards = {c["entry"]["key"]: c for c in store.cards(db)}
    rules = merge.Privacy(conf["policy"], cards)
    picked = card["entry"] if choice == "local" else snapshot.records[key]
    info = pending.pop(key)
    entry = {**info["combined"], **{f: picked[f] for f in info["fields"]}}
    full = rules.separate(entry, card["entry"])
    merge.validate({k: full if k == key else c["entry"] for k, c in cards.items()})
    _download(db, key, card, full)
    conf.pop("checked", None)
    _save(db, conf, snapshot, pending)
    return status(db)
