from base64 import b64encode
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from wardrobe import merge, model as m, remote, store, sync, vault, worker
from tests.sync_cloud import Cloud


def photo(byte):
    data = b"WEBP" + byte * 22
    image = b"RIFF" + len(data).to_bytes(4, "little") + data
    return "data:image/webp;base64," + b64encode(image).decode()


def piece(key="hat", **fields):
    return m.item(dict(key=key, title="Hat", **fields))


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.cloud = Cloud()
        self.db = self.enterContext(store.connect(self.home))
        sync.set_connection(self.db, self.cloud.account, "fake", {})
        self.db.commit()

    def cycle(self):
        with self.db:
            return sync.synchronize(self.db, self.cloud, sync.settings(self.db))

    def put(self, item, **local):
        row = self.db.execute("SELECT rev FROM cards WHERE id=?", (item["key"],)).fetchone()
        with self.db:
            store.save(self.db, "group" if merge.group(item) else "item", item, local,
                       row[0] if row else 0, {"summary": "Private edit"})

    def get(self, key="hat"):
        return store.find(self.db, key)

    def test_upload_and_idle_check_do_not_send_private_metadata_or_duplicate_history(self):
        self.put(piece(), tags=["Check later"], files=["file.fbx"], sources=["Store order"], context="Personal")
        self.assertEqual(self.cycle()["uploaded"], 1)
        self.assertEqual(self.cloud.rows, {"hat": piece()})
        self.assertNotIn("file.fbx", str(self.cloud.calls))
        self.cloud.calls.clear()
        with patch.object(sync, "_read", side_effect=AssertionError("idle re-read pictures")):
            self.assertFalse(self.cycle()["dirty"])
        self.assertEqual(self.cloud.calls, [{"since": 1}])
        self.assertEqual(self.get()["revision"], 1)

    def test_new_online_piece_and_web_picture_replacement_keep_local_files(self):
        self.put(piece(), tags=["Studio finish", "Green"], files=["ink.fbx"])
        self.cycle()
        self.cloud.edit(piece(thumbnail=photo(b"x")))
        self.cloud.edit(piece("new"))
        self.assertEqual(self.cycle()["downloaded"], 2)
        self.assertEqual(self.get()["local"]["tags"], ["Green"])
        self.assertEqual(self.get()["local"]["files"], ["ink.fbx"])
        self.assertEqual(self.get("new")["revision"], 1)

    def test_disjoint_edits_converge_and_same_field_changes_wait_for_choice(self):
        self.put(piece())
        self.cycle()
        self.put(piece(creator="Lake"))
        self.cloud.edit(piece(category="Hats"))
        self.assertEqual(self.cycle()["conflicts"], [])
        agreed = piece(creator="Lake", category="Hats")
        self.assertEqual(self.get()["entry"], self.cloud.rows["hat"])
        self.assertEqual(self.get()["entry"], agreed)
        self.put(dict(agreed, notes="Local"), context="Private")
        self.cloud.edit(dict(agreed, notes="Online", stockVersion="2"))
        self.assertEqual(self.cycle()["conflicts"], ["hat"])
        diff = sync.difference(self.db, "hat")
        self.assertEqual(diff["fields"], ["notes"])
        self.assertEqual(self.cycle()["conflicts"], ["hat"])
        with self.db:
            sync.resolve(self.db, dict(diff, choice="local"))
        self.assertEqual(self.cycle()["conflicts"], [])
        self.assertEqual(self.cloud.rows["hat"], dict(agreed, notes="Local", stockVersion="2"))
        self.assertEqual(self.get()["local"]["context"], "Private")

    def test_stale_choice_rejected_then_accept_cloud_value(self):
        self.put(piece(creator="Here"))
        self.cloud.edit(piece(creator="There"))
        self.cycle()
        diff = sync.difference(self.db, "hat")
        self.cloud.edit(piece(creator="Changed"))
        self.cycle()
        with self.assertRaises(ValueError), self.db:
            sync.resolve(self.db, dict(diff, choice="cloud"))
        with self.db:
            sync.resolve(self.db, dict(sync.difference(self.db, "hat"), choice="cloud"))
        self.assertEqual(self.cycle()["conflicts"], [])
        self.assertEqual(self.get()["entry"]["creator"], "Changed")

    def test_user_exclusions_both_directions_and_local_only_set_contents(self):
        with self.db:
            sync._config(self.db, {**sync.settings(self.db), "policy": {
                "privateBases": ["Private"], "privateFits": [dict(key="hat", base="Sample")],
                "exclude": ["second"],
            }})
        self.put(piece("never"), tags=["Local only"])
        self.put(piece("second"))
        self.put(piece(fits=[dict(base=x) for x in ["Open", "Private", "Sample"]]))
        self.put(m.group(dict(key="look", title="Set", items=["never", "second", "hat"])))
        self.cycle()
        self.assertEqual(set(self.cloud.rows), {"look", "hat"})
        self.assertEqual(self.cloud.rows["look"]["items"], ["hat"])
        self.assertEqual([f["base"] for f in self.cloud.rows["hat"]["fits"]], ["Open"])
        self.cloud.edit(piece(notes="New", fits=[dict(base="Open", revision="2")]))
        self.cycle()
        self.assertEqual([x["base"] for x in self.get()["entry"]["fits"]], ["Open", "Private", "Sample"])
        self.assertEqual(self.get()["entry"]["fits"][0]["revision"], "2")
        self.assertEqual(self.get("look")["entry"]["items"], ["never", "second", "hat"])

    def test_removal_online_is_held_and_never_reuploaded(self):
        self.put(piece(), files=["retained.fbx"])
        self.cycle()
        self.cloud.rows.clear()
        self.cloud.version += 1
        self.cycle()
        self.cycle()
        self.assertFalse(self.cloud.rows)
        self.assertIn(merge.HELD, self.get()["local"]["tags"])
        self.assertEqual(self.get()["local"]["files"], ["retained.fbx"])

    def test_restoring_an_older_card_does_not_remove_a_privacy_choice(self):
        self.put(piece())
        self.put(piece(notes="Work in progress"), tags=["Local only"])
        with self.db:
            store.restore(self.db, "hat", 1, 2)
        self.assertIn("Local only", self.get()["local"]["tags"])
        self.assertEqual(self.cycle()["uploaded"], 0)
        self.assertFalse(self.cloud.rows)

    def test_offline_after_first_page_retries_without_duplicates(self):
        for i in range(85):
            self.put(piece("hat" + str(i)))
        def disconnect():
            raise remote.failure(503)
        self.cloud.after = disconnect
        with self.assertRaises(remote.SyncError):
            self.cycle()
        self.assertEqual(len(self.cloud.rows), 42)
        self.assertEqual(self.cycle()["uploaded"], 43)
        self.assertEqual(len(self.cloud.rows), 85)

    def test_editor_save_during_transfer_is_retained(self):
        self.put(piece())
        self.cloud.after = lambda: self.put(piece(notes="Newer"))
        with self.assertRaises(remote.SyncError):
            self.cycle()
        self.assertEqual(self.get()["entry"]["notes"], "Newer")
        self.assertEqual(self.cycle()["conflicts"], ["hat"])

    def test_covers_cross_batch_boundaries_without_resetting_saved_images(self):
        self.put(piece())
        for i in range(18):
            self.put(m.group(dict(key="g" + str(i), title="Outfit", items=["hat"], cover=photo(b"a"))))
        self.cycle()
        g = self.get("g0")["entry"]
        self.put(dict(g, cover=""))
        self.cycle()
        self.assertEqual(self.cloud.rows["g0"]["cover"], "")
        self.assertEqual(self.cloud.rows["g17"]["cover"], photo(b"a"))

    def test_wrong_account_never_receives_a_write(self):
        self.put(piece())
        self.cloud.account = "different"
        with self.assertRaises(remote.SyncError):
            self.cycle()
        self.assertEqual(self.cloud.calls, [{"since": -1}])

    def test_malformed_or_changed_privacy_rules_stop_sync(self):
        self.put(piece())
        (self.home / "sync-policy.json").write_text('{"exclude":["hat"]}')
        with patch.object(vault, "load", side_effect=AssertionError("read credentials")) as load:
            state, _ = worker.run(self.home)
        load.assert_not_called()
        self.assertIn("policy", state["issue"])

    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI")
    def test_windows_secret_roundtrip_is_separate_from_backups_and_export(self):
        token = "vrdx_" + "a"*24 + "." + "b"*64
        name = vault.save(self.home, token)
        self.assertEqual(vault.load(self.home, name), token)
        self.assertNotIn(token.encode(), vault._path(self.home, name).read_bytes())
        sync.set_connection(self.db, self.cloud.account, name, {})
        self.db.commit()
        dest = self.home / "copy.sqlite3"
        store.backup(self.db, dest)
        self.assertNotIn(token.encode(), dest.read_bytes())
        self.assertNotIn(name, m.encode(store.portable(self.db)))
        sync.control(self.db, self.home, "forget")
        self.assertFalse(vault._path(self.home, name).exists())
        self.assertFalse(sync.status(self.db)["connected"])
