"""Compare an explicitly chosen folder to local references without opening its files."""

from collections import defaultdict
import json
import os
from pathlib import Path
import re
import stat

from .model import MAX_FILE, read_file, require
from .store import home

SOURCES = frozenset("""
    .7z .asset .blend .dae .fbx .glb .gltf .kra .obj .prefab .psb .psd .rar
    .sbsar .spp .tgz .unity .unitypackage .vrm .vrma .zip
""".split())


def extensions(extra):
    selected = set(SOURCES)
    for option in extra:
        require(re.fullmatch(r"\.?[a-zA-Z0-9_-]{1,32}", option), "Provide a file extension such as png")
        selected.add("." + option.lower().lstrip("."))
    return selected


def references(db):
    """Treat imported paths as labels. Only the supplied scan tree is accessed."""
    result = defaultdict(set)
    for row in db.execute("SELECT id,extra FROM cards ORDER BY id"):
        for value in json.loads(row["extra"])["files"]:
            path = Path(value)
            if path.is_absolute():
                result[Path(os.path.normpath(path))].add(row["id"])
    return result


def link(info):
    return stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def walk(root, suffixes, skipped):
    pending = [root]
    while pending:
        folder = pending.pop()
        try:
            with os.scandir(folder) as scan:
                entries = sorted(scan, key=lambda e: e.name.casefold())
        except OSError:
            skipped.append(str(folder))
            continue
        for entry in entries:
            if entry.name in (".git", ".hg", ".svn"):
                continue
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                skipped.append(entry.path)
                continue
            path = Path(entry.path)
            if link(info):
                skipped.append(str(path))
            elif stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode) and path.suffix.lower() in suffixes:
                yield path, [info.st_size, info.st_mtime_ns]


def previous_index(path, root, suffixes):
    data = read_file(path)
    require(isinstance(data, dict) and data.get("format") == "wardrobe.scan/1", "Choose a Wardrobe scan index")
    require(data.get("root") == os.path.normcase(root) and data.get("extensions") == sorted(suffixes),
            "Use the same folder and extensions as the previous scan")
    files = data.get("files")
    require(isinstance(files, dict) and all(
        isinstance(pair, list) and len(pair) == 2 and all(type(n) is int for n in pair)
        for pair in files.values()
    ), "Invalid scan index")
    return files


def write_index(path, root, suffixes, files):
    home(path.resolve().parent)
    require(path.suffix.lower() == ".json", "Choose a new JSON file for the private index")
    payload = json.dumps({"format": "wardrobe.scan/1", "root": os.path.normcase(root),
                          "extensions": sorted(suffixes), "files": files}, separators=(",", ":"))
    require(len(payload) <= MAX_FILE, "Choose a smaller folder for this index")
    with path.open("x", encoding="ascii") as out:
        out.write(payload)


def match(result, lookup, path):
    ref = path if path in lookup else next((p for p in path.parents if p in lookup), None)
    if not ref:
        result["unlinked"].append(str(path))
        return []
    result["direct" if ref == path else "viaFolder"] += 1
    keys = sorted(lookup[ref])
    if "linked" in result:
        result["linked"].append(dict(path=str(path), reference=str(ref), keys=keys))
    return keys


def scan(db, folder, *, extra=(), include_linked=False, since=None, save_index=None):
    """A directory reference is weaker evidence than a link to the exact file."""
    root = Path(os.path.abspath(Path(folder).expanduser()))
    info = root.lstat()
    require(stat.S_ISDIR(info.st_mode) and not link(info), "Choose a regular folder")
    suffixes = extensions(extra)
    previous = previous_index(since, root, suffixes) if since else None
    current = {}
    lookup = references(db)
    result = dict(root=str(root), direct=0, viaFolder=0, unlinked=[], skipped=[])
    if include_linked:
        result["linked"] = []
    if previous is not None:
        result["changes"] = []
    for path, stamp in walk(root, suffixes, result["skipped"]):
        keys = match(result, lookup, path)
        name = os.path.normcase(path.relative_to(root))
        if save_index:
            current[name] = stamp
        if previous is not None and previous.get(name) != stamp:
            status = "modified" if name in previous else "new"
            result["changes"].append(dict(path=str(path), keys=keys, status=status))
    result["total"] = result["direct"] + result["viaFolder"] + len(result["unlinked"])
    if save_index:
        write_index(save_index, root, suffixes, current)
        result["savedIndex"] = str(save_index)
    return result


def print_scan(report):
    print(f"{report['total']} files. {report['direct']} linked directly, {report['viaFolder']} in linked folders, "
          f"{len(report['unlinked'])} unlinked. {len(report['skipped'])} paths skipped.")
    changed = set()
    if "changes" in report:
        print(f"{len(report['changes'])} new or possibly modified files since the saved scan.")
        for row in report["changes"]:
            changed.add(row["path"])
            keys = ", ".join(row["keys"]) or "Unlinked"
            print(f"{row['status'].capitalize()}\t{keys}\t{row['path']}")
    for path in report["unlinked"]:
        if path not in changed:
            print(f"Unlinked\t{path}")
    for path in report["skipped"]:
        print(f"Skipped\t{path}")
    for row in report.get("linked", []):
        label = "File" if row["reference"] == row["path"] else "Folder"
        print(f"{label}\t{', '.join(row['keys'])}\t{row['path']}")
    if "savedIndex" in report:
        print(f"Saved private index to {report['savedIndex']}")
