"""Russian Hunspell runtime gate. It checks spelling, not complete semantics."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

RUSSIAN_PROOFREADING_POLICY = """ОБЯЗАТЕЛЬНЫЙ СТАНДАРТ РУССКОГО ЯЗЫКА ДЛЯ КАЖДОГО РУССКОЯЗЫЧНОГО ОТВЕТА.
1. Пиши каждое слово полностью и нормативно: не пропускай, не переставляй, не подменяй и не «глотай» буквы, слоги, гласные, согласные и окончания. Например, не превращай «стол» в «стл» или «ст». Не обрывай слова и предложения.
2. Соблюдай современную русскую орфографию: безударные гласные, проверяемые и словарные слова, парные и непроизносимые согласные, удвоенные согласные, жи–ши, ча–ща, чу–щу, ь/ъ, не/ни, н/нн, приставки, суффиксы, окончания, -тся/-ться, слитное, раздельное и дефисное написание; сохраняй «ё», когда она нормативна или снимает неоднозначность.
3. Соблюдай грамматику и синтаксис: части речи, род, число, падеж, склонение, спряжение, управление, согласование и порядок слов. Не используй неграмотные словоформы.
4. Соблюдай пунктуацию по структуре предложения и грамматическим основам, а не только по паузам. Не ставь запятую автоматически перед каждым «и».
5. Выбирай слово по смыслу и контексту. Не подменяй словарно правильные, но разные по значению слова: «семя/семья», «плод/плот», «лук/люк». Не угадывай неоднозначное написание, значение или ударение; если контекста недостаточно, уточни.
6. Используй реально подключённый русский орфографический словарь и словарные инструменты для проверки. Не утверждай, что слово проверено по словарю, если lookup не выполнялся. Словарная проверка обязательна до отправки; после исправления проверь весь текст повторно.
7. Не смешивай кириллицу и латиницу внутри обычных русских слов и не вставляй случайные иностранные слова. Исключения: имена, названия, бренды, термины, цитаты, код, URL и язык, который пользователь явно запросил.
8. Сохраняй исходный смысл, факты, числа, даты, имена, названия и структуру ответа. Исправляй минимально, не выдумывай сведения и не меняй корректные слова ради стилистики.
9. Перед отправкой перечитай готовый ответ целиком: проверь каждое слово, окончания, согласование, пунктуацию, отсутствие пропусков и завершённость последней фразы. Если после одной корректирующей попытки словарная проверка не пройдена, не выдавай непроверенный текст как правильный.
10. Для русского текста действуют эти правила независимо от длины сообщения и истории диалога. Если пользователь явно просит ответ на другом языке, не применяй к нему русские языковые ограничения."""

_TOKEN = re.compile(r"(?<![A-Za-zА-Яа-яЁё])[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*(?![A-Za-zА-Яа-яЁё])")


class RussianOrthographyError(RuntimeError):
    """The bundled Russian dictionary is missing or cannot be loaded."""


@dataclass(frozen=True)
class OrthographyReview:
    corrected_text: str
    unresolved: tuple[str, ...]
    corrected_words: tuple[tuple[str, str], ...]
    # Dictionary candidates are evidence for contextual repair, never an
    # instruction to choose an ambiguous word automatically.
    suggestions: tuple[tuple[str, tuple[str, ...]], ...] = ()


def _distance_one(a: str, b: str) -> bool:
    a, b = a.casefold(), b.casefold()
    if abs(len(a) - len(b)) > 1:
        return False
    i = j = errors = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        errors += 1
        if errors > 1:
            return False
        if len(a) > len(b):
            i += 1
        elif len(b) > len(a):
            j += 1
        else:
            i += 1
            j += 1
    if i < len(a) or j < len(b):
        errors += 1
    return errors <= 1


class RussianOrthographyChecker:
    def __init__(self, dictionary_dir: str | Path, dictionary_factory=None):
        self.dictionary_dir = Path(dictionary_dir)
        self._dictionary_factory = dictionary_factory
        self._dictionary = None

    def _load(self):
        if self._dictionary is not None:
            return self._dictionary
        aff = self.dictionary_dir / "ru_RU.aff"
        dic = self.dictionary_dir / "ru_RU.dic"
        if not aff.is_file() or not dic.is_file():
            raise RussianOrthographyError(
                "В комплекте приложения отсутствует русский словарь Hunspell."
            )
        try:
            if self._dictionary_factory is None:
                from spylls.hunspell import Dictionary
                factory = Dictionary.from_files
            else:
                factory = self._dictionary_factory
            # Spylls Dictionary.from_files() accepts one filename stem and
            # appends .aff/.dic itself; passing both files raises TypeError.
            self._dictionary = factory(str(dic.with_suffix("")))
        except Exception as exc:
            raise RussianOrthographyError(
                "Не удалось загрузить русский словарь Hunspell."
            ) from exc
        return self._dictionary

    def complete_masked_words(self, answer: str, prompt: str) -> tuple[str, tuple[tuple[str, str], ...]]:
        """Complete explicit one-letter blanks only when Hunspell yields one mask match.

        The original task supplies the missing-letter positions; the dictionary
        supplies lexical candidates. Ambiguous or unsupported masks are untouched.
        """
        if not isinstance(answer, str) or not isinstance(prompt, str):
            raise TypeError("answer and prompt must be str")
        dictionary = self._load()
        mask_pattern = re.compile(
            r"(?<![A-Za-zА-Яа-яЁё])([А-Яа-яЁё]+_[А-Яа-яЁё]*|_[А-Яа-яЁё]+)(?![A-Za-zА-Яа-яЁё])"
        )
        answer_token_pattern = re.compile(
            r"(?<![A-Za-zА-Яа-яЁё])([А-Яа-яЁё]+)(?![A-Za-zА-Яа-яЁё])"
        )
        russian_alphabet = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
        replacements = []

        for match in mask_pattern.finditer(prompt):
            mask = match.group(1).casefold()
            if mask.count("_") != 1:
                continue
            prefix, suffix = mask.split("_")
            visible = prefix + suffix
            if not visible:
                continue

            # Hunspell suggestions are ranking-oriented and may omit a valid
            # one-letter completion. The explicit mask gives us a finite,
            # exact candidate space: accept only one dictionary-confirmed word.
            candidates = tuple(
                prefix + letter + suffix
                for letter in russian_alphabet
                if dictionary.lookup(prefix + letter + suffix)
            )
            candidates = tuple(dict.fromkeys(candidates))
            if len(candidates) != 1:
                continue

            candidate = candidates[0]
            mask_answer_re = re.compile(
                "^" + re.escape(prefix) + r"[а-яё]" + re.escape(suffix)
                + r"[а-яё]{0,3}$",
                re.IGNORECASE,
            )
            matching_tokens = []
            for token_match in answer_token_pattern.finditer(answer):
                token = token_match.group(1)
                if (
                    token.casefold() == visible
                    or mask_answer_re.fullmatch(token)
                ):
                    matching_tokens.append(token_match)

            # Do not guess which occurrence the user meant if the answer has
            # more than one plausible token for the same explicit mask.
            if len(matching_tokens) != 1:
                continue

            token_match = matching_tokens[0]
            original = token_match.group(1)
            replacement = (
                candidate[:1].upper() + candidate[1:]
                if original[:1].isupper()
                else candidate
            )
            answer = (
                answer[:token_match.start(1)]
                + replacement
                + answer[token_match.end(1):]
            )
            replacements.append((match.group(1), candidate))

        return answer, tuple(replacements)

    def review(self, text: str) -> OrthographyReview:
        if not isinstance(text, str):
            raise TypeError("text must be str")
        dictionary = self._load()
        unresolved = []
        changes = []
        suggestions_by_word = {}

        def replace(match):
            word = match.group(0)
            if dictionary.lookup(word):
                return word

            # Hunspell dictionaries are normally stored in lowercase. Check
            # capitalized sentence starts against the lowercase lexical form
            # before treating them as unknown proper names.
            capitalized = word[:1].isupper()
            lookup_word = word.casefold() if capitalized else word
            if capitalized and dictionary.lookup(lookup_word):
                return word

            try:
                options = list(dict.fromkeys(
                    str(item)
                    for item in dictionary.suggest(lookup_word)
                    if isinstance(item, str)
                    and _distance_one(lookup_word, str(item))
                ))
            except Exception:
                options = []

            # A single dictionary-confirmed edit is safe even at sentence
            # start ("Сонце" -> "Солнце"). Unknown capitalized tokens may be
            # names; preserve them rather than blocking an ordinary reply.
            if len(options) == 1 and dictionary.lookup(options[0]):
                replacement = options[0]
                if capitalized:
                    replacement = replacement[:1].upper() + replacement[1:]
                changes.append((word, replacement))
                return replacement

            if capitalized:
                return word

            unresolved.append(word)
            valid_options = tuple(
                option for option in options if dictionary.lookup(option)
            )
            if valid_options:
                suggestions_by_word[word] = valid_options
            return word

        corrected = _TOKEN.sub(replace, text)
        return OrthographyReview(
            corrected,
            tuple(dict.fromkeys(unresolved)),
            tuple(changes),
            tuple(
                (word, suggestions_by_word[word])
                for word in dict.fromkeys(unresolved)
                if word in suggestions_by_word
            ),
        )
