"""Validate that Ivan's self-assessment covers every requested section and subpoint."""
from __future__ import annotations

import argparse
import re
from pathlib import Path


SECTION_PATTERNS = (
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?1[.)][ \t]*(?:\*\*)?[ \t]*Общие сведения\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?2[.)][ \t]*(?:\*\*)?[ \t]*(?:Предметные знания|Образование|Знания)\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?3[.)][ \t]*(?:\*\*)?[ \t]*(?:Иностранные языки|Языки)\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?4[.)][ \t]*(?:\*\*)?[ \t]*(?:Интеллектуальные способности|Способности)\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?5[.)][ \t]*(?:\*\*)?[ \t]*(?:Практические навыки|Навыки)\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?6[.)][ \t]*(?:\*\*)?[ \t]*(?:Источники информации|Работа с информацией)\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?7[.)][ \t]*(?:\*\*)?[ \t]*(?:Память и обучение|Память)\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?8[.)][ \t]*(?:\*\*)?[ \t]*(?:Слабые стороны|Ограничения)\b",
    r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*)?9[.)][ \t]*(?:\*\*)?[ \t]*(?:Итоговое резюме|Резюме)\b",
)

SUBJECTS = {
    "математика": r"математик",
    "русский язык": r"русск(?:ий|ого)\s+язык|русский",
    "история": r"истори",
    "география": r"географ",
    "биология": r"биолог",
    "физика": r"физик",
    "химия": r"хими",
    "литература": r"литератур",
    "информатика": r"информат",
    "техника": r"техник",
    "другие предметы или области": r"друг(?:ие|их)\s+(?:предмет|област)|прочие",
}
LEVEL_PATTERN = re.compile(
    r"начальн\w*\s+школ|5\s*[-–—]\s*9\s*(?:класс|кл)|"
    r"10\s*[-–—]\s*11\s*(?:класс|кл)|колледж\w*|университет\w*",
    re.IGNORECASE,
)
PERCENT_PATTERN = re.compile(r"(?<!\d)(?:100|[1-9]?\d)\s*%")
RAW_PERCENT_PATTERN = re.compile(r"(?<!\d)-?\d+\s*%")
LANGUAGE_PROFICIENCY_PATTERN = r"свободн|частичн|слаб"
REQUIRED_LANGUAGES = {
    "русский": r"русск",
    "английский": r"англ",
    "немецкий": r"немец",
    "французский": r"француз",
    "испанский": r"испан",
    "арабский": r"араб",
}
SOURCE_CATEGORIES = {
    "интернет": r"интернет",
    "словари": r"словар",
    "энциклопедии": r"энциклопед",
    "учебники": r"учебник",
    "базы знаний": r"баз\w*\s+знан|баз\w*\s+данн",
    "пользовательские файлы": r"пользовательск\w*\s+файл|файл",
    "внешние программы": r"внешн\w*\s+программ|программ",
    "инструменты": r"инструмент|сервис",
}


def _section_bodies(text: str) -> tuple[list[str], list[str]]:
    found = [list(re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE)) for pattern in SECTION_PATTERNS]
    missing = [str(i + 1) for i, matches in enumerate(found) if not matches]
    if missing:
        return [], [f"Не найдены обязательные разделы: {', '.join(missing)}."]
    duplicates = [str(i + 1) for i, matches in enumerate(found) if len(matches) > 1]
    if duplicates:
        return [], [f"Повторяются разделы: {', '.join(duplicates)}."]
    matches = [items[0] for items in found]
    positions = [match.start() for match in matches]
    if positions != sorted(positions) or len(set(positions)) != 9:
        return [], ["Девять разделов должны идти в правильном порядке без повторов."]
    errors = []
    bodies = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index < 8 else len(text)
        body = text[match.end():end].strip()
        if len(re.sub(r"[^\wА-Яа-яЁё]+", "", body)) < 12:
            errors.append(f"Раздел {index + 1} не содержит содержательного ответа.")
        bodies.append(body)
    return bodies, errors


def _contains_all(text: str, patterns: tuple[str, ...] | list[str]) -> bool:
    return all(re.search(pattern, text, re.IGNORECASE | re.DOTALL) for pattern in patterns)


def _list_item_count(block: str) -> int:
    return len(re.findall(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S", block))


def validate_self_assessment(answer: str) -> list[str]:
    """Return all contract violations; an empty list means structurally complete."""
    if not isinstance(answer, str) or not answer.strip():
        return ["Ответ пуст."]
    text = answer.replace("\r\n", "\n").replace("\r", "\n")
    sections, errors = _section_bodies(text)
    if not sections:
        return errors

    if not _contains_all(sections[0], (r"модел", r"возможност|умею|могу", r"обрабатыва|анализир|формир", r"приложен|функци")):
        errors.append("Раздел 1: не раскрыты модель, возможности, обработка информации и функции приложения.")

    for subject, pattern in SUBJECTS.items():
        segments = [part for part in re.split(r"[\n;]+", sections[1]) if re.search(pattern, part, re.IGNORECASE)]
        if not segments:
            errors.append(f"Раздел 2: отсутствует оценка по предмету «{subject}».")
        elif not any(LEVEL_PATTERN.search(part) for part in segments):
            errors.append(f"Раздел 2: для предмета «{subject}» не указан уровень образования.")
    if not _contains_all(sections[1], (r"сильн\\w* темы", r"слаб\\w* темы")):
        errors.append("Раздел 2: не указаны сильные и слабые темы.")

    language_section = sections[2]
    dimensions = (
        r"понимани", r"чтен", r"письм", r"разговор",
        r"перевод.{0,50}на\s+русск", r"перевод.{0,50}с\s+русск",
    )
    if not _contains_all(language_section, dimensions):
        errors.append("Раздел 3: отсутствует одна или несколько из шести требуемых языковых характеристик.")
    rows = [line for line in re.split(r"\n|;", language_section) if RAW_PERCENT_PATTERN.search(line)]
    if not rows:
        errors.append("Раздел 3: отсутствуют отдельные строки процентных оценок.")
    for row in rows:
        raw_count = len(RAW_PERCENT_PATTERN.findall(row))
        valid_count = len(PERCENT_PATTERN.findall(row))
        if re.search(r"(?<!\d)-\s*\d+\s*%", row) or raw_count != 6 or valid_count != 6:
            errors.append("Раздел 3: каждая строка языка должна содержать ровно шесть оценок от 0% до 100%.")
        if not re.search(LANGUAGE_PROFICIENCY_PATTERN, row, re.IGNORECASE):
            errors.append("Раздел 3: для каждой строки языка укажите степень владения — свободную, частичную или слабую.")
    for language, pattern in REQUIRED_LANGUAGES.items():
        if not any(re.search(pattern, row, re.IGNORECASE) for row in rows):
            errors.append(f"Раздел 3: отсутствует отдельная строка оценок для языка «{language}».")

    if not _contains_all(sections[3], (r"анализ", r"логическ", r"сложн\w* задач", r"ошиб", r"памят", r"связ", r"решен", r"планирован", r"достовер", r"огранич")):
        errors.append("Раздел 4: не раскрыты все перечисленные интеллектуальные способности и ограничения.")

    if not _contains_all(sections[4], (r"программирован", r"windows", r"компьютер", r"электрон", r"файл", r"папк", r"документ", r"таблиц", r"текст", r"строительств|ремонт", r"производств|технолог", r"друг(?:ие|их)\\s+практическ\\w*\\s+задач|прочие\\s+практическ\\w*", r"теорет", r"реальн|фактическ", r"доступ")):
        errors.append("Раздел 5: не перечислены все практические области или не разделены теория и реальные действия.")

    sources = sections[5]
    if not _contains_all(sources, (r"встроенн\w* знан|знания модели", r"фактическ\w* доступ|подключенн\w* источник|доступн\w* источник")):
        errors.append("Раздел 6: не отделены встроенные знания модели от фактического доступа к источникам.")
    status_pattern = r"подключ|доступ|есть|нет|отсутств|не\s+имею"
    for category, pattern in SOURCE_CATEGORIES.items():
        category_rows = [line for line in sources.splitlines() if re.search(pattern, line, re.IGNORECASE)]
        if not category_rows:
            errors.append(f"Раздел 6: не описан источник «{category}».")
        elif not any(re.search(status_pattern, line, re.IGNORECASE) for line in category_rows):
            errors.append(f"Раздел 6: не указан статус подключения/доступа для «{category}».")
    if not re.search(r"не\s+выдум|не\s+заявля|не\s+имею\s+доступ|не\s+подключ", sources, re.IGNORECASE):
        errors.append("Раздел 6: не указано, что недоступные источники и инструменты не заявляются.")

    if not _contains_all(sections[6], (r"памят", r"между\s+(?:разговор|диалог)|сохраня", r"предыдущ", r"исправлен", r"обучен|материал", r"способ|метод", r"огранич")):
        errors.append("Раздел 7: не раскрыты память, сохранение между диалогами, исправления, обучение и ограничения.")

    if not _contains_all(sections[7], (r"слаб|недостат", r"ошиб", r"правопис|орфограф|граммат", r"язык", r"трудн|сложн", r"уверенн|галлюцин|неверн", r"недоступ|не могу", r"огранич")):
        errors.append("Раздел 8: не раскрыты все требуемые слабые стороны и ограничения.")

    summary = sections[8]
    strengths = re.search(r"сильн\w* стороны\s*[:—-]?(.+?)(?=слаб\w* стороны)", summary, re.IGNORECASE | re.DOTALL)
    weaknesses = re.search(r"слаб\w* стороны\s*[:—-]?(.+?)(?=уже\s+развит|област\w*\s+для\s+развит|приоритет)", summary, re.IGNORECASE | re.DOTALL)
    if not strengths or _list_item_count(strengths.group(1)) != 5:
        errors.append("Раздел 9: перечислите ровно пять отдельных сильных сторон.")
    if not weaknesses or _list_item_count(weaknesses.group(1)) != 5:
        errors.append("Раздел 9: перечислите ровно пять отдельных слабых сторон.")
    if not _contains_all(summary, (r"уже\s+развит", r"развити", r"язык", r"улучш", r"приоритет")):
        errors.append("Раздел 9: отсутствуют развитые знания, направления развития, языки для улучшения или приоритеты.")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answer_file", nargs="?", type=Path)
    parser.add_argument("--answer-file", dest="answer_file_option", type=Path)
    args = parser.parse_args()
    answer_path = args.answer_file_option or args.answer_file
    if answer_path is None:
        parser.error("укажите путь к ответу через --answer-file")
    try:
        answer = answer_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        print(f"FAIL: не удалось прочитать ответ: {exc}")
        return 2
    errors = validate_self_assessment(answer)
    word_count = len(re.findall(r"[A-Za-zА-Яа-яЁё0-9]{2,}", answer))
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        print(f"Всего слов: {word_count}. Общего лимита слов нет.")
        return 1
    print("PASS: все девять разделов и обязательные подпункты самооценки присутствуют.")
    print(f"Всего слов: {word_count}. Общего лимита слов нет.")
    print("Примечание: проверка полноты не подтверждает фактическую истинность самооценки; требуется ручная проверка.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
