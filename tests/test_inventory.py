from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import os
import stat
import unittest
from unittest.mock import patch

from wardrobe import inventory, store


class InventoryTests(unittest.TestCase):
    def test_links_and_windows_reparse_points_are_excluded(self):
        self.assertTrue(inventory.link(SimpleNamespace(st_mode=stat.S_IFLNK)))
        self.assertTrue(inventory.link(SimpleNamespace(st_mode=stat.S_IFDIR,
                                                        st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)))
        self.assertFalse(inventory.link(SimpleNamespace(st_mode=stat.S_IFREG)))

    def test_unreadable_folder_is_reported_and_other_files_are_still_counted(self):
        with TemporaryDirectory() as temp:
            root = Path(temp) / "stock"
            folder = root / "unavailable"
            folder.mkdir(parents=True)
            other = root / "jacket.FBX"
            other.touch()
            (root / ".git").mkdir()
            (root / ".git" / "internal.fbx").touch()
            scan = os.scandir

            def limited(path):
                if Path(path) == folder:
                    raise PermissionError()
                return scan(path)

            with store.connect(Path(temp) / "library") as db:
                with patch("wardrobe.inventory.os.scandir", side_effect=limited):
                    report = inventory.scan(db, root)
                self.assertEqual(report["unlinked"], [str(other)])
                self.assertEqual(report["skipped"], [str(folder)])
                self.assertEqual(store.cards(db), [])
