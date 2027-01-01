"""Filesystem regression tests without requiring the GUI runtime."""
import ast
import errno
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from typing import Optional

source = Path(__file__).parents[1] / "src" / "sorting_machine.py"
tree = ast.parse(source.read_text(encoding="utf-8"))
names = {"ensure_archive_tracking", "create_archive_root", "ReverseSortWorker",
         "HistoryRefreshWorker", "diagnose_archived_folder", "diagnose_unrestored_file",
         "classify_move_error"}
class Signal:
    def __init__(self, *args): self.events = []
    def emit(self, *args): self.events.append(args)
class QThread: pass
namespace = dict(globals(), ARCHIVE_FOLDER_NAME="Archives",
                 is_path_redirect=lambda p: p.is_symlink() or p.is_junction(),
                 validate_undo_paths=lambda root, source, target: None,
                 timestamp_now=lambda: "fixed",
                 folder_display_name=lambda path: Path(path).name)
exec(compile(ast.Module(body=[n for n in tree.body if getattr(n, "name", "") in names],
                        type_ignores=[]), str(source), "exec"), namespace)
Worker = namespace["ReverseSortWorker"]

class ArchiveCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "history.db"
        self.connection = sqlite3.connect(self.db)
        self.addCleanup(self.connection.close)
        self.connection.executescript("""
            CREATE TABLE sorting_history (id INTEGER PRIMARY KEY, batch_id TEXT,
                original_path TEXT, destination_path TEXT, undone INTEGER);
            CREATE TABLE archived_folders (id INTEGER PRIMARY KEY, batch_id TEXT,
                original_path TEXT, archived_path TEXT, restored INTEGER);
            CREATE TABLE undo_problems (record_id INTEGER PRIMARY KEY, batch_id TEXT,
                code TEXT, detail TEXT, timestamp TEXT);
            CREATE TABLE archive_cleanup_problems (batch_id TEXT, archive_path TEXT,
                code TEXT, detail TEXT, timestamp TEXT, PRIMARY KEY(batch_id, archive_path));
        """)
        self.connection.execute("INSERT INTO sorting_history VALUES (1, 'current', ?, ?, 0)",
            (str(self.root / "a.txt"), str(self.root / "TXT" / "a.txt")))
        self.connection.commit()
        self.archive = self.root / "Archives"
        self.worker = Worker(self.db, [], batch_id="current")
        for signal in (self.worker.progress, self.worker.problems,
                       self.worker.completed, self.worker.failed):
            signal.events.clear()

    def own(self):
        namespace["create_archive_root"](self.connection, self.archive)

    def archived_work_folder(self):
        self.own()
        original = self.root / "Work"
        archived = self.archive / "Work"
        archived.mkdir()
        (archived / "keep.txt").write_bytes(b"folder content stays intact")
        self.connection.execute("INSERT INTO archived_folders VALUES (1, 'current', ?, ?, 0)",
                                (str(original), str(archived)))
        self.connection.commit()
        self.worker.archived_folders = [(1, str(original), str(archived))]
        return original, archived

    def test_denied_archived_folder_move_preserves_content_and_history(self):
        from unittest.mock import patch
        original, archived = self.archived_work_folder()
        with patch.object(shutil, "move", side_effect=PermissionError("denied")):
            self.worker.run()
        self.assertEqual((archived / "keep.txt").read_bytes(), b"folder content stays intact")
        self.assertFalse(original.exists())
        self.assertEqual(self.connection.execute(
            "SELECT restored FROM archived_folders WHERE id=1").fetchone(), (0,))
        self.assertEqual(self.worker.problem_counts.get("folder_pending"), 1)
        self.assertTrue(self.worker.completed.events)
        self.assertFalse(self.worker.failed.events)

    def test_archived_folder_history_failure_moves_folder_back(self):
        original, archived = self.archived_work_folder()
        self.connection.execute("""CREATE TRIGGER reject_folder_update
            BEFORE UPDATE ON archived_folders
            BEGIN SELECT RAISE(ABORT, 'injected history failure'); END""")
        self.connection.commit()
        self.worker.run()
        self.assertEqual((archived / "keep.txt").read_bytes(), b"folder content stays intact")
        self.assertFalse(original.exists())
        self.assertEqual(self.connection.execute(
            "SELECT restored FROM archived_folders WHERE id=1").fetchone(), (0,))
        self.assertEqual(self.worker.problem_counts.get("folder_pending"), 1)
        self.assertTrue(self.worker.completed.events)
        self.assertFalse(self.worker.failed.events)

    def test_archived_folder_failed_compensation_remains_visible_after_restart(self):
        from unittest.mock import patch
        original, archived = self.archived_work_folder()
        self.connection.execute("""CREATE TRIGGER reject_folder_update
            BEFORE UPDATE ON archived_folders
            BEGIN SELECT RAISE(ABORT, 'injected history failure'); END""")
        self.connection.commit()
        actual_move = shutil.move
        calls = 0

        def fail_second_move(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise PermissionError("injected compensation failure")
            return actual_move(source, target)

        with patch.object(shutil, "move", side_effect=fail_second_move):
            self.worker.run()
        self.assertEqual((original / "keep.txt").read_bytes(), b"folder content stays intact")
        self.assertFalse(archived.exists())
        self.assertEqual(self.connection.execute(
            "SELECT restored FROM archived_folders WHERE id=1").fetchone(), (0,))
        self.assertEqual(self.worker.problem_counts.get("folder_untracked"), 1)
        self.assertTrue(self.worker.completed.events)
        self.assertFalse(self.worker.failed.events)

        self.connection.execute("ALTER TABLE sorting_history ADD COLUMN filename TEXT")
        self.connection.execute("ALTER TABLE sorting_history ADD COLUMN timestamp TEXT")
        self.connection.execute("ALTER TABLE sorting_history ADD COLUMN created_folder INTEGER DEFAULT 0")
        self.connection.execute("UPDATE sorting_history SET filename='a.txt', timestamp='2020'")
        self.connection.commit()
        refresh = namespace["HistoryRefreshWorker"](self.db)
        refresh.completed.events.clear()
        refresh.failed.events.clear()
        refresh.run()
        self.assertFalse(refresh.failed.events, refresh.failed.events)
        sessions, _ = refresh.completed.events[-1]
        self.assertEqual(sessions[0]["undo_status"], "Folders need review")
        self.assertEqual(sessions[0]["problems"]["folders"][0]["code"], "folder_untracked")

    def test_no_archive_records_and_repeated_cycles(self):
        for _ in range(3):
            self.own()
            self.assertEqual(self.worker.cleanup_archives(self.connection), 1)
            self.assertFalse(self.archive.exists())

    def test_user_created_directory_survives(self):
        self.archive.mkdir()
        namespace["ensure_archive_tracking"](self.connection)
        self.assertEqual(self.worker.cleanup_archives(self.connection), 0)
        self.assertTrue(self.archive.exists())

    def test_nonempty_other_session_and_user_content_survive(self):
        self.own()
        (self.archive / "other-session").mkdir()
        (self.archive / "notes.txt").write_text("keep")
        self.assertEqual(self.worker.cleanup_archives(self.connection), 0)
        self.assertEqual((self.archive / "notes.txt").read_text(), "keep")
        self.assertIn("archive_nonempty", self.worker.problem_counts)

    def test_changed_identity_is_preserved(self):
        self.own()
        self.connection.execute("UPDATE owned_archives SET inode='different'")
        self.connection.commit()
        self.assertEqual(self.worker.cleanup_archives(self.connection), 0)
        self.assertTrue(self.archive.exists())

    def test_cleanup_failure_does_not_break_undo(self):
        from unittest.mock import patch
        self.own()
        with patch.object(Path, "rmdir", side_effect=PermissionError("locked")):
            self.worker.run()
        self.assertIn("archive_cleanup", self.worker.problem_counts)
        self.assertTrue(self.worker.completed.events)

    def test_cancelled_undo_still_cleans_empty_archive(self):
        self.own()
        self.worker.moves = [(1, str(self.root / "a.txt"), str(self.root / "TXT/a.txt"), True)]
        self.worker.request_cancel()
        self.worker.run()
        self.assertFalse(self.archive.exists())
        self.assertTrue(self.worker.completed.events[-1][-1])

    def test_collision_preserves_archived_folder_and_reports_it(self):
        self.own()
        original = self.root / "Work"
        archived = self.archive / "Work"
        original.mkdir()
        archived.mkdir()
        self.connection.execute("INSERT INTO archived_folders VALUES (1, 'current', ?, ?, 0)",
                                (str(original), str(archived)))
        self.connection.commit()
        self.worker.archived_folders = [(1, str(original), str(archived))]
        self.worker.run()
        self.assertTrue(archived.is_dir())
        self.assertTrue(original.is_dir())
        self.assertIn("folder_occupied", self.worker.problem_counts)

    def test_undo_sessions_preserve_each_other_then_clear_shared_archive(self):
        self.own()
        sorted_dir = self.root / "TXT"
        sorted_dir.mkdir()
        current_sorted = sorted_dir / "a.txt"
        other_sorted = sorted_dir / "b.txt"
        current_sorted.write_bytes(b"current file")
        other_sorted.write_bytes(b"other file")
        current_original = self.root / "a.txt"
        other_original = self.root / "b.txt"
        self.connection.execute("INSERT INTO sorting_history VALUES (2, 'other', ?, ?, 0)",
                                (str(other_original), str(other_sorted)))

        current_folder = self.root / "CurrentFolder"
        other_folder = self.root / "OtherFolder"
        current_archived = self.archive / "CurrentFolder"
        other_archived = self.archive / "OtherFolder"
        current_archived.mkdir()
        other_archived.mkdir()
        (current_archived / "keep.txt").write_bytes(b"current folder")
        (other_archived / "keep.txt").write_bytes(b"other folder")
        self.connection.execute("INSERT INTO archived_folders VALUES (1, 'current', ?, ?, 0)",
                                (str(current_folder), str(current_archived)))
        self.connection.execute("INSERT INTO archived_folders VALUES (2, 'other', ?, ?, 0)",
                                (str(other_folder), str(other_archived)))
        self.connection.commit()

        self.worker.moves = [(1, str(current_original), str(current_sorted), False)]
        self.worker.archived_folders = [(1, str(current_folder), str(current_archived))]
        self.worker.run()

        self.assertEqual(current_original.read_bytes(), b"current file")
        self.assertEqual((current_folder / "keep.txt").read_bytes(), b"current folder")
        self.assertEqual(other_sorted.read_bytes(), b"other file")
        self.assertEqual((other_archived / "keep.txt").read_bytes(), b"other folder")
        self.assertFalse(other_original.exists())
        self.assertFalse(other_folder.exists())
        self.assertEqual(self.connection.execute(
            "SELECT batch_id, undone FROM sorting_history ORDER BY id").fetchall(),
            [("current", 1), ("other", 0)])
        self.assertEqual(self.connection.execute(
            "SELECT batch_id, restored FROM archived_folders ORDER BY id").fetchall(),
            [("current", 1), ("other", 0)])
        self.assertEqual(self.connection.execute(
            "SELECT DISTINCT batch_id FROM archive_cleanup_problems").fetchall(),
            [("current",)])

        other_worker = Worker(self.db, [(2, str(other_original), str(other_sorted), False)],
                              [(2, str(other_folder), str(other_archived))], batch_id="other")
        other_worker.run()
        self.assertEqual(other_original.read_bytes(), b"other file")
        self.assertEqual((other_folder / "keep.txt").read_bytes(), b"other folder")
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.connection.execute(
            "SELECT undone FROM sorting_history ORDER BY id").fetchall(), [(1,), (1,)])
        self.assertEqual(self.connection.execute(
            "SELECT restored FROM archived_folders ORDER BY id").fetchall(), [(1,), (1,)])
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM archive_cleanup_problems").fetchone(), (0,))

    def test_file_restore_and_archive_cleanup(self):
        self.own()
        (self.root / "TXT").mkdir()
        (self.root / "TXT/a.txt").write_text("original")
        self.worker.moves = [(1, str(self.root / "a.txt"), str(self.root / "TXT/a.txt"), True)]
        self.worker.run()
        self.assertEqual((self.root / "a.txt").read_text(), "original")
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.connection.execute("SELECT undone FROM sorting_history").fetchone()[0], 1)

    def test_denied_file_restore_keeps_sorted_file_and_history(self):
        from unittest.mock import patch
        sorted_dir = self.root / "TXT"
        sorted_dir.mkdir()
        destination = sorted_dir / "a.txt"
        destination.write_bytes(b"keep exact bytes")
        original = self.root / "a.txt"
        self.worker.moves = [(1, str(original), str(destination), False)]
        with patch.object(shutil, "move", side_effect=PermissionError("denied")):
            self.worker.run()
        self.assertEqual(destination.read_bytes(), b"keep exact bytes")
        self.assertFalse(original.exists())
        self.assertEqual(self.connection.execute(
            "SELECT undone FROM sorting_history WHERE id=1").fetchone(), (0,))
        self.assertEqual(self.connection.execute(
            "SELECT code FROM undo_problems WHERE record_id=1").fetchone(), ("permission",))
        self.assertEqual(self.worker.completed.events[-1][1], 1)

    @unittest.skipUnless(os.name == "nt", "Windows ACL test")
    def test_real_windows_acl_denial_preserves_file_and_history(self):
        identity = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"],
                                  capture_output=True, text=True, check=True)
        match = re.search(r"S-\d+(?:-\d+)+", identity.stdout)
        if match is None:
            self.skipTest("Could not determine the current Windows SID")
        sid = f"*{match.group(0)}"
        sorted_dir = self.root / "TXT"
        sorted_dir.mkdir()
        destination = sorted_dir / "a.txt"
        destination.write_bytes(b"real access denied fixture")
        original = self.root / "a.txt"
        self.worker.moves = [(1, str(original), str(destination), False)]

        deny = subprocess.run(["icacls", str(destination), "/deny", f"{sid}:(D)"],
                              capture_output=True, text=True)
        if deny.returncode:
            self.skipTest(f"Could not set a disposable ACL: {deny.stderr.strip()}")
        try:
            self.worker.run()
        finally:
            restore = subprocess.run(["icacls", str(destination), "/remove:d", sid],
                                     capture_output=True, text=True)
        self.assertEqual(restore.returncode, 0, restore.stderr)
        self.assertEqual(destination.read_bytes(), b"real access denied fixture")
        self.assertFalse(original.exists())
        self.assertEqual(self.connection.execute(
            "SELECT undone FROM sorting_history WHERE id=1").fetchone(), (0,))
        self.assertEqual(self.connection.execute(
            "SELECT code FROM undo_problems WHERE record_id=1").fetchone(), ("permission",))
        self.assertEqual(self.worker.completed.events[-1][1], 1)

    def test_history_failure_moves_restored_file_back(self):
        sorted_dir = self.root / "TXT"
        sorted_dir.mkdir()
        destination = sorted_dir / "a.txt"
        destination.write_bytes(b"keep exact bytes")
        original = self.root / "a.txt"
        self.connection.execute("""CREATE TRIGGER reject_undo BEFORE UPDATE ON sorting_history
            BEGIN SELECT RAISE(ABORT, 'injected history failure'); END""")
        self.connection.commit()
        self.worker.moves = [(1, str(original), str(destination), False)]
        self.worker.run()
        self.assertEqual(destination.read_bytes(), b"keep exact bytes")
        self.assertFalse(original.exists())
        self.assertEqual(self.connection.execute(
            "SELECT undone FROM sorting_history WHERE id=1").fetchone(), (0,))
        self.assertEqual(self.connection.execute(
            "SELECT code FROM undo_problems WHERE record_id=1").fetchone(), ("database",))
        self.assertEqual(self.worker.completed.events[-1][1], 1)

    def test_failed_compensation_reports_file_location(self):
        from unittest.mock import patch
        sorted_dir = self.root / "TXT"
        sorted_dir.mkdir()
        destination = sorted_dir / "a.txt"
        destination.write_bytes(b"keep exact bytes")
        original = self.root / "a.txt"
        self.connection.execute("""CREATE TRIGGER reject_undo BEFORE UPDATE ON sorting_history
            BEGIN SELECT RAISE(ABORT, 'injected history failure'); END""")
        self.connection.commit()
        self.worker.moves = [(1, str(original), str(destination), False)]
        actual_move = shutil.move
        calls = 0

        def fail_second_move(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise PermissionError("injected compensation failure")
            return actual_move(source, target)

        with patch.object(shutil, "move", side_effect=fail_second_move):
            self.worker.run()
        self.assertEqual(original.read_bytes(), b"keep exact bytes")
        self.assertFalse(destination.exists())
        self.assertEqual(self.connection.execute(
            "SELECT undone FROM sorting_history WHERE id=1").fetchone(), (0,))
        code, detail = self.connection.execute(
            "SELECT code, detail FROM undo_problems WHERE record_id=1").fetchone()
        self.assertEqual(code, "database")
        self.assertIn(str(original), detail)
        self.assertIn(str(destination), detail)
        self.assertEqual(self.worker.completed.events[-1][1], 1)
        self.assertFalse(self.worker.failed.events)

    def test_unsafe_undo_path_preserves_file_and_history(self):
        from unittest.mock import patch
        (self.root / "TXT").mkdir()
        destination = self.root / "TXT" / "a.txt"
        destination.write_text("keep")
        self.worker.moves = [(1, str(self.root / "a.txt"), str(destination), True)]
        with patch.dict(namespace, {"validate_undo_paths": lambda *args: (_ for _ in ()).throw(
                ValueError("redirected"))}):
            self.worker.run()
        self.assertEqual(destination.read_text(), "keep")
        self.assertEqual(self.connection.execute("SELECT undone FROM sorting_history").fetchone()[0], 0)
        self.assertEqual(self.worker.problem_counts.get("unsafe_path"), 1)

    def test_unexpected_cleanup_exception_reports_completion(self):
        from unittest.mock import patch
        self.own()
        with patch.object(Worker, "cleanup_archives", side_effect=RuntimeError("unexpected")):
            self.worker.run()
        self.assertEqual(self.worker.problem_counts.get("archive_cleanup"), 1)
        self.assertTrue(self.worker.completed.events)
        self.assertTrue(self.archive.exists())

    def test_cancel_after_first_restore_preserves_remaining_file(self):
        from unittest.mock import patch
        destination_dir = self.root / "TXT"
        destination_dir.mkdir()
        first = destination_dir / "a.txt"
        second = destination_dir / "b.txt"
        first.write_text("first")
        second.write_text("second")
        self.connection.execute("INSERT INTO sorting_history VALUES (2, 'current', ?, ?, 0)",
                                (str(self.root / "b.txt"), str(second)))
        self.connection.commit()
        self.worker.moves = [(1, str(self.root / "a.txt"), str(first), False),
                             (2, str(self.root / "b.txt"), str(second), False)]
        with patch.object(self.worker.progress, "emit", side_effect=lambda *args: self.worker.request_cancel()):
            self.worker.run()
        self.assertEqual((self.root / "a.txt").read_text(), "first")
        self.assertEqual(second.read_text(), "second")
        self.assertEqual(self.connection.execute(
            "SELECT id, undone FROM sorting_history ORDER BY id").fetchall(), [(1, 1), (2, 0)])
        self.assertTrue(self.worker.completed.events[-1][-1])

    def test_cleanup_warning_persists_then_clears_after_retry(self):
        from unittest.mock import patch
        self.own()
        with patch.object(Path, "rmdir", side_effect=PermissionError("locked")):
            self.worker.run()
        warning = self.connection.execute(
            "SELECT code, archive_path FROM archive_cleanup_problems"
        ).fetchone()
        self.assertEqual(warning, ("archive_cleanup", str(self.archive)))
        retry = Worker(self.db, [], batch_id="current")
        retry.run()
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM archive_cleanup_problems").fetchone()[0], 0)

    def test_nonempty_archive_warning_keeps_user_content(self):
        self.own()
        note = self.archive / "keep.txt"
        note.write_text("user content")
        self.worker.run()
        self.assertEqual(note.read_text(), "user content")
        self.assertEqual(self.connection.execute(
            "SELECT code FROM archive_cleanup_problems").fetchone()[0], "archive_nonempty")
        self.worker.run()
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM archive_cleanup_problems").fetchone()[0], 1)

    def test_missing_archive_clears_stale_warning(self):
        self.own()
        self.connection.execute("""INSERT INTO archive_cleanup_problems
            VALUES ('current', ?, 'archive_cleanup', 'locked', '2020')""", (str(self.archive),))
        self.connection.commit()
        self.archive.rmdir()
        self.worker.run()
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM archive_cleanup_problems").fetchone()[0], 0)

    def test_full_undo_with_cleanup_warning_stays_visible(self):
        record = (1, "a.txt", str(self.root / "a.txt"), str(self.root / "TXT/a.txt"),
                  "2020", 1, 0, "current")
        result = namespace["HistoryRefreshWorker"].diagnose_session(
            [record], 1, {}, [], [(str(self.archive), "archive_cleanup", "locked")])
        self.assertEqual(result["counts"], {"archive_cleanup": 1})
        self.assertTrue(result["folders"][0]["cleanup"])

    def test_history_refresh_shows_warning_after_restart(self):
        self.connection.execute("ALTER TABLE sorting_history ADD COLUMN filename TEXT")
        self.connection.execute("ALTER TABLE sorting_history ADD COLUMN timestamp TEXT")
        self.connection.execute("ALTER TABLE sorting_history ADD COLUMN created_folder INTEGER DEFAULT 0")
        self.connection.execute("UPDATE sorting_history SET undone=1, filename='a.txt', timestamp='2020'")
        self.connection.execute("""INSERT INTO archive_cleanup_problems
            VALUES ('current', ?, 'archive_cleanup', 'locked', '2020')""", (str(self.archive),))
        self.connection.commit()
        refresh = namespace["HistoryRefreshWorker"](self.db)
        refresh.completed.events.clear()
        refresh.run()
        sessions, _ = refresh.completed.events[-1]
        self.assertEqual(sessions[0]["undo_status"], "Restored with cleanup warning")
        self.assertEqual(sessions[0]["problems"]["counts"], {"archive_cleanup": 1})

if __name__ == "__main__":
    unittest.main()
