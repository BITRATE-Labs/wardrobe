"""Single-user editor. Serve static UI files, never the database directory."""

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path, PureWindowsPath
import secrets
import sqlite3
import sys
import webbrowser

from . import model as m, store, worker

PUBLIC = {
    "/": ("index.html", "text/html"),
    "/ui.css": ("ui.css", "text/css"),
    "/art.js": ("art.js", "text/javascript"),
    "/common.js": ("common.js", "text/javascript"),
    "/editor.js": ("editor.js", "text/javascript"),
    "/sync.js": ("sync.js", "text/javascript"),
    "/app.js": ("app.js", "text/javascript"),
}
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
          "connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'; object-src 'none'")


def card_info(db, key):
    found = store.find(db, key)
    activity = store.activity_index(db, key).get(key, {})
    return {**found, **activity, "history": store.history(db, key)}


def listing(db):
    result = []
    edits = store.activity_index(db)
    for c in store.cards(db):
        c.update(edits.get(c["entry"]["key"], {}))
        local = c.pop("local")
        c["tags"] = local["tags"]
        c["sources"] = local["sources"]
        c["fileCount"] = len(local["files"])
        c["fileNames"] = [PureWindowsPath(p).name for p in local["files"]]
        c["acquired"] = local["acquired"]
        result.append(c)
    return result


def api(db, op, body, demo):
    m.require(isinstance(body, dict), "Expected a JSON object")
    if op == "list":
        return {"types": m.TYPES, "cards": listing(db), "demo": demo}
    if op == "detail":
        return card_info(db, body.get("key"))
    if op == "export":
        return store.portable(db)
    if op == "import":
        data = body.get("data")
        m.require(isinstance(data, dict) and data.get("format") in ("vrdex.library/1", "vrdex.library/2"),
                  "Choose a catalog export. Use the terminal for a private intake file.")
        return store.ingest(db, data, preview=body.get("apply") is not True,
                            fill_images=body.get("fillImages") is True)
    if op == "save":
        entry = body.get("entry")
        event = {"summary": body.get("summary")}
        store.save(db, body.get("kind"), entry, body.get("local"), body.get("revision"), event)
        return card_info(db, entry["key"])
    key, revision = body.get("key"), body.get("revision")
    m.require(type(revision) is int and revision > 0, "Current revision required")
    if op == "record":
        event = body.get("event")
        m.only(event, ("summary", "project", "test", "version", "next"))
        store.capture(db, key, event, revision=revision, base=m.text(body.get("base", ""), 120),
                      state=m.text(body.get("status", ""), 12), links=m.array(body.get("links", [])))
    elif op == "restore":
        m.require(type(body.get("at")) is int and 0 < body["at"] < revision, "Choose an older revision")
        store.restore(db, key, body["at"], revision)
    else:
        raise ValueError("Unknown action")
    return card_info(db, key)


class Handler(BaseHTTPRequestHandler):
    server_version = "Wardrobe"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, *args):
        pass

    def respond(self, code, raw, mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def reject(self, message="Access denied", status=403):
        self.respond(status, m.encode({"error": message}).encode())

    def correct_host(self):
        return self.headers.get_all("Host") == [self.server.authority]

    def do_GET(self):
        if not self.correct_host():
            return self.reject()
        if self.path not in PUBLIC:
            return self.reject("Not found", 404)
        name, mime = PUBLIC[self.path]
        self.respond(200, (Path(__file__).parent / "web" / name).read_bytes(), mime)

    def do_POST(self):
        token = self.headers.get("X-Wardrobe", "")
        if (not self.correct_host() or self.headers.get("Origin", self.server.origin) != self.server.origin
                or not token.isascii() or not secrets.compare_digest(token, self.server.token)):
            return self.reject()
        if not self.path.startswith("/api/"):
            return self.reject("Not found", 404)
        if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
            return self.reject("Expected JSON", 415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            m.require(0 < length <= m.MAX_FILE, "Choose a file under 64 MiB")
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            op = self.path[5:]
            with store.connect(self.server.library) as db:
                if op.startswith("sync/") and not self.server.demo:
                    result = self.server.sync.handle(db, op, data)
                elif op == "backup":
                    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
                    folder = self.server.library / "Backups"
                    folder.mkdir(exist_ok=True)
                    result = {"path": store.backup(db, folder / f"wardrobe-{stamp}.sqlite3")}
                else:
                    result = api(db, op, data, self.server.demo)
                encoded = m.encode(result).encode()
            self.respond(200, encoded)
        except store.Conflict as e:
            self.reject(str(e), 409)
        except (ValueError, OverflowError, RecursionError) as e:
            self.reject(str(e), 400)
        except (OSError, sqlite3.Error):
            self.reject("Could not read or write the library. Check disk access and retry.", 500)


def create(library, port=0, demo=False):
    with store.connect(library):
        pass
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.library, srv.demo = store.home(library), demo
    srv.sync = worker.Worker(srv.library)
    srv.token = secrets.token_urlsafe(32)
    srv.authority = f"127.0.0.1:{srv.server_port}"
    srv.origin = "http://" + srv.authority
    return srv


def serve(library, port=0, open_browser=True, *, demo=False):
    with create(library, port, demo) as srv:
        address = srv.origin + "/#" + srv.token
        print("Disposable sample library" if demo else "Local Wardrobe library")
        print("Open privately on this computer. Press Ctrl+C to stop.")
        print(address, flush=True)
        if not demo:
            srv.sync.start()
        if open_browser:
            webbrowser.open(address)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("Editor closed.", file=sys.stderr)
        finally:
            if not demo:
                srv.sync.stop()
