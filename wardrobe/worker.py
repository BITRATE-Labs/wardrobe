"""Automatic sync for the running editor and terminal writes."""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from threading import Event, Thread
from time import monotonic

from . import model as m, remote, store, sync, vault


@contextmanager
def locked(folder):
    # One desktop or CLI can exchange data at a time. The OS releases the
    # lock on exit, including after a crash or an interrupted terminal.
    with (Path(folder) / ".wardrobe-sync.lock").open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise remote.SyncError("Another window is syncing.", 4) from None
        yield


def _attempt(db, folder, conf):
    # Limit errors to fixed, safe descriptions. No token, path, source URL
    # or remote payload should be printed by a failed automatic background job.
    try:
        m.require(sync.policy(folder) == conf["policy"], "Review the changed sync policy.")
        connection = remote.Client(vault.load(folder, conf["secret"]))
        return sync.synchronize(db, connection, conf), 60
    except remote.SyncError as error:
        issue, retry = str(error), error.retry
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError):
        issue, retry = "Check the sync policy, item details and set links.", 300
    except Exception:
        issue, retry = "Sync failed. The next attempt will check both copies.", 90
    db.rollback()
    store.open_write(db)
    current = sync.settings(db)
    if current.get("secret") == conf["secret"]:
        current.update(issue=issue, paused=current.get("paused") or not retry)
        sync._config(db, current)
    return sync.status(db), retry or 60


def run(folder):
    with store.connect(folder) as db:
        state = sync.status(db)
        if not state["connected"] or state["paused"]:
            return state, 60
        try:
            with locked(folder):
                conf = sync.settings(db)
                if conf.get("secret") and not conf.get("paused"):
                    result = _attempt(db, folder, conf)
                    db.commit()
                    return result
        except remote.SyncError as error:
            return {**state, "issue": str(error)}, error.retry
        return sync.status(db), 60


class Worker:
    def __init__(self, folder):
        self.folder = folder
        self.wake = Event()
        self.closing = Event()
        self.running = False
        self.thread = Thread(daemon=True, target=self.loop, name="Wardrobe sync")

    def start(self):
        self.thread.start()

    def stop(self):
        self.closing.set()
        self.wake.set()
        self.thread.join(timeout=2)

    def loop(self):
        after = 0
        last = None
        while not self.closing.is_set():
            try:
                with store.connect(self.folder) as db:
                    current = sync.status(db)
                manual = self.wake.is_set()
                self.wake.clear()
                if current["connected"] and not current["paused"] and (
                        manual or current["stamp"] != last or monotonic() >= after):
                    self.running = True
                    result, delay = run(self.folder)
                    last = result["stamp"]
                    after = monotonic() + delay
            except (sqlite3.Error, OSError, ValueError):
                after = monotonic() + 30
            finally:
                self.running = False
            self.wake.wait(4)

    def handle(self, db, action, body):
        if action == "sync/status":
            return {**sync.status(db), "running": self.running}
        if action == "sync/difference":
            return sync.difference(db, m.key(body.get("key")))
        if action == "sync/now":
            self.wake.set()
            return {**sync.status(db), "running": True}
        try:
            with locked(self.folder):
                if action == "sync/connect":
                    sync.authorize(db, self.folder, body.get("account"), body.get("token"))
                elif action == "sync/resolve":
                    sync.resolve(db, body)
                else:
                    m.require(action in ("sync/pause", "sync/resume", "sync/forget"), "Unknown action")
                    sync.control(db, self.folder, action.split("/")[1])
                db.commit()
        except remote.SyncError as error:
            raise ValueError(str(error)) from None
        self.wake.set()
        return sync.status(db)
