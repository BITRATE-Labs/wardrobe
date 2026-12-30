"""The same library from a terminal, script or browser."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from . import inventory, model as m, store


def parser():
    app = argparse.ArgumentParser(prog="wardrobe", description="Local asset library and edit log")
    app.add_argument("--library", default=os.getenv("WARDROBE_LIBRARY") or Path.home() / ".wardrobe",
                     help="Folder for the private database (or set WARDROBE_LIBRARY)")
    app.add_argument("--json", action="store_true", help="Print results as JSON")
    subs = app.add_subparsers(dest="command")
    for name, text in (("ui", "Open the editor"), ("demo", "Try a disposable sample collection")):
        p = subs.add_parser(name, help=text)
        p.add_argument("--no-browser", action="store_true", help="Only print the local address")
        p.add_argument("--port", type=int, default=0)
    p = subs.add_parser("search", help="Find an item, set, source file or tag")
    p.add_argument("query", nargs="*", metavar="word")
    p.add_argument("--category")
    p.add_argument("--base")
    subs.add_parser("stats", help="Count sets, items and working records")
    subs.add_parser("sync", help="Exchange changes with the paired VRDex account now")
    subs.add_parser("sync-status", help="Show connection, last update and any conflicting keys")
    p = subs.add_parser("show", help="Inspect a record, its sources, related sets and history")
    p.add_argument("key")
    p = subs.add_parser("add", help="Create one item or set")
    p.add_argument("key")
    p.add_argument("title")
    p.add_argument("--category", default="Other")
    p.add_argument("--creator", default="")
    p.add_argument("--url", default="")
    p.add_argument("--version", default="")
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--file", action="append", default=[])
    p.add_argument("--member", action="append", help="Create a set containing these existing keys")
    p = subs.add_parser("record", help="Append an edit or finding to an item or set")
    p.add_argument("key")
    p.add_argument("summary", help="What changed and why")
    p.add_argument("--project", default="")
    p.add_argument("--version", default="", help="Work revision, independent of the stock version")
    p.add_argument("--tested", default="", help="What was verified, including any limitations")
    p.add_argument("--next", default="", help="Remaining work")
    p.add_argument("--base", default="", help="Also update or create a fit on this base")
    p.add_argument("--status", choices=m.STATUS, default="")
    p.add_argument("--file", action="append", default=[], help="Fingerprint this local artifact")
    p.add_argument("--if-revision", type=int, help="Reject a stale edit or repeated submission")
    p.add_argument("--picture", type=Path, help="Set a small WebP preview, with --if-revision")
    p = subs.add_parser("scan", help="Find unlinked asset files under one local folder")
    p.add_argument("folder", type=Path)
    p.add_argument("--include-linked", action="store_true", help="Also list matching keys and folder references")
    p.add_argument("--extension", action="append", default=[], help="Include another extension, for example png")
    p.add_argument("--since", type=Path, help="Compare names, sizes and timestamps with a saved scan index")
    p.add_argument("--save-index", type=Path, help="Write a new private JSON index for later comparison")
    p = subs.add_parser("check", help="Compare explicit files with their last recorded hashes")
    p.add_argument("key")
    p.add_argument("files", nargs="+")
    p = subs.add_parser("restore", help="Restore a metadata revision as a new edit")
    p.add_argument("key")
    p.add_argument("revision", type=int)
    p.add_argument("--if-revision", type=int, required=True)
    p = subs.add_parser("import", help="Add missing items and sets without replacing edits")
    p.add_argument("path", type=Path)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--fill-images", action="store_true", help="Add missing pictures to otherwise matching records")
    for key, help_text in (("export", "Write catalog metadata, fits and pictures to a new JSON file"),
                           ("backup", "Create a full private SQLite backup in a new file")):
        p = subs.add_parser(key, help=help_text)
        p.add_argument("path", type=Path)
    return app


def search(db, args):
    words = [s.casefold() for s in args.query]
    edits = store.edit_index(db) if words else {}
    for card in store.cards(db):
        entry, local = card["entry"], card["local"]
        name = entry.get("category", "Set")
        if args.category and name.casefold() != args.category.casefold():
            continue
        bases = [fit["base"] for fit in entry.get("fits", [])]
        if args.base and not any(args.base.casefold() in b.casefold() for b in bases):
            continue
        values = [entry["key"], entry["title"], name, entry.get("creator", ""), entry.get("notes", ""),
                  edits.get(entry["key"], ""), entry.get("stockVersion", ""), local["context"],
                  *(f["notes"] + " " + f["revision"] for f in entry.get("fits", [])),
                  *bases, *local["tags"], *local["sources"], *local["files"]]
        hay = " ".join(values).casefold()
        if all(word in hay for word in words):
            yield dict(key=entry["key"], title=entry["title"], category=name, revision=card["revision"],
                       creator=entry.get("creator", ""), bases=bases)


def detail(db, key):
    row = store.find(db, key)
    row["hasPicture"] = bool(row["entry"].get("thumbnail") or row["entry"].get("cover"))
    row["entry"].pop("thumbnail", None)
    row["entry"].pop("cover", None)
    row["history"] = store.history(db, key)
    row["includedIn"] = [p["entry"]["key"] for p in store.cards(db) if p["kind"] == "group"
                         and key in p["entry"]["items"] + p["entry"]["groups"]]
    return row


def add(db, args):
    entry = dict(key=args.key, title=args.title)
    if args.member:
        children = [store.find(db, key) for key in args.member]
        items, groups = store.split(children)
        entry.update(items=[r["key"] for r in items], groups=[r["key"] for r in groups])
        m.require(not (args.creator or args.url or args.version or args.category != "Other"),
                  "Creator, listing, stock version and category belong to pieces")
    else:
        entry.update(category=args.category, creator=args.creator, sourceUrl=args.url, stockVersion=args.version)
    files = [store.fingerprint(p) for p in args.file]
    local = {"files": [f["path"] for f in files], "tags": args.tag}
    return store.save(db, "group" if args.member else "item", entry, local, 0,
                      {"summary": "Added to library", "artifacts": files})


def compare(db, key, paths):
    recorded = {}
    for event in store.history(db, key):
        for f in event.get("artifacts", []):
            recorded.setdefault(os.path.normcase(f["path"]), f)
    result = []
    for path in paths:
        current = store.fingerprint(path)
        old = recorded.get(os.path.normcase(current["path"]))
        state = "untracked" if not old else "unchanged" if old["sha256"] == current["sha256"] else "changed"
        result.append({**current, "status": state})
    return result


def stats(db):
    rows = store.cards(db)
    items, groups = store.split(rows)
    counts = {}
    for item in items:
        category = item["category"]
        counts[category] = counts.get(category, 0) + 1
    history = store.activity_index(db)
    return dict(items=len(items), sets=len(groups), withFiles=sum(bool(c["local"]["files"]) for c in rows),
                edits=sum(c["editCount"] for c in history.values()), editedCards=len(history),
                revisions=sum(c["revision"] for c in rows), categories=dict(sorted(counts.items())))


def run(db, args):
    command = args.command
    if command == "search":
        return list(search(db, args))
    if command == "stats":
        return stats(db)
    if command == "show":
        return detail(db, args.key)
    if command == "check":
        return compare(db, args.key, args.files)
    if command == "import":
        report = store.ingest(db, m.read_file(args.path), preview=args.dry_run, fill_images=args.fill_images)
        return {"dryRun": args.dry_run, **report}
    if command == "backup":
        return {"privateBackup": store.backup(db, args.path)}
    if command == "export":
        store.home(args.path.resolve().parent)
        catalog = store.portable(db)
        with args.path.open("x", encoding="utf-8") as file:
            json.dump(catalog, file, ensure_ascii=False)
        return {"catalog": str(args.path), "items": len(catalog["items"]), "sets": len(catalog["groups"])}
    if command == "add":
        revision = add(db, args)
    elif command == "restore":
        revision = store.restore(db, args.key, args.revision, args.if_revision)
    elif command == "record":
        note = dict(summary=args.summary, test=args.tested, next=args.next, project=args.project, version=args.version)
        revision = store.capture(db, args.key, note, args.file, base=args.base, state=args.status,
                                 revision=args.if_revision, picture=args.picture)
    else:
        raise ValueError("Unknown operation")
    return {"key": args.key, "revision": revision}


def execute(args):
    from . import sync, worker
    folder = store.home(args.library)
    if args.command in ("sync", "sync-status"):
        m.require((folder / "wardrobe.sqlite3").is_file(), "Choose an existing library")
        if args.command == "sync":
            return worker.run(folder)[0]
        with store.connect(folder) as db:
            return sync.status(db)
    with store.connect(folder) as db:
        output = run(db, args)
        write = args.command in ("add", "record", "restore") or (args.command == "import" and not args.dry_run)
        paired = write and sync.settings(db).get("secret")
    if paired:
        # A completed local save stays successful while the service is offline.
        try:
            output["sync"] = worker.run(folder)[0]
        except (OSError, sqlite3.Error):
            output["sync"] = {"issue": "Saved locally. Sync will retry in the editor."}
    return output


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command in (None, "ui", "demo"):
            from . import server
            if args.command == "demo":
                from .demo import populate
                with TemporaryDirectory() as path:
                    populate(path)
                    server.serve(path, args.port, not args.no_browser, demo=True)
            else:
                server.serve(args.library, getattr(args, "port", 0), not getattr(args, "no_browser", False))
            return 0
        if args.command == "scan":
            file = store.home(args.library) / "wardrobe.sqlite3"
            m.require(file.is_file(), "Open the library first or specify its folder with --library")
            with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                result = inventory.scan(db, args.folder, extra=args.extension, include_linked=args.include_linked,
                                        since=args.since, save_index=args.save_index)
            if args.json:
                print(json.dumps(result))
            else:
                inventory.print_scan(result)
            return 0
        output = execute(args)
        if not args.json and args.command == "search":
            for r in output:
                print(f"{r['key']}\t{r['title']}\t{r['category']}\t{r['creator']}\tr{r['revision']}")
        else:
            print(json.dumps(output, ensure_ascii=True if args.json else False, indent=None if args.json else 2))
        return 0
    except (OSError, sqlite3.Error, ValueError, RecursionError) as e:
        print(json.dumps({"error": str(e)}) if args.json else f"Wardrobe: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
