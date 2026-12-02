"""Tests for transactional SQLite chat history storage."""
import os
import hashlib
import json
import shutil
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from unittest.mock import patch

from app.ivan_ai.chat_history import (
    ChatHistoryError,
    ChatHistoryStore,
    INTERRUPTED_RU,
    normalize_state,
    state_sha256,
)


class ChatHistoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = ChatHistoryStore(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_empty_state_round_trip(self):
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        self.assertEqual(self.store.load_state(), {
            "chats": [], "activeId": None, "compact": False
        })

    def test_preserves_order_unicode_newlines_and_unknown_fields(self):
        state = {
            "chats": [
                {"id": "second", "title": "Второй", "custom": {"n": 2}, "messages": [
                    {"role": "user", "text": "Привет 🌍\nстрока 2", "client_tag": "x"},
                    {"role": "assistant", "text": "Ответ"},
                ]},
                {"id": "first", "title": "First", "messages": [
                    {"role": "user", "text": "quote: \"ok\""}
                ]},
            ],
            "activeId": "first",
            "compact": True,
            "futureFlag": {"enabled": True},
        }
        self.store.save_state(state)
        self.assertEqual(self.store.load_state(), state)
        self.assertEqual(state_sha256(self.store.load_state()), state_sha256(state))

    def test_pending_message_is_recovered_using_existing_ui_behavior(self):
        state = {"chats": [{"id": "a", "title": "A", "messages": [
            {"role": "assistant", "text": "partial", "pending": True}
        ]}]}
        normalized = normalize_state(state)
        self.assertEqual(normalized["chats"][0]["messages"][0]["text"], INTERRUPTED_RU)
        self.assertNotIn("pending", normalized["chats"][0]["messages"][0])

    def test_stale_active_chat_falls_back_to_newest_chat(self):
        state = {"chats": [
            {"id": "older", "title": "Older", "messages": []},
            {"id": "newest", "title": "Newest", "messages": []},
        ], "activeId": "deleted-chat"}
        self.assertEqual(normalize_state(state)["activeId"], "newest")

    def test_missing_active_chat_selects_newest_and_empty_history_uses_null(self):
        state = {"chats": [{"id": "only", "title": "Only", "messages": []}]}
        self.assertEqual(normalize_state(state)["activeId"], "only")
        self.assertIsNone(normalize_state({"chats": [], "activeId": "stale"})["activeId"])

    def test_invalid_duplicate_chat_ids_are_rejected(self):
        state = {"chats": [
            {"id": "same", "title": "A", "messages": []},
            {"id": "same", "title": "B", "messages": []},
        ]}
        with self.assertRaises(ChatHistoryError):
            self.store.save_state(state)
        self.assertEqual(self.store.load_state()["chats"], [])

    def test_invalid_active_id_type_is_rejected(self):
        for active_id in ([], {}, 42, True):
            with self.subTest(active_id=active_id):
                with self.assertRaisesRegex(ChatHistoryError, "activeId"):
                    self.store.save_state({"chats": [], "activeId": active_id})

    def test_invalid_role_is_rejected(self):
        with self.assertRaises(ChatHistoryError):
            self.store.save_state({"chats": [{"id": "a", "title": "A",
                "messages": [{"role": "root", "text": "bad"}]}]})

    def test_first_import_never_overwrites_existing_sqlite_state(self):
        existing = {"chats": [{"id": "local", "title": "Local", "messages": [
            {"role": "user", "text": "SQLite data must survive"}
        ]}], "activeId": "local", "compact": True}
        incoming = {"chats": [{"id": "browser", "title": "Browser", "messages": [
            {"role": "user", "text": "older browser snapshot"}
        ]}], "activeId": "browser", "compact": False}
        self.store.save_state(existing)
        with self.assertRaisesRegex(ChatHistoryError, "уже содержит данные"):
            self.store.import_json(json.dumps(incoming, ensure_ascii=False))
        self.assertEqual(self.store.load_state(), existing)

    def test_first_import_rejects_nonempty_app_state_even_without_chat_rows(self):
        with self.store._session() as db:
            db.execute("INSERT INTO app_state(key,value_json) VALUES('custom','true')")
        incoming = json.dumps({"chats": [], "activeId": None, "compact": False})
        with self.assertRaisesRegex(ChatHistoryError, "уже содержит данные"):
            self.store.import_json(incoming)
        with self.store._session() as db:
            value = db.execute("SELECT value_json FROM app_state WHERE key='custom'").fetchone()
        self.assertEqual(value["value_json"], "true")

    def test_import_creates_verified_backup_before_writing(self):
        source = json.dumps({"chats": [{"id": "a", "title": "A",
            "messages": [{"role": "user", "text": "тест"}]}],
            "activeId": "a", "compact": False}, ensure_ascii=False)
        result = self.store.import_json(source)
        backup = Path(result["backup"])
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_text(encoding="utf-8"), source)
        self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(),
                         hashlib.sha256(source.encode("utf-8")).hexdigest())
        self.assertEqual(self.store.load_state()["chats"][0]["id"], "a")

    def test_import_is_idempotent_for_same_source(self):
        source = json.dumps({"chats": [], "activeId": None, "compact": False})
        first = self.store.import_json(source)
        second = self.store.import_json(source)
        self.assertEqual(first["status"], "imported")
        self.assertEqual(second["status"], "already_imported")

    def test_existing_import_rejects_state_hash_mismatch(self):
        source = json.dumps({
            "chats": [{"id": "a", "title": "A", "messages": [
                {"role": "user", "text": "original"}
            ]}],
            "activeId": "a",
            "compact": False,
        })
        self.store.initialize_from_json(source)
        with self.store._session() as db:
            db.execute("UPDATE messages SET text='tampered' WHERE chat_id='a'")
        with self.assertRaisesRegex(ChatHistoryError, "Контрольная сумма"):
            self.store.initialize_from_json(source)
        with self.assertRaisesRegex(ChatHistoryError, "Контрольная сумма"):
            self.store.load_state()

    def test_nonempty_database_without_state_hash_is_not_readable(self):
        self.store.save_state({
            "chats": [{"id": "a", "title": "A", "messages": []}],
            "activeId": "a",
            "compact": False,
        })
        with self.store._session() as db:
            db.execute("DELETE FROM metadata WHERE key='state_sha256'")
        with self.assertRaisesRegex(ChatHistoryError, "отсутствует контрольная сумма"):
            self.store.load_state()
        with self.assertRaisesRegex(ChatHistoryError, "отсутствует контрольная сумма"):
            self.store.initialize_from_json(json.dumps({
                "chats": [], "activeId": None, "compact": False
            }))

    def test_concurrent_first_imports_are_serialized_without_overwrite(self):
        barrier = Barrier(2)
        sources = [
            json.dumps({
                "chats": [{"id": "first", "title": "First", "messages": []}],
                "activeId": "first",
                "compact": False,
            }),
            json.dumps({
                "chats": [{"id": "second", "title": "Second", "messages": []}],
                "activeId": "second",
                "compact": False,
            }),
        ]

        def initialize(source):
            barrier.wait(timeout=5)
            return self.store.initialize_from_json(source)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(initialize, source) for source in sources]
            results = []
            errors = []
            for future in futures:
                try:
                    results.append(future.result(timeout=10))
                except ChatHistoryError as exc:
                    errors.append(exc)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "imported")
        self.assertEqual(len(errors), 1)
        self.assertIn("конфликт источника", str(errors[0]))
        self.assertIn(self.store.load_state()["chats"][0]["id"], {"first", "second"})

    def test_conflicting_source_does_not_overwrite_imported_data(self):
        first = json.dumps({"chats": [], "activeId": None, "compact": False})
        second = json.dumps({"chats": [{"id": "b", "title": "B", "messages": []}],
                             "activeId": "b", "compact": False})
        self.store.import_json(first)
        with self.assertRaises(ChatHistoryError):
            self.store.import_json(second)
        self.assertEqual(self.store.load_state()["chats"], [])

    def test_export_and_restore_round_trip(self):
        state = {"chats": [{"id": "a", "title": "A", "messages": [
            {"role": "user", "text": "line 1\nline 2"}]}], "activeId": "a", "compact": True}
        self.store.save_state(state)
        backup = self.store.backup_source(self.store.export_json())
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        self.store.restore_json(backup)
        self.assertEqual(self.store.load_state(), state)

    def test_restore_rejects_backup_with_corrupt_hash(self):
        backup = self.store.backup_source(json.dumps({
            "chats": [], "activeId": None, "compact": False
        }))
        original_bytes = backup.read_bytes()
        backup.write_bytes(original_bytes[:-1] + bytes([original_bytes[-1] ^ 1]))
        with self.assertRaisesRegex(ChatHistoryError, "Хеш резервной копии"):
            self.store.restore_json(backup)
        self.assertEqual(self.store.load_state()["chats"], [])

    def test_restore_requires_manifest(self):
        backup = self.store.backup_dir / "unverified.json"
        backup.write_text(json.dumps({
            "chats": [], "activeId": None, "compact": False
        }), encoding="utf-8")
        with self.assertRaisesRegex(ChatHistoryError, "Манифест"):
            self.store.restore_json(backup)

    def test_restore_rejects_manifest_metadata_mismatch(self):
        for field, value in (
            ("size_bytes", 0),
            ("schema_version", 999),
            ("schema_version", True),
            ("size_bytes", True),
            ("source_key", "unexpected-source"),
        ):
            with self.subTest(field=field):
                backup = self.store.backup_source(json.dumps({
                    "chats": [], "activeId": None, "compact": False
                }))
                manifest_path = backup.with_suffix(".json.manifest")
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest[field] = value
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaisesRegex(ChatHistoryError, "Метаданные"):
                    self.store.restore_json(backup)
                self.assertEqual(self.store.load_state()["chats"], [])

    def test_restore_rejects_non_object_manifest(self):
        backup = self.store.backup_source(json.dumps({
            "chats": [], "activeId": None, "compact": False
        }))
        backup.with_suffix(".json.manifest").write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ChatHistoryError, "неверный формат"):
            self.store.restore_json(backup)

    def test_restore_snapshots_current_database_before_replacing_it(self):
        original = {"chats": [{"id": "before", "title": "Before", "messages": []}],
                    "activeId": "before", "compact": False}
        replacement = {"chats": [{"id": "after", "title": "After", "messages": []}],
                       "activeId": "after", "compact": True}
        self.store.save_state(original)
        backup = self.store.backup_source(json.dumps(replacement))
        before = set(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3"))
        self.store.restore_json(backup)
        after = set(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3"))
        self.assertEqual(len(after - before), 1)
        snapshot = next(iter(after - before))
        snapshot_store = ChatHistoryStore(snapshot.parent / "snapshot-data")
        snapshot_store.database_path = snapshot
        self.assertEqual(snapshot_store.load_state(), original)
        self.assertEqual(self.store.load_state(), replacement)

    def test_restore_does_not_change_history_when_current_database_snapshot_fails(self):
        original = {"chats": [{"id": "safe", "title": "Safe", "messages": [
            {"role": "user", "text": "keep current history"}
        ]}], "activeId": "safe", "compact": False}
        replacement = {"chats": [{"id": "replacement", "title": "Replacement",
                                   "messages": []}],
                       "activeId": "replacement", "compact": True}
        self.store.save_state(original)
        backup = self.store.backup_source(json.dumps(replacement))

        with patch.object(self.store, "_backup_database_before_restore",
                          side_effect=ChatHistoryError("simulated snapshot failure")):
            with self.assertRaisesRegex(ChatHistoryError, "simulated snapshot failure"):
                self.store.restore_json(backup)

        self.assertEqual(self.store.load_state(), original)

    def test_restore_write_failure_rolls_back_and_keeps_pre_restore_snapshot(self):
        original = {"chats": [{"id": "safe", "title": "Safe", "messages": [
            {"role": "user", "text": "preserve after failed restore"}
        ]}], "activeId": "safe", "compact": False}
        replacement = {"chats": [{"id": "replacement", "title": "Replacement",
                                   "messages": []}],
                       "activeId": "replacement", "compact": True}
        self.store.save_state(original)
        backup = self.store.backup_source(json.dumps(replacement))
        write_state = self.store._write_state

        def fail_after_partial_delete(db, normalized):
            db.execute("DELETE FROM messages")
            db.execute("DELETE FROM chats")
            raise RuntimeError("simulated restore write failure")

        self.store._write_state = fail_after_partial_delete
        try:
            with self.assertRaisesRegex(RuntimeError, "simulated restore write failure"):
                self.store.restore_json(backup)
        finally:
            self.store._write_state = write_state

        self.assertEqual(self.store.load_state(), original)
        snapshots = list(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3"))
        self.assertEqual(len(snapshots), 1)
        snapshot_store = ChatHistoryStore(self.root / "snapshot-data")
        snapshot_store.database_path = snapshots[0]
        self.assertEqual(snapshot_store.load_state(), original)

    def test_failed_write_rolls_back_without_losing_previous_history(self):
        original = {"chats": [{"id": "safe", "title": "Safe", "messages": [
            {"role": "user", "text": "preserve me"}
        ]}], "activeId": "safe", "compact": False}
        self.store.save_state(original)
        write_state = self.store._write_state

        def fail_after_partial_delete(db, normalized):
            db.execute("DELETE FROM messages")
            db.execute("DELETE FROM chats")
            raise RuntimeError("simulated write failure")

        self.store._write_state = fail_after_partial_delete
        try:
            with self.assertRaisesRegex(RuntimeError, "simulated write failure"):
                self.store.save_state({"chats": [], "activeId": None, "compact": False})
        finally:
            self.store._write_state = write_state
        self.assertEqual(self.store.load_state(), original)

    def test_connect_closes_handle_when_pragma_setup_fails(self):
        real_connect = sqlite3.connect
        opened = []

        class ConnectionProxy:
            def __init__(self, connection):
                self.connection = connection
                self.closed = False

            def execute(self, sql, *args):
                raise OSError("simulated PRAGMA setup failure")

            def close(self):
                self.closed = True
                self.connection.close()

        def failing_setup(path, *args, **kwargs):
            proxy = ConnectionProxy(real_connect(path, *args, **kwargs))
            opened.append(proxy)
            return proxy

        with patch("app.ivan_ai.chat_history.sqlite3.connect", side_effect=failing_setup):
            with self.assertRaisesRegex(OSError, "PRAGMA setup failure"):
                self.store._connect()

        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened[0].connection.execute("SELECT 1")

    def test_restore_snapshot_closes_source_when_target_open_fails(self):
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        real_connect = sqlite3.connect
        opened_source = []

        def connect_with_target_failure(path, *args, **kwargs):
            if Path(path) == self.store.database_path:
                connection = real_connect(path, *args, **kwargs)
                opened_source.append(connection)
                return connection
            raise OSError("simulated target open failure")

        with patch("app.ivan_ai.chat_history.sqlite3.connect",
                   side_effect=connect_with_target_failure):
            with self.assertRaisesRegex(OSError, "target open failure"):
                self.store._backup_database_before_restore()

        self.assertEqual(len(opened_source), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened_source[0].execute("SELECT 1")
        self.assertEqual(
            list(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3")),
            [],
        )

    def test_database_handles_are_released_for_directory_removal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "managed"
            store = ChatHistoryStore(root)
            store.save_state({"chats": [], "activeId": None, "compact": False})
            store.load_state()
            shutil.rmtree(root)
            self.assertFalse(root.exists())

    def test_integrity_and_foreign_key_checks(self):
        self.store.save_state({"chats": [{"id": "a", "title": "A",
            "messages": [{"role": "user", "text": "ok"}]}]})
        result = self.store.integrity_check()
        self.assertEqual(result["integrity"], ["ok"])
        self.assertEqual(result["foreign_key_violations"], [])

    def test_database_and_backups_live_under_managed_root(self):
        self.assertEqual(self.store.database_path, self.root / "ivan-history.sqlite3")
        self.assertEqual(self.store.backup_dir, self.root / "backups")

    def test_managed_root_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            target = base / "target"
            target.mkdir()
            linked = base / "linked"
            try:
                linked.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")
            with self.assertRaises(ChatHistoryError):
                ChatHistoryStore(linked)

    def test_managed_root_rejects_symlinked_ancestor_before_creating_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            target = base / "real-parent"
            target.mkdir()
            linked_parent = base / "linked-parent"
            try:
                linked_parent.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")
            managed_root = linked_parent / "managed"
            with self.assertRaises(ChatHistoryError):
                ChatHistoryStore(managed_root)
            self.assertFalse((target / "managed").exists())

    def test_managed_root_rejects_symlink_parent_traversal_before_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            real_parent = base / "real-parent"
            target = real_parent / "subdir"
            target.mkdir(parents=True)
            linked_parent = base / "linked-parent"
            try:
                linked_parent.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")
            managed_root = linked_parent / ".." / "managed"
            with self.assertRaisesRegex(ChatHistoryError, "переходы к родительскому"):
                ChatHistoryStore(managed_root)
            self.assertFalse((real_parent / "managed").exists())

    def test_existing_store_rejects_ancestor_replaced_by_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            parent = base / "parent"
            parent.mkdir()
            store = ChatHistoryStore(parent / "managed")
            moved_parent = base / "moved-parent"
            parent.rename(moved_parent)
            outside = base / "outside"
            outside.mkdir()
            try:
                parent.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are unavailable on this runner.")
            with self.assertRaises(ChatHistoryError):
                store.load_state()
            self.assertFalse((outside / "managed").exists())

    def test_backup_directory_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "managed"
            root.mkdir()
            target = Path(temporary) / "outside"
            target.mkdir()
            (root / "backups").symlink_to(target, target_is_directory=True)
            with self.assertRaises(ChatHistoryError):
                ChatHistoryStore(root)
            self.assertEqual(list(target.iterdir()), [])

    def test_database_symlink_is_rejected_before_open(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "managed"
            root.mkdir()
            outside = Path(temporary) / "outside.sqlite3"
            outside.write_bytes(b"do not touch")
            (root / "ivan-history.sqlite3").symlink_to(outside)
            with self.assertRaises(ChatHistoryError):
                ChatHistoryStore(root)
            self.assertEqual(outside.read_bytes(), b"do not touch")

    def test_wal_symlink_is_rejected_before_open(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "managed"
            store = ChatHistoryStore(root)
            outside = Path(temporary) / "outside-wal"
            outside.write_bytes(b"do not touch")
            Path(str(store.database_path) + "-wal").symlink_to(outside)
            with self.assertRaises(ChatHistoryError):
                store.load_state()
            self.assertEqual(outside.read_bytes(), b"do not touch")


    def test_concurrent_full_state_writes_remain_atomic_and_verifiable(self):
        worker_count = 6
        writes_per_worker = 5
        barrier = Barrier(worker_count)
        expected = {}

        for worker in range(worker_count):
            for sequence in range(writes_per_worker):
                state = {
                    "chats": [{
                        "id": f"worker-{worker}-{sequence}",
                        "title": f"Worker {worker} write {sequence}",
                        "messages": [
                            {"role": "user", "text": f"payload-{worker}-{sequence}-" + "x" * 2048},
                            {"role": "assistant", "text": f"response-{worker}-{sequence}"},
                        ],
                    }],
                    "activeId": f"worker-{worker}-{sequence}",
                    "compact": bool(sequence % 2),
                    "writer": worker,
                    "sequence": sequence,
                }
                expected[state_sha256(normalize_state(state))] = normalize_state(state)

        def writer(worker):
            barrier.wait(timeout=5)
            digests = []
            for sequence in range(writes_per_worker):
                state = {
                    "chats": [{
                        "id": f"worker-{worker}-{sequence}",
                        "title": f"Worker {worker} write {sequence}",
                        "messages": [
                            {"role": "user", "text": f"payload-{worker}-{sequence}-" + "x" * 2048},
                            {"role": "assistant", "text": f"response-{worker}-{sequence}"},
                        ],
                    }],
                    "activeId": f"worker-{worker}-{sequence}",
                    "compact": bool(sequence % 2),
                    "writer": worker,
                    "sequence": sequence,
                }
                digests.append(self.store.save_state(state))
            return digests

        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(writer, worker) for worker in range(worker_count)]
            written_digests = [
                digest
                for future in futures
                for digest in future.result(timeout=30)
            ]

        final_state = self.store.load_state()
        final_digest = state_sha256(final_state)
        self.assertIn(final_digest, written_digests)
        self.assertEqual(final_state, expected[final_digest])
        self.assertEqual(self.store.integrity_check()["integrity"], ["ok"])
        self.assertEqual(self.store.integrity_check()["foreign_key_violations"], [])


    def test_restore_snapshot_backup_failure_closes_handles_and_removes_partial_file(self):
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        source = sqlite3.connect(self.store.database_path)
        opened_targets = []

        class SourceProxy:
            def backup(self, target):
                raise OSError("simulated online backup failure")

            def close(self):
                source.close()

        real_connect = sqlite3.connect

        def track_target(path, *args, **kwargs):
            target = real_connect(path, *args, **kwargs)
            opened_targets.append(target)
            return target

        with patch.object(self.store, "_connect", return_value=SourceProxy()):
            with patch("app.ivan_ai.chat_history.sqlite3.connect", side_effect=track_target):
                with self.assertRaisesRegex(OSError, "online backup failure"):
                    self.store._backup_database_before_restore()

        self.assertEqual(len(opened_targets), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened_targets[0].execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            source.execute("SELECT 1")
        self.assertEqual(
            list(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3")),
            [],
        )

    def test_restore_snapshot_integrity_check_failure_closes_handles_and_removes_partial_file(self):
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        source = sqlite3.connect(self.store.database_path)
        opened_targets = []

        class CursorProxy:
            def __iter__(self):
                return iter([("simulated corruption",)])

        class TargetProxy:
            def __init__(self, connection):
                self.connection = connection

            def execute(self, sql, *args):
                if sql == "PRAGMA integrity_check":
                    return CursorProxy()
                return self.connection.execute(sql, *args)

            def commit(self):
                return self.connection.commit()

            def close(self):
                return self.connection.close()

        class SourceProxy:
            def backup(self, target):
                source.backup(target.connection)

            def close(self):
                source.close()

        real_connect = sqlite3.connect

        def tracked_target(path, *args, **kwargs):
            connection = real_connect(path, *args, **kwargs)
            proxy = TargetProxy(connection)
            opened_targets.append(connection)
            return proxy

        with patch.object(self.store, "_connect", return_value=SourceProxy()):
            with patch("app.ivan_ai.chat_history.sqlite3.connect", side_effect=tracked_target):
                with self.assertRaisesRegex(ChatHistoryError, "повреждена"):
                    self.store._backup_database_before_restore()

        self.assertEqual(len(opened_targets), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened_targets[0].execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            source.execute("SELECT 1")
        self.assertEqual(
            list(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3")),
            [],
        )

    def test_restore_snapshot_integrity_check_exception_closes_handles_and_removes_partial_file(self):
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        source = sqlite3.connect(self.store.database_path)
        opened_targets = []

        class TargetProxy:
            def __init__(self, connection):
                self.connection = connection

            def execute(self, sql, *args):
                if sql == "PRAGMA integrity_check":
                    raise OSError("simulated integrity check execution failure")
                return self.connection.execute(sql, *args)

            def commit(self):
                return self.connection.commit()

            def close(self):
                return self.connection.close()

        class SourceProxy:
            def backup(self, target):
                source.backup(target.connection)

            def close(self):
                source.close()

        real_connect = sqlite3.connect

        def tracked_target(path, *args, **kwargs):
            connection = real_connect(path, *args, **kwargs)
            opened_targets.append(connection)
            return TargetProxy(connection)

        with patch.object(self.store, "_connect", return_value=SourceProxy()):
            with patch("app.ivan_ai.chat_history.sqlite3.connect", side_effect=tracked_target):
                with self.assertRaisesRegex(OSError, "integrity check execution failure"):
                    self.store._backup_database_before_restore()

        self.assertEqual(len(opened_targets), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened_targets[0].execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            source.execute("SELECT 1")
        self.assertEqual(
            list(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3")),
            [],
        )

    def test_restore_snapshot_includes_committed_wal_state(self):
        keeper = sqlite3.connect(self.store.database_path)
        try:
            keeper.execute("PRAGMA journal_mode = WAL")
            keeper.execute("PRAGMA wal_autocheckpoint = 0")
            state = {
                "chats": [{"id": "wal", "title": "WAL state", "messages": [
                    {"role": "user", "text": "committed while WAL is active"}
                ]}],
                "activeId": "wal",
                "compact": True,
            }
            self.store.save_state(state)
            wal_path = Path(str(self.store.database_path) + "-wal")
            self.assertTrue(wal_path.exists())
            snapshot = self.store._backup_database_before_restore()
            self.assertIsNotNone(snapshot)
            snapshot_store = ChatHistoryStore(self.root / "snapshot-data")
            snapshot_store.database_path = snapshot
            self.assertEqual(snapshot_store.load_state(), state)
        finally:
            keeper.close()



    def test_atomic_write_closes_temp_descriptor_when_path_check_fails(self):
        real_mkstemp = tempfile.mkstemp
        captured = {}
        calls = 0

        def capture_mkstemp(*args, **kwargs):
            fd, name = real_mkstemp(*args, **kwargs)
            captured["fd"] = fd
            return fd, name

        def reject_on_post_create_check(path):
            nonlocal calls
            calls += 1
            if calls == 4:
                raise ChatHistoryError("simulated path replacement")

        with patch("app.ivan_ai.chat_history.tempfile.mkstemp", side_effect=capture_mkstemp):
            with patch.object(self.store, "_reject_reparse_point",
                              side_effect=reject_on_post_create_check):
                with self.assertRaisesRegex(ChatHistoryError, "simulated"):
                    self.store._atomic_write(self.store.backup_dir / "descriptor-test.json", b"{}")

        with self.assertRaises(OSError):
            os.fstat(captured["fd"])

    def test_backup_write_rejects_backup_directory_replaced_by_symlink(self):
        with tempfile.TemporaryDirectory() as outside:
            original = self.root / "backups-original"
            self.store.backup_dir.rename(original)
            try:
                self.store.backup_dir.symlink_to(Path(outside), target_is_directory=True)
            except (OSError, NotImplementedError):
                original.rename(self.store.backup_dir)
                self.skipTest("directory symlinks are unavailable on this runner")
            with self.assertRaises(ChatHistoryError):
                self.store.backup_source('{"chats":[]}')
            self.assertEqual(list(Path(outside).iterdir()), [])

    def test_restore_rejects_backup_outside_managed_backup_directory(self):
        outside = self.root / "outside-backup.json"
        outside.write_text('{"chats":[]}', encoding="utf-8")
        with self.assertRaisesRegex(ChatHistoryError, "непосредственно"):
            self.store.restore_json(outside)

    def test_restore_rejects_parent_traversal_before_path_normalization(self):
        backup = self.store.backup_source('{"chats":[]}')
        traversal = self.store.backup_dir / ".." / self.store.backup_dir.name / backup.name
        with self.assertRaisesRegex(ChatHistoryError, "переходы к родительскому"):
            self.store.restore_json(traversal)

    def test_session_preserves_operation_error_when_rollback_and_close_fail(self):
        class BrokenConnection:
            def __init__(self):
                self.calls = []

            def rollback(self):
                self.calls.append("rollback")
                raise OSError("rollback cleanup failed")

            def close(self):
                self.calls.append("close")
                raise OSError("close cleanup failed")

        db = BrokenConnection()
        with patch.object(self.store, "_connect", return_value=db):
            with self.assertRaisesRegex(RuntimeError, "primary operation failure") as raised:
                with self.store._session():
                    raise RuntimeError("primary operation failure")

        self.assertEqual(db.calls, ["rollback", "close"])
        notes = getattr(raised.exception, "__notes__", [])
        self.assertTrue(any("rollback cleanup failed" in note for note in notes))
        self.assertTrue(any("close cleanup failed" in note for note in notes))

    def test_session_preserves_commit_error_when_rollback_and_close_fail(self):
        class BrokenConnection:
            def __init__(self):
                self.calls = []

            def commit(self):
                self.calls.append("commit")
                raise OSError("primary commit failure")

            def rollback(self):
                self.calls.append("rollback")
                raise OSError("rollback cleanup failed")

            def close(self):
                self.calls.append("close")
                raise OSError("close cleanup failed")

        db = BrokenConnection()
        with patch.object(self.store, "_connect", return_value=db):
            with self.assertRaisesRegex(OSError, "primary commit failure") as raised:
                with self.store._session():
                    pass

        self.assertEqual(db.calls, ["commit", "rollback", "close"])
        notes = getattr(raised.exception, "__notes__", [])
        self.assertTrue(any("rollback cleanup failed" in note for note in notes))
        self.assertTrue(any("close cleanup failed" in note for note in notes))

    def test_session_exposes_close_error_after_successful_commit(self):
        class BrokenCloseConnection:
            def __init__(self):
                self.calls = []

            def commit(self):
                self.calls.append("commit")

            def close(self):
                self.calls.append("close")
                raise OSError("close after commit failed")

        db = BrokenCloseConnection()
        with patch.object(self.store, "_connect", return_value=db):
            with self.assertRaisesRegex(OSError, "close after commit failed"):
                with self.store._session():
                    pass

        self.assertEqual(db.calls, ["commit", "close"])

    def test_session_rolls_back_and_closes_for_base_exception(self):
        class StopNow(BaseException):
            pass

        class TrackedConnection:
            def __init__(self):
                self.calls = []

            def rollback(self):
                self.calls.append("rollback")

            def close(self):
                self.calls.append("close")

        db = TrackedConnection()
        with patch.object(self.store, "_connect", return_value=db):
            with self.assertRaisesRegex(StopNow, "stop now"):
                with self.store._session():
                    raise StopNow("stop now")

        self.assertEqual(db.calls, ["rollback", "close"])



    def test_restore_snapshot_preserves_integrity_error_when_both_closes_fail(self):
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        real_connect = sqlite3.connect
        source = real_connect(self.store.database_path)
        opened_targets = []

        class TargetProxy:
            def __init__(self, connection):
                self.connection = connection

            def execute(self, sql, *args):
                if sql == "PRAGMA integrity_check":
                    raise ChatHistoryError("primary snapshot integrity failure")
                return self.connection.execute(sql, *args)

            def commit(self):
                return self.connection.commit()

            def close(self):
                self.connection.close()
                raise OSError("target close cleanup failure")

        class SourceProxy:
            def backup(self, target):
                source.backup(target.connection)

            def close(self):
                source.close()
                raise OSError("source close cleanup failure")

        def tracked_target(path, *args, **kwargs):
            connection = real_connect(path, *args, **kwargs)
            opened_targets.append(connection)
            return TargetProxy(connection)

        with patch.object(self.store, "_connect", return_value=SourceProxy()):
            with patch("app.ivan_ai.chat_history.sqlite3.connect", side_effect=tracked_target):
                with self.assertRaisesRegex(ChatHistoryError, "primary snapshot integrity failure") as raised:
                    self.store._backup_database_before_restore()

        self.assertTrue(any("target close cleanup failure" in note for note in raised.exception.__notes__))
        self.assertTrue(any("source close cleanup failure" in note for note in raised.exception.__notes__))
        self.assertEqual(len(opened_targets), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened_targets[0].execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            source.execute("SELECT 1")
        self.assertEqual(
            list(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3")),
            [],
        )

    def test_restore_snapshot_is_removed_when_connection_close_fails_after_success(self):
        self.store.save_state({"chats": [], "activeId": None, "compact": False})
        real_connect = sqlite3.connect
        source = real_connect(self.store.database_path)
        opened_targets = []

        class TargetProxy:
            def __init__(self, connection):
                self.connection = connection

            def execute(self, sql, *args):
                return self.connection.execute(sql, *args)

            def commit(self):
                return self.connection.commit()

            def close(self):
                self.connection.close()
                raise OSError("target close failed after successful backup")

        class SourceProxy:
            def backup(self, target):
                source.backup(target.connection)

            def close(self):
                source.close()

        def tracked_target(path, *args, **kwargs):
            connection = real_connect(path, *args, **kwargs)
            opened_targets.append(connection)
            return TargetProxy(connection)

        with patch.object(self.store, "_connect", return_value=SourceProxy()):
            with patch("app.ivan_ai.chat_history.sqlite3.connect", side_effect=tracked_target):
                with self.assertRaisesRegex(OSError, "target close failed after successful backup"):
                    self.store._backup_database_before_restore()

        self.assertEqual(len(opened_targets), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            opened_targets[0].execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            source.execute("SELECT 1")
        self.assertEqual(
            list(self.store.backup_dir.glob("ivan-history-before-restore-*.sqlite3")),
            [],
        )

if __name__ == "__main__":
    unittest.main()
