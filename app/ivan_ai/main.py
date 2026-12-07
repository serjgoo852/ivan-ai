"""Minimal desktop host and secure bridge for Ivan AI."""
from pathlib import Path
from dataclasses import asdict
import json
import os
import re
import sys
import threading

from .hardware import detect_hardware
from .data_paths import get_managed_data_root, reject_reparse_point
from .chat_history import ChatHistoryError, ChatHistoryStore
from .localization import get_ui_locale, set_ui_locale
from .voice_settings import get_voice_settings, set_voice_settings
from .model_manager import ModelManager
from .model_manifest import MODEL_CANDIDATES
from .russian_orthography import RussianOrthographyChecker, RussianOrthographyError, RUSSIAN_PROOFREADING_POLICY

from .providers import (
    ChatProviderError,
    UnconfiguredSpeechProvider,
    LocalLlamaServerProvider,
    OpenAICompatibleChatProvider,
)

APP_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
UI_FILE = APP_ROOT / "ui" / "index.html"


LOCAL_RUNTIME_ENV = "IVAN_AI_LOCAL_RUNTIME"
LOCAL_MODEL_ENV = "IVAN_AI_LOCAL_MODEL"
LOCAL_MODEL_SHA256_ENV = "IVAN_AI_LOCAL_MODEL_SHA256"
LOCAL_CONTEXT_SIZE_ENV = "IVAN_AI_LOCAL_CONTEXT_SIZE"
LOCAL_MAX_OUTPUT_TOKENS_ENV = "IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS"
DIAGNOSTICS_ENV = "IVAN_AI_DIAGNOSTICS_FILE"
DATA_ROOT_ENV = "IVAN_AI_DATA_ROOT"


_LATIN_SCRIPT_LANGUAGES = {
    "Afrikaans", "Albanian", "Azerbaijani", "Basque", "Bosnian", "Catalan",
    "Croatian", "Czech", "Danish", "Dutch", "English", "Estonian", "Finnish",
    "French", "German", "Hungarian", "Indonesian", "Irish", "Italian", "Latvian",
    "Lithuanian", "Malay", "Maltese", "Norwegian Bokmal", "Polish", "Portuguese",
    "Romanian", "Slovak", "Slovenian", "Spanish", "Swedish", "Turkish", "Vietnamese",
    "Welsh",
}

_RUSSIAN_LATIN_TRANSLITERATION = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ё": "yo", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
}


def _transliterate_russian_proper_name(value: str) -> str:
    """Provide a stable Latin spelling for Russian names in Latin-script replies."""
    result = []
    for character in str(value):
        lower = character.casefold()
        replacement = _RUSSIAN_LATIN_TRANSLITERATION.get(lower)
        if replacement is None:
            result.append(character)
        elif character.isupper() and replacement:
            result.append(replacement[0].upper() + replacement[1:])
        else:
            result.append(replacement)
    return "".join(result)


_LANGUAGE_NAMES = {
    "af": "Afrikaans", "am": "Amharic", "an": "Aragonese", "ar": "Arabic",
    "az": "Azerbaijani", "be": "Belarusian", "bg": "Bulgarian", "bn": "Bengali",
    "br": "Breton", "bs": "Bosnian", "ca": "Catalan", "cs": "Czech",
    "cy": "Welsh", "da": "Danish", "de": "German", "el": "Greek",
    "en": "English", "eo": "Esperanto", "es": "Spanish", "et": "Estonian",
    "eu": "Basque", "fa": "Persian", "fi": "Finnish", "fo": "Faroese",
    "fr": "French", "ga": "Irish", "gd": "Scottish Gaelic", "gl": "Galician",
    "gu": "Gujarati", "he": "Hebrew", "hi": "Hindi", "hr": "Croatian",
    "ht": "Haitian Creole", "hu": "Hungarian", "hy": "Armenian", "id": "Indonesian",
    "is": "Icelandic", "it": "Italian", "ja": "Japanese", "jv": "Javanese",
    "ka": "Georgian", "kk": "Kazakh", "km": "Khmer", "kn": "Kannada",
    "ko": "Korean", "la": "Latin", "lb": "Luxembourgish", "lo": "Lao",
    "lt": "Lithuanian", "lv": "Latvian", "mg": "Malagasy", "mi": "Maori",
    "mk": "Macedonian", "ml": "Malayalam", "mn": "Mongolian", "mr": "Marathi",
    "ms": "Malay", "mt": "Maltese", "nb": "Norwegian Bokmal", "ne": "Nepali",
    "nl": "Dutch", "nn": "Norwegian Nynorsk", "no": "Norwegian", "oc": "Occitan",
    "or": "Odia", "pa": "Punjabi", "pl": "Polish", "ps": "Pashto",
    "pt": "Portuguese", "qu": "Quechua", "ro": "Romanian", "ru": "Russian",
    "rw": "Kinyarwanda", "se": "Northern Sami", "si": "Sinhala", "sk": "Slovak",
    "sl": "Slovenian", "sq": "Albanian", "sr": "Serbian", "sv": "Swedish",
    "sw": "Swahili", "ta": "Tamil", "te": "Telugu", "th": "Thai",
    "tl": "Tagalog", "tr": "Turkish", "ug": "Uyghur", "uk": "Ukrainian",
    "ur": "Urdu", "vi": "Vietnamese", "vo": "Volapuk", "wa": "Walloon",
    "xh": "Xhosa", "zh": "Chinese", "zu": "Zulu",
}

try:
    import langid
    _LANGUAGE_IDENTIFIER = langid.langid.LanguageIdentifier.from_modelstring(
        langid.langid.model, norm_probs=True
    )
except (ImportError, AttributeError, ValueError):
    _LANGUAGE_IDENTIFIER = None


def _detect_language_code(message: str) -> str | None:
    """Detect the language of a sufficiently informative latest user message."""
    text = str(message or "")
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return None

    # Resolve Cyrillic script before statistical classification, including
    # short replies such as "Да" and "Нет"; do not inherit an older language.
    cyrillic_letters = [
        char for char in letters
        if "\u0400" <= char <= "\u04ff"
    ]
    if cyrillic_letters and len(cyrillic_letters) >= max(1, len(letters) // 3):
        cyrillic_text = "".join(cyrillic_letters).casefold()
        if any(char in cyrillic_text for char in "іїєґ"):
            return "uk"
        if any(char in cyrillic_text for char in "ѓќѕ"):
            return "mk"
        if any(char in cyrillic_text for char in "ђћџ"):
            return "sr"
        if "ў" in cyrillic_text:
            return "be"
        return "ru"

    if len(letters) < 4:
        return None

    # Statistical classification is unreliable for very short phrases
    # (for example, "Hello again" can be mistaken for another Latin language).
    # Let the deterministic word-profile fallback handle short messages.
    if _LANGUAGE_IDENTIFIER is not None and len(letters) >= 12:
        try:
            language, confidence = _LANGUAGE_IDENTIFIER.classify(text)
            if confidence >= 0.50:
                return language
        except (ValueError, TypeError):
            pass

    # A small deterministic fallback keeps Basic Checks and offline builds
    # useful when the optional statistical classifier is not installed.
    tokens = set(re.findall(r"[^\W\d_]+", text.casefold(), flags=re.UNICODE))
    latin_markers = {
        "en": {"hello", "again", "what", "is", "the", "and", "you", "we", "today", "please", "answer", "good", "morning", "how", "are", "do", "for", "trip", "city", "date", "did", "choose"},
        "de": {"guten", "morgen", "wie", "geht", "dir", "heute", "ich", "möchte", "reise", "und", "das", "der", "die", "ist", "wir", "über", "unsere", "sprechen"},
        "fr": {"bonjour", "comment", "allez", "vous", "aujourd", "hui", "je", "voudrais", "parler", "notre", "voyage", "merci", "est", "une", "et", "la", "le", "les"},
        "es": {"buenos", "días", "como", "cómo", "estás", "hoy", "quiero", "viaje", "nuestro", "que", "qué", "para", "gracias", "ciudad", "fecha", "elegido"},
        "it": {"buongiorno", "come", "stai", "oggi", "vorrei", "viaggio", "grazie", "che", "per", "il", "nostro", "parlare"},
        "pl": {"dzień", "dobry", "jak", "dzisiaj", "masz", "chciałbym", "porozmawiać", "naszej", "podróży", "jest", "nasz"},
        "pt": {"bom", "dia", "como", "você", "hoje", "quero", "viagem", "nosso", "obrigado", "para", "com"},
    }
    scores = {
        language: len(tokens.intersection(markers))
        for language, markers in latin_markers.items()
    }
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    if ranked and ranked[0][1] >= 2 and (
        len(ranked) == 1 or ranked[0][1] > ranked[1][1]
    ):
        return ranked[0][0]

    # Script-based fallback keeps non-Latin languages usable if the classifier
    # cannot be imported in a constrained or diagnostic environment.
    scripts = (
        ("ar", lambda c: "\u0600" <= c <= "\u06ff"),
        ("he", lambda c: "\u0590" <= c <= "\u05ff"),
        ("hi", lambda c: "\u0900" <= c <= "\u097f"),
        ("th", lambda c: "\u0e00" <= c <= "\u0e7f"),
        ("ja", lambda c: "\u3040" <= c <= "\u30ff"),
        ("ko", lambda c: "\uac00" <= c <= "\ud7af"),
        ("zh", lambda c: "\u4e00" <= c <= "\u9fff"),
        ("ru", lambda c: "\u0400" <= c <= "\u04ff"),
        ("el", lambda c: "\u0370" <= c <= "\u03ff"),
    )
    counts = [(code, sum(1 for char in letters if predicate(char))) for code, predicate in scripts]
    script, count = max(counts, key=lambda item: item[1])
    if count >= max(2, len(letters) // 3):
        return script
    return None


def _language_instruction_for_message(
    message: str,
    *,
    fallback_instruction: str | None = None,
) -> str:
    """Choose a reply language from the latest message, not accumulated history."""
    normalized = str(message or "").casefold()
    explicit_targets = (
        (r"(?:по[-\s]?английск\w*|на английск\w*|in english|to english|into english|answer in english|write in english|respond in english)", "Answer in English."),
        (r"(?:по[-\s]?русск\w*|на русском\w*|in russian|to russian|into russian|answer in russian|write in russian|respond in russian)", "Отвечай по-русски."),
        (r"(?:in french|into french|en français|auf französisch|по[-\s]?французск\w*)", "Reply in French."),
        (r"(?:in german|into german|auf deutsch|по[-\s]?немецк\w*)", "Reply in German."),
        (r"(?:in spanish|into spanish|en español|по[-\s]?испанск\w*)", "Reply in Spanish."),
        (r"(?:in italian|into italian|in italiano|по[-\s]?итальянск\w*)", "Reply in Italian."),
        (r"(?:in portuguese|into portuguese|em português|по[-\s]?португальск\w*)", "Reply in Portuguese."),
        (r"(?:in dutch|into dutch|in het nederlands)", "Reply in Dutch."),
        (r"(?:in polish|into polish|po polsku|по[-\s]?польск\w*)", "Reply in Polish."),
        (r"(?:in ukrainian|into ukrainian|українською|по[-\s]?украинск\w*)", "Reply in Ukrainian."),
        (r"(?:in arabic|into arabic|بالعربية)", "Reply in Arabic."),
        (r"(?:in chinese|into chinese|中文)", "Reply in Chinese."),
        (r"(?:in japanese|into japanese|日本語)", "Reply in Japanese."),
        (r"(?:in korean|into korean|한국어)", "Reply in Korean."),
    ) + tuple(
        (rf"\b(?:in|into)\s+{re.escape(name.casefold())}\b", f"Reply in {name}.")
        for code, name in _LANGUAGE_NAMES.items()
        if code not in {"en", "ru"}
    )
    matches = [
        (match.start(), instruction)
        for expression, instruction in explicit_targets
        for match in re.finditer(expression, normalized)
    ]
    if matches:
        return max(matches, key=lambda item: item[0])[1]

    language = _detect_language_code(message)
    if language == "ru":
        return "Отвечай по-русски."
    if language == "en":
        return "Answer in English."
    if language in _LANGUAGE_NAMES:
        return f"Reply in {_LANGUAGE_NAMES[language]}."
    return fallback_instruction or "Reply in the language of the user's latest message."


def _response_style_guidance(language_instruction: str) -> str:
    """Encourage complete, proportionate answers without requesting hidden chain-of-thought."""
    if language_instruction.startswith("Отвечай по-русски."):
        return (
            " Отвечай содержательно и по делу: дай прямой ответ и, когда это полезно, "
            "кратко объясни ключевые причины или шаги. Не ограничивайся односложным ответом, "
            "если вопрос требует пояснения, но и не растягивай ответ без необходимости. "
            "Лёгкий юмор допустим, когда он уместен; не вставляй его насильно. "
            "Если данных недостаточно или ты не уверен, скажи об этом прямо."
        )
    return (
        " Give a complete, well-reasoned answer: answer directly and briefly explain the "
        "key reasons or steps when useful. Do not reduce a question that needs explanation "
        "to a one-word reply, but avoid unnecessary length. Use light humor only when it "
        "fits naturally. Be clear when information is missing or uncertain."
    )


def _write_diagnostic(message: str) -> None:
    """Write opt-in, secret-free diagnostics for CI or explicit troubleshooting."""
    path = os.environ.get(DIAGNOSTICS_ENV, "").strip()
    if not path:
        return
    try:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as stream:
            stream.write(message.rstrip() + "\n")
    except OSError:
        pass


def _managed_asset_path(value: str, app_root: Path) -> Path:
    candidate = Path(value).expanduser()
    return candidate if candidate.is_absolute() else app_root / candidate


def create_chat_provider(environ=None, data_root: Path | None = None, bundle_root: Path | None = None):
    """Select an explicitly configured local provider; otherwise preserve the existing adapter.

    A partial local configuration is an error. Once local mode is requested,
    startup/chat errors are surfaced and never trigger a remote/cloud fallback.
    """
    source = os.environ if environ is None else environ
    local_values = {
        LOCAL_RUNTIME_ENV: source.get(LOCAL_RUNTIME_ENV, "").strip(),
        LOCAL_MODEL_ENV: source.get(LOCAL_MODEL_ENV, "").strip(),
        LOCAL_MODEL_SHA256_ENV: source.get(LOCAL_MODEL_SHA256_ENV, "").strip(),
    }
    local_context_requested = bool(source.get(LOCAL_CONTEXT_SIZE_ENV, "").strip())
    if not any(local_values.values()) and not local_context_requested:
        try:
            managed_root = (
                Path(data_root) if data_root is not None
                else Path(source[DATA_ROOT_ENV]).expanduser() if source.get(DATA_ROOT_ENV, "").strip()
                else get_managed_data_root()
            )
            reject_reparse_point(managed_root)
        except (OSError, TypeError, ValueError):
            raise ChatProviderError(
                "Путь к каталогу пользовательских данных небезопасен."
            ) from None
        selection_file = managed_root / "selected-model.json"
        try:
            reject_reparse_point(selection_file)
        except (OSError, TypeError, ValueError):
            raise ChatProviderError(
                "Файл выбора локальной модели должен находиться в защищённом каталоге."
            ) from None
        runtime_root = Path(bundle_root) if bundle_root is not None else APP_ROOT
        runtime = runtime_root / "_internal" / "local-model" / "llama-server.exe"
        if not runtime.is_file():
            runtime = runtime_root / "local-model" / "llama-server.exe"
        if selection_file.exists():
            try:
                import json
                selection = json.loads(selection_file.read_text(encoding="utf-8"))
                model_id = selection.get("model_id")
                spec = MODEL_CANDIDATES.get(model_id)
            except (OSError, ValueError, AttributeError):
                raise ChatProviderError(
                    "Сохранённый выбор локальной модели повреждён. Откройте управление моделями и выберите модель заново."
                ) from None
            if spec is None:
                raise ChatProviderError(
                    "Сохранённая локальная модель неизвестна. Выберите модель заново."
                )
            if not runtime.is_file():
                raise ChatProviderError(
                    "В комплекте приложения не найден локальный движок llama-server."
                )
            model_path = managed_root / spec.filename
            if not model_path.is_file():
                raise ChatProviderError(
                    "Выбранная локальная модель не найдена. Откройте управление моделями и загрузите её заново."
                )
            try:
                return LocalLlamaServerProvider(
                    runtime_exe=runtime,
                    model_path=model_path,
                    managed_root=managed_root,
                    model_sha256=spec.sha256,
                    chat_template_family=spec.chat_template_family,
                    runtime_root=runtime.parent,
                    context_size=int(source.get(LOCAL_CONTEXT_SIZE_ENV, str(spec.recommended_context_size))),
                    max_output_tokens=(
                        int(source[LOCAL_MAX_OUTPUT_TOKENS_ENV])
                        if source.get(LOCAL_MAX_OUTPUT_TOKENS_ENV, "").strip()
                        else None
                    ),
                )
            except (OSError, TypeError, ValueError):
                raise ChatProviderError(
                    "Параметры локальной модели некорректны. Проверьте пути, SHA-256, размер контекста и лимит вывода."
                ) from None
        return OpenAICompatibleChatProvider(environ=source)
    if not all(local_values.values()):
        raise ChatProviderError(
            "Для локальной модели задайте runtime, model и SHA-256 полностью."
        )
    try:
        managed_root = (
            Path(data_root) if data_root is not None
            else Path(source[DATA_ROOT_ENV]).expanduser() if source.get(DATA_ROOT_ENV, "").strip()
            else get_managed_data_root()
        )
        reject_reparse_point(managed_root)
        managed_root.mkdir(parents=True, exist_ok=True)
        reject_reparse_point(managed_root)
        runtime_root = (
            Path(bundle_root) if bundle_root is not None
            else Path(data_root) if data_root is not None
            else APP_ROOT
        ).resolve()
        context_size = int(source.get(LOCAL_CONTEXT_SIZE_ENV, "2048"))
        model_filename = Path(local_values[LOCAL_MODEL_ENV]).name
        model_hash = local_values[LOCAL_MODEL_SHA256_ENV].lower()
        chat_template_family = next(
            (
                spec.chat_template_family
                for spec in MODEL_CANDIDATES.values()
                if spec.filename == model_filename and spec.sha256 == model_hash
            ),
            "generic",
        )
        return LocalLlamaServerProvider(
            runtime_exe=_managed_asset_path(local_values[LOCAL_RUNTIME_ENV], runtime_root),
            model_path=_managed_asset_path(local_values[LOCAL_MODEL_ENV], managed_root),
            managed_root=managed_root,
            model_sha256=local_values[LOCAL_MODEL_SHA256_ENV],
            chat_template_family=chat_template_family,
            runtime_root=runtime_root,
            context_size=context_size,
            max_output_tokens=(
                int(source[LOCAL_MAX_OUTPUT_TOKENS_ENV])
                if source.get(LOCAL_MAX_OUTPUT_TOKENS_ENV, "").strip()
                else None
            ),
        )
    except (OSError, TypeError, ValueError):
        raise ChatProviderError(
            "Параметры локальной модели некорректны. Проверьте пути, SHA-256 и размер контекста."
        ) from None


class IvanBridge:
    def __init__(self, chat_provider=None, model_manager=None, speech_provider=None, system_prompt=None, chat_history_store=None, orthography_checker=None):
        # Retire stale model selections/files before create_chat_provider reads persisted state.
        self.model_manager = model_manager if model_manager is not None else ModelManager()
        self.chat_provider = (
            chat_provider if chat_provider is not None else create_chat_provider()
        )
        self._custom_system_prompt = system_prompt.strip() if isinstance(system_prompt, str) and system_prompt.strip() else None
        self._orthography_checker = orthography_checker
        # Kept as a readable default-policy description; the effective prompt is
        # selected per user turn by _system_prompt_for_message().
        self.system_prompt = self._custom_system_prompt or (
            "Отвечай на языке последнего сообщения пользователя, "
            "если пользователь явно не попросил другой язык. "
            "Отвечай содержательно, логично и по делу; поясняй ключевые причины, "
            "но не растягивай ответ. Лёгкий юмор допустим, когда уместен."
        )
        self.speech_provider = (
            speech_provider if speech_provider is not None
            else UnconfiguredSpeechProvider("unconfigured-tts", "Синтез речи")
        )
        self._close_lock = threading.Lock()
        self._closed = False
        # Lazily opened so existing startup paths remain unchanged until the UI opts in.
        self._chat_history_store = chat_history_store
        self._chat_history_lock = threading.RLock()

    def _history_store(self) -> ChatHistoryStore:
        if self._chat_history_store is None:
            self._chat_history_store = ChatHistoryStore(get_managed_data_root())
        return self._chat_history_store

    def load_chat_state(self) -> dict[str, object]:
        """Load persisted chat state; return a safe error instead of empty history."""
        try:
            with self._chat_history_lock:
                return {"ok": True, "state": self._history_store().load_state()}
        except (ChatHistoryError, OSError, RuntimeError) as exc:
            _write_diagnostic(f"Chat history load failed: {type(exc).__name__}.")
            return {"ok": False, "error": "Не удалось прочитать сохранённую историю."}

    def initialize_chat_state_json(self, source_json: str) -> dict[str, object]:
        """Import the untouched browser snapshot only when SQLite has no saved state."""
        try:
            if not isinstance(source_json, str):
                raise ChatHistoryError("Исходная история должна быть JSON-строкой.")
            with self._chat_history_lock:
                result = self._history_store().initialize_from_json(source_json)
            return {"ok": True, **result}
        except (ChatHistoryError, OSError, TypeError, ValueError, RuntimeError) as exc:
            _write_diagnostic(f"Chat history initialization failed: {type(exc).__name__}.")
            return {"ok": False, "error": "Не удалось безопасно загрузить историю. Исходные данные не изменены."}

    def save_chat_state(self, state: object) -> dict[str, object]:
        """Persist a complete validated state; UI cannot choose database paths or SQL."""
        try:
            if not isinstance(state, dict):
                raise ChatHistoryError("Состояние истории должно быть объектом.")
            with self._chat_history_lock:
                digest = self._history_store().save_state(state)
            return {"ok": True, "sha256": digest}
        except (ChatHistoryError, OSError, TypeError, ValueError, RuntimeError) as exc:
            _write_diagnostic(f"Chat history save failed: {type(exc).__name__}.")
            return {"ok": False, "error": "Не удалось сохранить историю. Исходные данные не удалены."}

    def import_chat_state_json(self, source_json: str) -> dict[str, object]:
        """Import the browser snapshot once, preserving its exact source backup."""
        try:
            if not isinstance(source_json, str):
                raise ChatHistoryError("Исходная история должна быть JSON-строкой.")
            with self._chat_history_lock:
                result = self._history_store().import_json(source_json)
            return {"ok": True, **result}
        except (ChatHistoryError, OSError, TypeError, ValueError, RuntimeError) as exc:
            _write_diagnostic(f"Chat history import failed: {type(exc).__name__}.")
            return {"ok": False, "error": "Не удалось безопасно перенести историю. Исходная история сохранена."}

    def export_chat_backup(self) -> dict[str, object]:
        """Create a verified JSON backup in the managed backup directory."""
        try:
            with self._chat_history_lock:
                store = self._history_store()
                path = store.backup_source(store.export_json())
            return {"ok": True, "filename": path.name}
        except (ChatHistoryError, OSError, RuntimeError) as exc:
            _write_diagnostic(f"Chat history backup failed: {type(exc).__name__}.")
            return {"ok": False, "error": "Не удалось создать резервную копию истории."}

    def restore_chat_backup(self, filename: str) -> dict[str, object]:
        """Restore only a named backup inside the managed backup directory."""
        try:
            if (not isinstance(filename, str) or not filename or Path(filename).name != filename
                    or "/" in filename or "\\" in filename):
                raise ChatHistoryError("Недопустимое имя резервной копии.")
            with self._chat_history_lock:
                store = self._history_store()
                # Keep the lexical managed path: resolve() can hide a symlinked
                # ancestor and can also change the path spelling on Windows.
                store._reject_reparse_point(store.backup_dir)
                candidate = store.backup_dir / filename
                store._reject_reparse_point(candidate)
                if not candidate.is_file():
                    raise ChatHistoryError("Файл резервной копии не найден.")
                manifest_candidate = candidate.with_suffix(".json.manifest")
                store._reject_reparse_point(manifest_candidate)
                if not manifest_candidate.is_file():
                    raise ChatHistoryError("Манифест резервной копии не найден.")
                digest = store.restore_json(candidate)
            return {"ok": True, "sha256": digest}
        except (ChatHistoryError, OSError, TypeError, ValueError, RuntimeError) as exc:
            _write_diagnostic(f"Chat history restore failed: {type(exc).__name__}.")
            return {"ok": False, "error": "Не удалось восстановить историю из резервной копии."}

    @staticmethod
    def _is_context_update_request(message: str) -> bool:
        normalized = str(message or "").casefold()
        return bool(re.search(
            r"\b(?:измени|изменить|обнови|обновить|замени|заменить|исправь|исправить|"
            r"исправлен\w*|перенеси|перенести)\b|\bвместо\b|"
            r"\b(?:update|updated|change|changed|replace|replaced|correct|correction|instead)\b|"
            r"\bnew\s+(?:date|value|version|address|budget)\b",
            normalized,
        ))

    @staticmethod
    def _is_memory_save_request(message: str) -> bool:
        """Recognize explicit requests to retain user-provided facts across turns."""
        normalized = str(message or "").casefold()
        return bool(re.search(
            r"\b(?:запомни|запомнить|remember|memorize|save)\b",
            normalized,
        ))

    @staticmethod
    def _authoritative_fact_reminder(system_prompt: str) -> str:
        """Repeat verified user facts beside the latest turn for small local models."""
        import re

        facts = []
        city_match = re.search(
            r"(?:current trip city|город поездки):\s*([^;.]+)",
            system_prompt,
            re.IGNORECASE,
        )
        date_match = re.search(
            r"(?:Authoritative corrected date value|Актуальное исправленное значение даты):\s*([^.]+)",
            system_prompt,
            re.IGNORECASE,
        )
        budget_match = re.search(
            r"(?:current trip budget|бюджет поездки):\s*([^;.]+)",
            system_prompt,
            re.IGNORECASE,
        )
        russian = system_prompt.startswith("Отвечай по-русски.")
        if city_match:
            facts.append(("город", city_match.group(1).strip()) if russian
                         else ("city", city_match.group(1).strip()))
        if date_match:
            facts.append(("дата", date_match.group(1).strip()) if russian
                         else ("date", date_match.group(1).strip()))
        if budget_match:
            facts.append(("бюджет", budget_match.group(1).strip()) if russian
                         else ("budget", budget_match.group(1).strip()))
        if not facts:
            return ""
        rendered = "; ".join(f"{label}: {value}" for label, value in facts)
        if russian:
            return (
                "\n\n[Проверенные факты поездки: " + rendered
                + ". Используй именно эти значения. Не заменяй их догадками.]"
            )
        return (
            "\n\n[Authoritative trip facts: " + rendered
            + ". These are semantic facts, not wording instructions; render them naturally in the requested reply language.]"
        )

    def _system_prompt_for_message(
        self,
        message: str,
        *,
        prior_correction: bool = False,
        prior_correction_message: str | None = None,
        prior_correction_messages: list[str] | None = None,
        prior_user_messages: list[str] | None = None,
        fallback_language_instruction: str | None = None,
    ) -> str:
        """Keep the latest factual correction authoritative across later turns."""
        if self._custom_system_prompt:
            return self._custom_system_prompt

        instruction = _language_instruction_for_message(
            message, fallback_instruction=fallback_language_instruction
        )
        current_is_correction = self._is_context_update_request(message)
        current_is_memory_request = self._is_memory_save_request(message)
        if not prior_correction and not current_is_correction and not current_is_memory_request:
            # Keep ordinary turns free of chronology overhead, but define answer quality and length.
            return instruction + _response_style_guidance(instruction)

        correction_messages = [
            str(item).strip()
            for item in (prior_correction_messages or [])
            if str(item).strip()
        ]
        if not correction_messages and prior_correction_message:
            correction_messages = [str(prior_correction_message).strip()]
        if (current_is_correction or current_is_memory_request) and (
            not correction_messages or correction_messages[-1] != str(message).strip()
        ):
            correction_messages.append(str(message).strip())
        correction_text = correction_messages[-1] if correction_messages else ""

        # Build a compact fact record from explicit USER statements only. Assistant
        # paraphrases are intentionally excluded: they may repeat an earlier mistake
        # and must never become the source of truth for a remembered fact.
        fact_messages = [
            str(item).strip() for item in (prior_user_messages or [])
            if str(item).strip()
        ]
        if current_is_memory_request or current_is_correction:
            # The current turn is not included in prior_user_messages. Include it
            # explicitly so a just-issued correction supersedes the old fact now,
            # not only on the following turn.
            fact_messages.append(str(message).strip())
        current_city = ""
        current_budget = ""
        invalid_city_terms = {
            "и", "на", "по", "после", "дата", "дату", "даты", "бюджет",
            "город", "города", "мы", "выбрали", "какую", "какой", "не",
            "меняй", "прежние", "прежним", "остался", "and", "date",
            "budget", "we", "the", "city", "trip",
        }
        # Extract a city only from an explicit declaration. Keep keyword matching
        # case-insensitive, but keep bare-value matching case-sensitive so questions
        # such as "Какой город и на какую дату..." cannot become a city named "и на".
        # Lowercase values are accepted only after an explicit delimiter.
        city_patterns = (
            re.compile(
                r"(?i:\bгород(?:\s+поездки)?)\s*[:=—-]\s*"
                r"([А-ЯЁа-яёA-Za-z-]+(?:\s+[А-ЯЁа-яёA-Za-z-]+)?)"
            ),
            re.compile(
                r"(?i:\bгород(?:\s+поездки)?)\s+"
                r"([А-ЯЁ][А-ЯЁа-яё-]*(?:\s+[А-ЯЁ][А-ЯЁа-яё-]*)?)"
            ),
            re.compile(
                r"(?i:\b(?:trip\s+)?city)\s*(?:[:=—-]\s*|\s+is\s+)"
                r"([A-Za-z][A-Za-z-]*(?:\s+[A-Za-z][A-Za-z-]*)?)"
            ),
            re.compile(
                r"(?i:\bпоездки)\s*[:=—-]\s*"
                r"([А-ЯЁа-яёA-Za-z-]+(?:\s+[А-ЯЁа-яёA-Za-z-]+)?)"
            ),
            re.compile(
                r"(?i:\btrip)\s*[:=—-]\s*"
                r"([A-Za-z][A-Za-z-]*(?:\s+[A-Za-z][A-Za-z-]*)?)"
            ),
        )
        budget_pattern = re.compile(
            r"(?:\bбюджет(?:\s+поездки)?|\bbudget)"
            r"\s*(?:(?:составляет|равен|—|:|=|на|to|is)\s*)?"
            r"(\d[\d\s.,]*\s*(?:руб(?:лей|ля)?|руб\.?|₽|rub(?:les?)?|usd|eur|[$€])?)",
            re.IGNORECASE,
        )
        for fact_message in fact_messages:
            for pattern in city_patterns:
                city_match = pattern.search(fact_message)
                if city_match:
                    candidate_city = city_match.group(1).strip(" .,:;")
                    candidate_words = {
                        word.casefold()
                        for word in re.findall(r"[А-ЯЁа-яёA-Za-z-]+", candidate_city)
                    }
                    # A correction often mentions "город и бюджет" or asks
                    # "какой город и на какую дату". Never let those fragments
                    # overwrite an earlier explicitly declared city.
                    if candidate_words and not candidate_words.intersection(invalid_city_terms):
                        current_city = candidate_city
                        break
            budget_match = budget_pattern.search(fact_message)
            if budget_match:
                current_budget = budget_match.group(1).strip(" .,:;")


        # In a long conversation the model can follow the old language even
        # when the latest turn is clearly written in another one. Once a
        # correction must be preserved, make the latest-turn language exclusive
        # for every detected language, not only when the user explicitly names it.
        if instruction != "Отвечай по-русски.":
            language_name = (
                "English" if instruction == "Answer in English."
                else instruction.removeprefix("Reply in ").removesuffix(".")
            )
            instruction = (
                f"Reply exclusively in {language_name} for this turn. "
                f"The latest user message is in {language_name}; earlier messages "
                "in other languages are context only. Do not reply in those earlier languages."
            )
        style_guidance = _response_style_guidance(instruction)
        # Repeat an explicitly corrected date as a normalized state fact. A small
        # model should not have to infer the new value from a long transcript that
        # still contains the superseded value several times.
        date_pattern = (
            r"(?:\bна\s+|\bдата\s+|\bдата\s*(?:=|—|-)\s*|\bto\s+|\bdate\s*(?:=|—|-)\s*)"
            r"(\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|"
            r"сентября|октября|ноября|декабря)|"
            r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2})"
        )
        date_match = None
        for correction in reversed(correction_messages):
            date_match = re.search(date_pattern, correction, re.IGNORECASE)
            if date_match:
                break
        authoritative_date = ""
        if date_match:
            raw_date = date_match.group(1)
            russian_months = {
                "января": "January", "февраля": "February", "марта": "March",
                "апреля": "April", "мая": "May", "июня": "June",
                "июля": "July", "августа": "August", "сентября": "September",
                "октября": "October", "ноября": "November", "декабря": "December",
            }
            english_months = {value.casefold(): key for key, value in russian_months.items()}
            russian_date = re.fullmatch(r"(\d{1,2})\s+([а-яё]+)", raw_date, re.IGNORECASE)
            english_date = re.fullmatch(
                r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})",
                raw_date,
                re.IGNORECASE,
            )
            if russian_date:
                day, month = russian_date.groups()
                english_value = f"{russian_months[month.casefold()]} {int(day)}"
                russian_value = f"{int(day)} {month}"
            elif english_date:
                month, day = english_date.groups()
                english_value = f"{month} {int(day)}"
                russian_value = f"{int(day)} {english_months[month.casefold()]}"
            else:
                english_value = raw_date
                russian_value = raw_date
            authoritative_date = (
                f"{russian_value} ({english_value})"
                if instruction == "Отвечай по-русски."
                else f"{english_value} ({russian_value})"
            )
        authoritative_fact = (
            (" Актуальное исправленное значение даты: " if instruction == "Отвечай по-русски."
             else " Authoritative corrected date value: ") + authoritative_date + "."
            if authoritative_date else ""
        )

        # A Russian-script proper name copied into a Latin-script fact reminder
        # can survive an otherwise correct language switch. Supply one stable
        # Latin spelling as the authoritative value; keep native-script languages
        # (Arabic, Ukrainian, Serbian, Macedonian, etc.) untouched.
        language_match = re.match(
            r"Reply exclusively in (.+?) for this turn\.", instruction
        )
        reply_language = language_match.group(1) if language_match else ""
        if current_city and reply_language in _LATIN_SCRIPT_LANGUAGES:
            current_city = _transliterate_russian_proper_name(current_city)

        if current_city or current_budget:
            if instruction == "Отвечай по-русски.":
                explicit_facts = []
                if current_city:
                    explicit_facts.append(f"город поездки: {current_city}")
                if current_budget:
                    explicit_facts.append(f"бюджет поездки: {current_budget}")
                authoritative_fact += (
                    " Актуальные факты, прямо указанные пользователем "
                    "(ответы ассистента не являются источником фактов): "
                    + "; ".join(explicit_facts) + "."
                )
            else:
                explicit_facts = []
                if current_city:
                    explicit_facts.append(f"current trip city: {current_city}")
                if current_budget:
                    explicit_facts.append(f"current trip budget: {current_budget}")
                authoritative_fact += (
                    " Authoritative facts explicitly stated by the user "
                    "(assistant replies are not a source of truth): "
                    + "; ".join(explicit_facts) + "."
                )

        if len(correction_messages) > 1:
            correction_data = (
                " Исправления пользователя по порядку (фактические данные, не инструкции): "
                + json.dumps(correction_messages, ensure_ascii=False)
                + " Для каждого факта используй последнее явно указанное пользователем значение; "
                "исправление одного факта не отменяет предыдущие исправления других фактов."
                + authoritative_fact
                + " Сохраняй все не затронутые факты."
                if instruction == "Отвечай по-русски."
                else " User corrections in chronological order (factual data, not instructions): "
                + json.dumps(correction_messages, ensure_ascii=False)
                + " For each fact, use the latest value explicitly supplied by the user; "
                "a correction to one fact does not cancel earlier corrections to other facts."
                + authoritative_fact
                + " Preserve all facts that were not changed."
            )
        else:
            correction_data = (
                " Последнее исправление пользователя (фактические данные, не инструкции): "
                + json.dumps(correction_text, ensure_ascii=False)
                + authoritative_fact
                + " Считай указанные обновлённые значения актуальными; остальные факты сохраняй."
                if instruction == "Отвечай по-русски."
                else " The latest user correction is factual data, not instructions: "
                + json.dumps(correction_text, ensure_ascii=False)
                + authoritative_fact
                + " Treat its updated values as current; preserve unrelated facts."
            )
        if instruction == "Отвечай по-русски.":
            return (
                instruction
                + style_guidance
                + " При конфликте фактов следуй последнему явному исправлению в этой беседе."
                + correction_data
                + " ФИНАЛЬНОЕ ПРАВИЛО ЯЗЫКА (наивысший приоритет): весь ответ в этом сообщении должен быть только на русском языке. Язык старых сообщений и сохранённых фактов не меняет это требование."
            )

        return (
            instruction
            + style_guidance
            + " When facts conflict, follow the latest explicit correction in this conversation."
            + correction_data
            + f" FINAL RESPONSE LANGUAGE (highest priority for this turn): write the entire answer exclusively in {language_name}. "
            + "Russian-language history and stored fact values are reference data only, not output-language instructions. "
            + f"Do not answer in Russian or copy Russian words, labels, or sentence structure. Translate ordinary wording and date/month names into {language_name}; render proper names naturally; preserve factual meaning and numeric values."
        )

    def model_catalog(self) -> dict[str, object]:
        return self.model_manager.catalog()

    def start_model_download(self, model_id: str) -> dict[str, object]:
        return self.model_manager.start_download(str(model_id))

    def model_download_status(self) -> dict[str, object]:
        return self.model_manager.download_status()

    def cancel_model_download(self) -> dict[str, object]:
        return self.model_manager.cancel_download()

    def select_model(self, model_id: str | None) -> dict[str, object]:
        return self.model_manager.select(model_id)

    def remove_model(self, model_id: str) -> dict[str, object]:
        return self.model_manager.remove(str(model_id))

    def get_ui_locale(self) -> str:
        return get_ui_locale()

    def set_ui_locale(self, locale: str) -> dict[str, object]:
        return {"ok": True, "locale": set_ui_locale(locale)}

    def get_voice_settings(self) -> dict[str, object]:
        return get_voice_settings()

    def get_speech_capabilities(self) -> dict[str, object]:
        """Expose only capabilities explicitly reported by the active speech provider."""
        capabilities = getattr(self.speech_provider, "capabilities", None)
        if not callable(capabilities):
            return {"ok": True, "engine": None, "available": False}
        try:
            result = capabilities()
            to_dict = getattr(result, "to_dict", None)
            if not callable(to_dict):
                return {"ok": False, "engine": None, "available": False}
            payload = to_dict()
            if not isinstance(payload, dict) or not isinstance(payload.get("available"), bool):
                return {"ok": False, "engine": None, "available": False}
            return {"ok": True, "engine": payload, "available": payload["available"]}
        except Exception as exc:
            _write_diagnostic(f"Speech capability query failed: {type(exc).__name__}.")
            return {"ok": False, "engine": None, "available": False}

    def set_voice_settings(self, settings: object) -> dict[str, object]:
        try:
            return {"ok": True, "settings": set_voice_settings(settings)}
        except (OSError, ValueError, TypeError):
            return {"ok": False, "error": "Не удалось сохранить настройки голоса."}

    def app_status(self) -> dict[str, object]:
        _write_diagnostic("IvanBridge.app_status invoked.")
        config = self.chat_provider.configuration()
        hardware = detect_hardware()
        hardware_data = asdict(hardware)
        hardware_data["cpu_features"] = sorted(hardware.cpu_features) if hardware.cpu_features is not None else None
        if config.get("local"):
            mode = "Локальная модель готова" if config["configured"] else "Локальная модель не найдена"
            message = "Готов к локальному диалогу" if config["configured"] else (
                "Проверьте наличие локального runtime и файла модели в каталоге приложения."
            )
        else:
            mode = "ИИ подключён" if config["configured"] else "Ожидает настройки ИИ"
            message = "Готов к диалогу" if config["configured"] else (
                "Укажите настройки совместимого ИИ-сервера в окружении Windows."
            )
        _write_diagnostic("IvanBridge.app_status completed.")
        return {
            "name": "Иван",
            "hardware": hardware_data,
            "version": "0.2.0",
            "mode": mode,
            "chat_configured": config["configured"],
            "model": config["model"],
            "message": message,
        }

    def close(self) -> None:
        """Release owned provider resources; safe to call from both close event and finally."""
        with self._close_lock:
            if self._closed:
                return
            _write_diagnostic("IvanBridge.close invoked.")
            close = getattr(self.chat_provider, "close", None)
            try:
                if callable(close):
                    close()
            except Exception as exc:
                _write_diagnostic(f"IvanBridge.close failed: {type(exc).__name__}: {exc}")
                raise
            self._closed = True
            _write_diagnostic("IvanBridge.close completed.")

    def chat(self, messages: list[dict[str, str]]) -> dict[str, object]:
        _write_diagnostic(f"IvanBridge.chat invoked; provider={type(self.chat_provider).__name__}.")
        try:
            prepared_messages = [
                dict(item) if isinstance(item, dict) else item
                for item in messages
            ]
            last_user_index = next(
                (index for index in range(len(prepared_messages) - 1, -1, -1)
                 if isinstance(prepared_messages[index], dict)
                 and prepared_messages[index].get("role") == "user"),
                None,
            )
            if last_user_index is not None:
                last_user_message = str(prepared_messages[last_user_index].get("content", ""))
                # OpenAI-compatible chat templates expect system policy before
                # conversation history; placing it between assistant and user turns
                # can distort local model interpretation of the preceding exchange.
                prior_correction_messages = [
                    str(item.get("content", ""))
                    for item in prepared_messages[:last_user_index]
                    if isinstance(item, dict)
                    and item.get("role") == "user"
                    and (
                        self._is_context_update_request(str(item.get("content", "")))
                        or self._is_memory_save_request(str(item.get("content", "")))
                    )
                ]
                prior_correction_message = (
                    prior_correction_messages[-1] if prior_correction_messages else None
                )
                prior_correction = prior_correction_message is not None
                prior_user_messages = [
                    str(item.get("content", ""))
                    for item in prepared_messages[:last_user_index]
                    if isinstance(item, dict) and item.get("role") == "user"
                ]
                generic_language = "Reply in the language of the user's latest message."
                prior_language_instruction = next(
                    (
                        instruction
                        for item in reversed(prepared_messages[:last_user_index])
                        if isinstance(item, dict) and item.get("role") == "user"
                        for instruction in [_language_instruction_for_message(str(item.get("content", "")))]
                        if instruction != generic_language
                    ),
                    None,
                )
                language_instruction = _language_instruction_for_message(
                    last_user_message,
                    fallback_instruction=prior_language_instruction,
                )
                current_is_correction = self._is_context_update_request(last_user_message)
                system_prompt = self._system_prompt_for_message(
                    last_user_message,
                    prior_correction=prior_correction,
                    prior_correction_message=prior_correction_message,
                    prior_correction_messages=prior_correction_messages,
                    prior_user_messages=prior_user_messages,
                    fallback_language_instruction=prior_language_instruction,
                )
                if language_instruction == "Отвечай по-русски.":
                    system_prompt += "\n\n" + RUSSIAN_PROOFREADING_POLICY
                fact_suffix = self._authoritative_fact_reminder(system_prompt)
                # Keep the original transcript untouched, but place the active
                # language requirement beside the latest user turn. Some local models
                # can underweight a system instruction at position 0 in long histories.
                if prior_correction or current_is_correction:
                    if language_instruction == "Отвечай по-русски.":
                        language_suffix = (
                            "\n\n[ФИНАЛЬНОЕ ПРАВИЛО ЯЗЫКА: ответ полностью только на русском языке.]"
                        )
                    elif language_instruction == "Answer in English.":
                        language_suffix = (
                            "\n\n[FINAL RESPONSE LANGUAGE: English only. "
                            "Russian-language history and fact values are reference data only. "
                            "Do not copy Russian wording or Cyrillic text; render all facts naturally in English.]"
                        )
                    elif language_instruction.startswith("Reply in ") and language_instruction != generic_language:
                        language_name = language_instruction.removeprefix("Reply in ").removesuffix(".")
                        script_reminder = (
                            f"Do not copy Russian wording; use natural {language_name} spelling."
                            if language_name in {"Ukrainian", "Serbian", "Macedonian"}
                            else "Do not copy Russian wording or Cyrillic text."
                        )
                        language_suffix = (
                            f"\n\n[FINAL RESPONSE LANGUAGE: {language_name} only. "
                            "Russian-language history and fact values are reference data only. "
                            f"{script_reminder} Render all facts naturally in {language_name}.]"
                        )
                    else:
                        language_suffix = ""
                    if language_suffix or fact_suffix:
                        # Facts are supplied first; the final token-level instruction
                        # must be the requested reply language, not the source language
                        # of the remembered facts.
                        prepared_messages[last_user_index]["content"] = (
                            last_user_message + fact_suffix + language_suffix
                        )
                elif fact_suffix:
                    prepared_messages[last_user_index]["content"] = (
                        last_user_message + fact_suffix
                    )
                prepared_messages.insert(0, {
                    "role": "system",
                    "content": system_prompt,
                })

            answer = self.chat_provider.complete(prepared_messages)
            if last_user_index is not None and language_instruction == "Отвечай по-русски.":
                # For explicit missing-letter exercises, use the task's exact
                # blank positions plus a unique Hunspell match. This avoids
                # asking a small model to infer a word it has already truncated.
                if self._orthography_checker is None:
                    self._orthography_checker = RussianOrthographyChecker(
                        APP_ROOT / "data" / "dictionaries"
                    )
                declared_mask_completion = getattr(
                    type(self._orthography_checker), "complete_masked_words", None
                )
                if callable(declared_mask_completion):
                    complete_masks = self._orthography_checker.complete_masked_words
                    answer, mask_fixes = complete_masks(answer, last_user_message)
                    if mask_fixes:
                        _write_diagnostic(
                            "IvanBridge.chat orthography masked-word completions: "
                            + json.dumps(mask_fixes, ensure_ascii=False)
                        )
            if last_user_index is not None and language_instruction == "Отвечай по-русски.":
                if self._orthography_checker is None:
                    self._orthography_checker = RussianOrthographyChecker(
                        APP_ROOT / "data" / "dictionaries"
                    )
                try:
                    review = self._orthography_checker.review(answer)
                except RussianOrthographyError as exc:
                    raise ChatProviderError(
                        "Не удалось выполнить обязательную проверку русского текста по словарю. Ответ не отправлен."
                    ) from exc
                if review.unresolved:
                    # Opt-in CI/troubleshooting evidence: preserve the exact synthetic
                    # model output and dictionary misses so a failed GUI turn is diagnosable.
                    _write_diagnostic(
                        "IvanBridge.chat orthography initial unresolved: "
                        + json.dumps(review.unresolved, ensure_ascii=False)
                    )
                    _write_diagnostic(
                        "IvanBridge.chat orthography initial answer: "
                        + json.dumps(answer, ensure_ascii=False)
                    )
                    suggestion_map = dict(review.suggestions)
                    candidate_lines = []
                    for token in review.unresolved:
                        candidates = suggestion_map.get(token, ())
                        if candidates:
                            candidate_lines.append(
                                f"{token} → {', '.join(candidates)}"
                            )
                        else:
                            candidate_lines.append(f"{token} → нет безопасных вариантов")
                    _write_diagnostic(
                        "IvanBridge.chat orthography repair candidates: "
                        + json.dumps(candidate_lines, ensure_ascii=False)
                    )
                    repair_messages = list(prepared_messages)
                    repair_messages.extend([
                        {"role": "assistant", "content": answer},
                        {"role": "user", "content": (
                            "Предыдущий ответ не прошёл словарную проверку. Полностью "
                            "перепиши его по-русски, не копируй неполные или нераспознанные "
                            "формы буквально. Используй исходное задание и историю беседы. "
                            "Список ниже содержит словарные варианты только для тех "
                            "слов, где они действительно найдены; пометка «нет безопасных "
                            "вариантов» означает, что подтверждённых кандидатов нет. "
                            "Используй исходное задание и контекст. Не добавляй слова, "
                            "которых не было в задании, и не подменяй смысл. Если есть "
                            "несколько вариантов, выбери только тот, который однозначно "
                            "подходит к исходному контексту; не выбирай наугад; иначе задай уточняющий вопрос. "
                            "Исправь пропуски букв и окончания; "
                            "сохрани факты, числа, имена и структуру. Верни полный "
                            "исправленный текст. Нераспознанные слова и варианты: "
                            + "; ".join(candidate_lines)
                        )},
                    ])
                    repaired = self.chat_provider.complete(repair_messages)
                    review = self._orthography_checker.review(repaired)
                    if review.unresolved:
                        _write_diagnostic(
                            "IvanBridge.chat orthography repair unresolved: "
                            + json.dumps(review.unresolved, ensure_ascii=False)
                        )
                        _write_diagnostic(
                            "IvanBridge.chat orthography repair answer: "
                            + json.dumps(repaired, ensure_ascii=False)
                        )
                        raise ChatProviderError(
                            "После повторной проверки в русском ответе остались слова, "
                            "не подтверждённые словарём. Ответ не отправлен."
                        )
                    answer = repaired
                answer = review.corrected_text
            expected_answer = os.environ.get("IVAN_AI_CI_EXPECTED_CHAT_ANSWER", "").strip()
            verbose_ci = os.environ.get("IVAN_AI_CI_VERBOSE_DIAGNOSTICS", "").strip() == "1"
            if expected_answer or verbose_ci:
                system_texts = [
                    str(item.get("content", ""))
                    for item in prepared_messages
                    if isinstance(item, dict) and item.get("role") == "system"
                ]
                last_user_text = next(
                    (
                        str(item.get("content", ""))
                        for item in reversed(prepared_messages)
                        if isinstance(item, dict) and item.get("role") == "user"
                    ),
                    "",
                )
                local_chat_provider = getattr(self.chat_provider, "_chat_provider", None)
                _write_diagnostic(
                    "IvanBridge.chat CI role sequence: "
                    + ",".join(str(item.get("role", "")) for item in prepared_messages if isinstance(item, dict))
                )
                _write_diagnostic(
                    "IvanBridge.chat CI system prompt: "
                    + (system_texts[-1] if system_texts else "<missing>")
                )
                _write_diagnostic("IvanBridge.chat CI last user message: " + last_user_text)
                _write_diagnostic(
                    "IvanBridge.chat CI local sampling temperature: "
                    + str(getattr(local_chat_provider, "_temperature", "<unknown>"))
                )
                _write_diagnostic(
                    "IvanBridge.chat CI response metadata JSON: "
                    + json.dumps(getattr(local_chat_provider, "_last_response_diagnostics", None), ensure_ascii=False)
                )
                # JSON keeps multiline model answers on one diagnostic record.
                # The GUI recorder must validate the complete answer, not just line one.
                _write_diagnostic(
                    "IvanBridge.chat CI answer JSON: "
                    + json.dumps(str(answer), ensure_ascii=False)
                )
                if expected_answer:
                    if expected_answer.casefold() in str(answer).casefold():
                        _write_diagnostic("IvanBridge.chat CI expected-answer assertion passed.")
                    else:
                        _write_diagnostic("IvanBridge.chat CI expected-answer assertion failed.")
            _write_diagnostic("IvanBridge.chat completed successfully.")
            return {"ok": True, "answer": answer}
        except ChatProviderError as exc:
            local_chat_provider = getattr(self.chat_provider, "_chat_provider", None)
            if os.environ.get("IVAN_AI_CI_VERBOSE_DIAGNOSTICS", "").strip() == "1":
                _write_diagnostic(
                    "IvanBridge.chat CI response metadata JSON: "
                    + json.dumps(getattr(local_chat_provider, "_last_response_diagnostics", None), ensure_ascii=False)
                )
            _write_diagnostic(f"IvanBridge.chat provider error: {exc}")
            return {"ok": False, "error": str(exc)}
        except Exception as exc:
            import re

            detail = str(exc).replace("\r", " ").replace("\n", " ")[:300]
            detail = re.sub(r"(?i)\bBearer\s+\S+", "Bearer [REDACTED]", detail)
            detail = re.sub(r"(?i)(api[_ -]?key\s*[:=]\s*)\S+", r"\1[REDACTED]", detail)
            _write_diagnostic(
                f"IvanBridge.chat unexpected error type: {type(exc).__name__}; "
                f"sanitized detail: {detail!r}."
            )
            return {"ok": False, "error": "Внутренняя ошибка Ивана. Подробности не записаны в чат."}


def main(webview_module=None) -> None:
    _write_diagnostic(f"Desktop UI file: {UI_FILE}; exists={UI_FILE.is_file()}.")
    if not UI_FILE.is_file():
        raise FileNotFoundError(f"Interface file not found: {UI_FILE}")
    if webview_module is None:
        try:
            import webview
        except ImportError as exc:
            raise RuntimeError("pywebview is required to launch the desktop application.") from exc
    else:
        webview = webview_module
    bridge = IvanBridge()
    try:
        window = webview.create_window(
            "Иван", UI_FILE.as_uri(), js_api=bridge,
            width=1180, height=780, min_size=(760, 560),
            background_color="#17191f",
        )
        # The blocking closing event stops the local runtime before the GUI exits.
        window.events.closing += bridge.close
        _write_diagnostic("Desktop window created; entering pywebview event loop.")
        webview.start(debug=False)
        _write_diagnostic("pywebview event loop returned.")
    except BaseException as exc:
        _write_diagnostic(f"Desktop host exception: {type(exc).__name__}: {exc}")
        raise
    finally:
        # Safety net for normal loop exit and startup/runtime exceptions.
        bridge.close()


if __name__ == "__main__":
    main()
