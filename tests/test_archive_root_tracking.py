"""Archive ownership checks using real SQLite and disposable directories."""
import ast
from pathlib import Path
import sqlite3
import tempfile
import unittest


SOURCE = Path(__file__).parents[1] / "src" / "sorting_machine.py"
tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
names = {"ensure_archive_tracking", "create_archive_root"}
nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
         and node.name in names]
scope = {"Path": Path, "sqlite3": sqlite3}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), scope)
create_archive_root = scope["create_archive_root"]


class ArchiveRootTrackingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.connection = sqlite3.connect(":memory:")
        self.addCleanup(self.connection.close)

    def test_created_archive_is_recorded(self):
        path = self.root / "Archives"
        create_archive_root(self.connection, path)
        self.assertTrue(path.is_dir())
        row = self.connection.execute(
            "SELECT path, device, inode FROM owned_archives").fetchone()
        self.assertEqual(row[0], str(path))
        self.assertEqual((row[1], row[2]),
                         (str(path.stat().st_dev), str(path.stat().st_ino)))

    def test_existing_archive_is_not_claimed(self):
        path = self.root / "Archives"
        path.mkdir()
        create_archive_root(self.connection, path)
        self.assertTrue(path.is_dir())
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM owned_archives").fetchone(), (0,))

    def test_tracking_table_failure_creates_no_archive(self):
        self.connection.execute("CREATE VIEW owned_archives AS SELECT 'old' AS path")
        path = self.root / "Archives"
        with self.assertRaises(sqlite3.Error):
            create_archive_root(self.connection, path)
        self.assertFalse(path.exists())

    def test_record_failure_removes_only_new_empty_archive(self):
        self.connection.execute("""CREATE TABLE owned_archives (
            path TEXT PRIMARY KEY, device TEXT NOT NULL, inode TEXT NOT NULL)""")
        self.connection.execute("""CREATE TRIGGER fail_owned BEFORE INSERT ON owned_archives
            BEGIN SELECT RAISE(ABORT, 'injected failure'); END""")
        path = self.root / "Archives"
        with self.assertRaisesRegex(sqlite3.Error, "injected failure"):
            create_archive_root(self.connection, path)
        self.assertFalse(path.exists())
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM owned_archives").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main()
