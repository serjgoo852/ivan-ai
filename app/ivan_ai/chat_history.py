"""Durable, transactional SQLite storage for Ivan's chat history.

This module is deliberately independent of the UI bridge. It never deletes or
modifies the browser localStorage source; callers provide a snapshot string.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


SCHEMA_VERSION = 1
INTERRUPTED_RU = "Запрос не был завершён. Отправьте сообщение повторно."
INTERRUPTED_EN = "The request was interrupted. Please send your message again."


class ChatHistoryError(ValueError):
    """Raised when chat history is invalid or cannot be safely persisted."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def state_sha256(state: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(state).encode("utf-8")).hexdigest()


def normalize_state(state: Any) -> dict[str, Any]:
    """Validate and normalize only the pending-message behavior already in the UI."""
    if not isinstance(state, dict):
        raise ChatHistoryError("Состояние истории должно быть JSON-объектом.")
    result = dict(state)
    chats = result.get("chats", [])
    if not isinstance(chats, list):
        raise ChatHistoryError("Поле chats должно быть массивом.")
    seen_ids: set[str] = set()
    normalized_chats = []
    for chat in chats:
        if not isinstance(chat, dict):
            raise ChatHistoryError("Каждый чат должен быть объектом.")
        chat_id, title, messages = chat.get("id"), chat.get("title"), chat.get("messages")
        if not isinstance(chat_id, str) or not chat_id.strip() or chat_id in seen_ids:
            raise ChatHistoryError("ID чата должен быть непустым и уникальным.")
        if not isinstance(title, str) or not isinstance(messages, list):
            raise ChatHistoryError("У чата должны быть строковый title и массив messages.")
        seen_ids.add(chat_id)
        clean_chat = dict(chat)
        clean_messages = []
        for message in messages:
            if not isinstance(message, dict):
                raise ChatHistoryError("Каждое сообщение должно быть объектом.")
            role, message_text = message.get("role"), message.get("text")
            if role not in ("user", "assistant", "system") or not isinstance(message_text, str):
                raise ChatHistoryError("Некорректная роль или текст сообщения.")
            clean_message = dict(message)
            if clean_message.pop("pending", False):
                clean_message["text"] = (
                    INTERRUPTED_RU
                )
            clean_messages.append(clean_message)
        clean_chat["messages"] = clean_messages
        normalized_chats.append(clean_chat)
    result["chats"] = normalized_chats
    active_id = result.get("activeId")
    if active_id is not None and not isinstance(active_id, str):
        raise ChatHistoryError("Поле activeId должно быть строкой или null.")
    if active_id not in seen_ids:
        # Match ui/app.js startup behavior: select the newest chat when the
        # persisted active ID is absent or stale; use null when there are none.
        result["activeId"] = normalized_chats[-1]["id"] if normalized_chats else None
    result.setdefault("compact", False)
    return result


class ChatHistoryStore:
    """SQLite chat-state store rooted in the supplied managed data directory."""

    @staticmethod
    def _reject_reparse_point(path: Path) -> None:
        """Reject symlinks and Windows reparse points in the full existing path chain."""
        raw_path = Path(path)
        if os.pardir in raw_path.parts:
            raise ChatHistoryError(
                "Путь хранилища не может содержать переходы к родительскому каталогу."
            )
        absolute_path = Path(os.path.abspath(os.fspath(raw_path)))
        # lstat() on the leaf alone follows any symlink/junction in its parents.
        # Inspect every existing component without resolving it so an ancestor
        # reparse point is rejected before mkdir(), SQLite open, or backup I/O.
        for candidate in (absolute_path, *absolute_path.parents):
            try:
                info = candidate.lstat()
            except FileNotFoundError:
                continue
            attributes = getattr(info, "st_file_attributes", 0)
            is_reparse_point = bool(attributes & 0x400)
            if candidate.is_symlink() or is_reparse_point:
                raise ChatHistoryError(
                    "Путь хранилища или его родительский каталог не может быть "
                    "символической ссылкой или junction."
                )

    def __init__(self, data_root: str | Path):
        self.data_root = Path(data_root)
        self._reject_reparse_point(self.data_root)
        self.data_root.mkdir(parents=True, exist_ok=True)
        self._reject_reparse_point(self.data_root)
        self.database_path = self.data_root / "ivan-history.sqlite3"
        self.backup_dir = self.data_root / "backups"
        self._reject_reparse_point(self.database_path)
        self._reject_reparse_point(self.backup_dir)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._reject_reparse_point(self.backup_dir)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        for path in (
            self.data_root,
            self.database_path,
            Path(str(self.database_path) + "-wal"),
            Path(str(self.database_path) + "-shm"),
            Path(str(self.database_path) + "-journal"),
            self.backup_dir,
        ):
            self._reject_reparse_point(path)
        connection = sqlite3.connect(self.database_path, timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA synchronous = FULL")
            return connection
        except BaseException:
            # A partially configured handle must not leak if PRAGMA setup fails.
            try:
                connection.close()
            except Exception:
                pass
            raise

    @staticmethod
    def _rollback_and_close_after_error(
        db: sqlite3.Connection, primary_error: BaseException
    ) -> None:
        """Attempt both cleanup operations without replacing the original failure."""
        try:
            db.rollback()
        except BaseException as cleanup_error:
            primary_error.add_note(
                f"SQLite rollback also failed: {cleanup_error!r}"
            )
        try:
            db.close()
        except BaseException as cleanup_error:
            primary_error.add_note(
                f"SQLite close also failed: {cleanup_error!r}"
            )

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:
        """Commit/rollback and always close without masking the primary failure."""
        db = self._connect()
        try:
            yield db
        except BaseException as operation_error:
            self._rollback_and_close_after_error(db, operation_error)
            raise
        else:
            try:
                db.commit()
            except BaseException as commit_error:
                self._rollback_and_close_after_error(db, commit_error)
                raise
            else:
                # A close failure after a successful transaction is itself the
                # primary failure and must remain visible to the caller.
                db.close()

    def _initialize(self) -> None:
        with self._session() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    position INTEGER NOT NULL UNIQUE,
                    extra_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY,
                    chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    extra_json TEXT NOT NULL,
                    UNIQUE(chat_id, position)
                );
                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)
            current = db.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()
            if current is None:
                db.execute("INSERT INTO metadata(key,value) VALUES('schema_version',?)",
                           (str(SCHEMA_VERSION),))
            elif int(current["value"]) != SCHEMA_VERSION:
                raise ChatHistoryError("Версия базы истории не поддерживается.")

    @staticmethod
    def _split_extra(value: dict[str, Any], known: set[str]) -> dict[str, Any]:
        return {key: item for key, item in value.items() if key not in known}

    def _read_state(self, db: sqlite3.Connection) -> dict[str, Any]:
        chats = []
        for chat in db.execute("SELECT * FROM chats ORDER BY position"):
            item = {"id": chat["id"], "title": chat["title"], "messages": []}
            item.update(json.loads(chat["extra_json"]))
            for message in db.execute(
                "SELECT * FROM messages WHERE chat_id=? ORDER BY position", (chat["id"],)
            ):
                msg = {"role": message["role"], "text": message["text"]}
                msg.update(json.loads(message["extra_json"]))
                item["messages"].append(msg)
            chats.append(item)
        state = {"chats": chats}
        for row in db.execute("SELECT key,value_json FROM app_state"):
            state[row["key"]] = json.loads(row["value_json"])
        state.setdefault("activeId", None)
        state.setdefault("compact", False)
        return state

    def _read_verified_state(
        self, db: sqlite3.Connection, *, check_integrity: bool = False
    ) -> dict[str, Any]:
        if check_integrity:
            integrity = [row[0] for row in db.execute("PRAGMA integrity_check")]
            if integrity != ["ok"]:
                raise ChatHistoryError("Проверка целостности базы истории не пройдена.")
            foreign_keys = list(db.execute("PRAGMA foreign_key_check"))
            if foreign_keys:
                raise ChatHistoryError("В базе истории обнаружены нарушенные связи.")
        state = self._read_state(db)
        marker = db.execute(
            "SELECT value FROM metadata WHERE key='state_sha256'"
        ).fetchone()
        source_marker = db.execute(
            "SELECT value FROM metadata WHERE key='source_sha256'"
        ).fetchone()
        has_rows = db.execute(
            "SELECT EXISTS(SELECT 1 FROM chats) OR "
            "EXISTS(SELECT 1 FROM messages) OR EXISTS(SELECT 1 FROM app_state)"
        ).fetchone()[0]
        if marker is None:
            if source_marker:
                raise ChatHistoryError(
                    "Маркер импорта найден без контрольной суммы состояния."
                )
            if has_rows:
                raise ChatHistoryError(
                    "В базе истории отсутствует контрольная сумма; автоматическое чтение запрещено."
                )
        elif marker["value"] != state_sha256(state):
            raise ChatHistoryError(
                "Контрольная сумма сохранённой истории не совпадает; данные не загружены."
            )
        return state

    def load_state(self) -> dict[str, Any]:
        with self._session() as db:
            return self._read_verified_state(db)

    def initialize_from_json(self, source_json: str) -> dict[str, Any]:
        """Initialize an empty store once; thereafter verify SQLite before trusting it."""
        if not isinstance(source_json, str):
            raise ChatHistoryError("Исходная история должна быть JSON-строкой.")
        with self._session() as db:
            source_marker = db.execute(
                "SELECT value FROM metadata WHERE key='source_sha256'"
            ).fetchone()
            saved_marker = db.execute(
                "SELECT value FROM metadata WHERE key='state_sha256'"
            ).fetchone()
            if source_marker or saved_marker:
                if source_marker and not saved_marker:
                    raise ChatHistoryError(
                        "Маркер импорта найден без контрольной суммы состояния."
                    )
                state = self._read_verified_state(db, check_integrity=True)
                return {"status": "existing", "state": state}
            # A marker-free database must also be verified as truly empty before
            # importing; nonempty untracked rows are never treated as a fresh store.
            self._read_verified_state(db, check_integrity=True)
        imported = self.import_json(source_json)
        return {**imported, "state": self.load_state()}

    def _write_state(self, db: sqlite3.Connection, normalized: dict[str, Any]) -> str:
        db.execute("DELETE FROM messages")
        db.execute("DELETE FROM chats")
        db.execute("DELETE FROM app_state")
        for position, chat in enumerate(normalized["chats"]):
            db.execute(
                "INSERT INTO chats(id,title,position,extra_json) VALUES(?,?,?,?)",
                (chat["id"], chat["title"], position,
                 canonical_json(self._split_extra(chat, {"id", "title", "messages"}))),
            )
            for msg_position, message in enumerate(chat["messages"]):
                db.execute(
                    "INSERT INTO messages(chat_id,position,role,text,extra_json) VALUES(?,?,?,?,?)",
                    (chat["id"], msg_position, message["role"], message["text"],
                     canonical_json(self._split_extra(message, {"role", "text"}))),
                )
        for key, value in normalized.items():
            if key != "chats":
                db.execute("INSERT INTO app_state(key,value_json) VALUES(?,?)",
                           (key, canonical_json(value)))
        digest = state_sha256(normalized)
        db.execute("INSERT OR REPLACE INTO metadata(key,value) VALUES('state_sha256',?)",
                   (digest,))
        return digest

    def save_state(self, state: dict[str, Any]) -> str:
        normalized = normalize_state(state)
        with self._session() as db:
            db.execute("BEGIN IMMEDIATE")
            digest = self._write_state(db, normalized)
        return digest

    def _atomic_write(self, destination: Path, payload: bytes) -> None:
        self._reject_reparse_point(destination.parent)
        destination.parent.mkdir(parents=True, exist_ok=True)
        self._reject_reparse_point(destination.parent)
        self._reject_reparse_point(destination)
        fd, temp_name = tempfile.mkstemp(prefix=".ivan-backup-", dir=destination.parent)
        try:
            # Transfer descriptor ownership immediately. Any later path-validation
            # failure must still close the descriptor before temporary-file cleanup.
            try:
                stream = os.fdopen(fd, "wb")
            except Exception:
                os.close(fd)
                raise
            with stream:
                self._reject_reparse_point(destination.parent)
                self._reject_reparse_point(Path(temp_name))
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            self._reject_reparse_point(destination.parent)
            self._reject_reparse_point(destination)
            os.replace(temp_name, destination)
        except Exception:
            try:
                self._reject_reparse_point(destination.parent)
                self._reject_reparse_point(Path(temp_name))
                os.unlink(temp_name)
            except (OSError, ChatHistoryError):
                pass
            raise

    def backup_source(self, source_json: str) -> Path:
        raw = source_json.encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = self.backup_dir / f"chat-state-{stamp}-{digest[:12]}.json"
        manifest = {
            "sha256": digest,
            "size_bytes": len(raw),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_key": "ivan-ai.chat-state.v1",
            "schema_version": SCHEMA_VERSION,
        }
        self._atomic_write(path, raw)
        self._atomic_write(path.with_suffix(".json.manifest"),
                           canonical_json(manifest).encode("utf-8"))
        self._reject_reparse_point(self.backup_dir)
        self._reject_reparse_point(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ChatHistoryError("Проверка резервной копии не пройдена.")
        return path

    def import_json(self, source_json: str) -> dict[str, Any]:
        # Preserve source bytes before parsing or touching the database.
        backup = self.backup_source(source_json)
        try:
            parsed = json.loads(source_json)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ChatHistoryError("Исходная история содержит некорректный JSON.") from exc
        normalized = normalize_state(parsed)
        digest = state_sha256(normalized)
        source_digest = hashlib.sha256(source_json.encode("utf-8")).hexdigest()
        with self._session() as db:
            # Acquire the write reservation before checking import markers.
            # Concurrent first-start processes must serialize here; otherwise
            # both could observe an empty database before either writes.
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT value FROM metadata WHERE key='source_sha256'").fetchone()
            if existing and existing["value"] == source_digest:
                return {"status": "already_imported", "backup": str(backup), "sha256": digest}
            if existing:
                raise ChatHistoryError("Обнаружен конфликт источника истории; база не изменена.")
            # A database with saved state but no source marker is not a blank
            # migration target. Never replace it with a browser snapshot.
            has_saved_state = db.execute(
                "SELECT 1 FROM metadata WHERE key='state_sha256'"
            ).fetchone()
            has_rows = db.execute(
                "SELECT EXISTS(SELECT 1 FROM chats) OR EXISTS(SELECT 1 FROM app_state)"
            ).fetchone()[0]
            if has_saved_state or has_rows:
                raise ChatHistoryError(
                    "База истории уже содержит данные без отметки импорта; "
                    "автоматическая перезапись запрещена."
                )
            restored_digest = self._write_state(db, normalized)
            if restored_digest != digest or state_sha256(self._read_state(db)) != digest:
                raise ChatHistoryError("Проверка импортированной истории не пройдена.")
            db.execute("INSERT INTO metadata(key,value) VALUES('source_sha256',?)", (source_digest,))
            db.execute("INSERT INTO metadata(key,value) VALUES('imported_chat_count',?)",
                       (str(len(normalized["chats"])),))
            db.execute("INSERT INTO metadata(key,value) VALUES('imported_message_count',?)",
                       (str(sum(len(c["messages"]) for c in normalized["chats"])),))
        return {"status": "imported", "backup": str(backup), "sha256": digest}

    def export_json(self) -> str:
        return canonical_json(self.load_state())

    def _backup_database_before_restore(self) -> Path | None:
        if not self.database_path.exists():
            return None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        destination = self.backup_dir / f"ivan-history-before-restore-{stamp}.sqlite3"
        self._reject_reparse_point(self.backup_dir)
        self._reject_reparse_point(destination)
        source = self._connect()
        target = None
        operation_error = None
        try:
            self._reject_reparse_point(self.backup_dir)
            self._reject_reparse_point(destination)
            target = sqlite3.connect(destination)
            target.execute("PRAGMA synchronous = FULL")
            source.backup(target)
            target.commit()
            check = [row[0] for row in target.execute("PRAGMA integrity_check")]
            if check != ["ok"]:
                raise ChatHistoryError("Резервная копия базы перед восстановлением повреждена.")
        except BaseException as exc:
            operation_error = exc

        # Close both handles even if the first close fails. A snapshot is not
        # accepted as complete until both closes have succeeded.
        cleanup_errors: list[BaseException] = []
        if target is not None:
            try:
                target.close()
            except BaseException as exc:
                cleanup_errors.append(exc)
        try:
            source.close()
        except BaseException as exc:
            cleanup_errors.append(exc)

        primary_error = operation_error
        if primary_error is None and cleanup_errors:
            primary_error = cleanup_errors.pop(0)

        if primary_error is not None:
            for cleanup_error in cleanup_errors:
                primary_error.add_note(
                    f"SQLite snapshot cleanup also failed: {cleanup_error!r}"
                )
            try:
                self._reject_reparse_point(self.backup_dir)
                self._reject_reparse_point(destination)
                destination.unlink(missing_ok=True)
            except BaseException as cleanup_error:
                primary_error.add_note(
                    f"SQLite partial snapshot removal also failed: {cleanup_error!r}"
                )
            raise primary_error.with_traceback(primary_error.__traceback__)

        return destination

    def restore_json(self, backup_path: str | Path) -> str:
        raw_path = Path(backup_path)
        self._reject_reparse_point(raw_path)
        path = Path(os.path.abspath(os.fspath(raw_path)))
        managed_backup_dir = Path(os.path.abspath(os.fspath(self.backup_dir)))
        if path.parent != managed_backup_dir:
            raise ChatHistoryError(
                "Файл резервной копии должен находиться непосредственно в каталоге резервных копий."
            )
        manifest_path = path.with_suffix(".json.manifest")
        self._reject_reparse_point(self.backup_dir)
        self._reject_reparse_point(path)
        self._reject_reparse_point(manifest_path)
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise ChatHistoryError("Не удалось прочитать файл резервной копии.") from exc
        self._reject_reparse_point(self.backup_dir)
        self._reject_reparse_point(path)
        self._reject_reparse_point(manifest_path)
        if not manifest_path.is_file():
            raise ChatHistoryError("Манифест резервной копии отсутствует.")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ChatHistoryError("Манифест резервной копии повреждён.") from exc
        if not isinstance(manifest, dict):
            raise ChatHistoryError("Манифест резервной копии имеет неверный формат.")
        expected_hash = manifest.get("sha256")
        if (
            manifest.get("source_key") != "ivan-ai.chat-state.v1"
            or type(manifest.get("schema_version")) is not int
            or manifest.get("schema_version") != SCHEMA_VERSION
            or type(manifest.get("size_bytes")) is not int
            or manifest.get("size_bytes") != len(raw)
        ):
            raise ChatHistoryError("Метаданные резервной копии не совпадают.")
        if (
            not isinstance(expected_hash, str)
            or len(expected_hash) != 64
            or any(char not in "0123456789abcdef" for char in expected_hash)
            or hashlib.sha256(raw).hexdigest() != expected_hash
        ):
            raise ChatHistoryError("Хеш резервной копии не совпадает.")
        try:
            parsed = normalize_state(json.loads(raw.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ChatHistoryError("Файл резервной копии содержит некорректные данные.") from exc
        self._backup_database_before_restore()
        return self.save_state(parsed)

    def integrity_check(self) -> dict[str, Any]:
        with self._session() as db:
            integrity = [row[0] for row in db.execute("PRAGMA integrity_check")]
            foreign_keys = [tuple(row) for row in db.execute("PRAGMA foreign_key_check")]
            return {"integrity": integrity, "foreign_key_violations": foreign_keys}
