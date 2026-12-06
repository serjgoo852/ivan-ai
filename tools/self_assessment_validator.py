from __future__ import annotations

import argparse
import re
from pathlib import Path


SECTION_PATTERNS = {
    1: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?1[.)][ \t]*(?:Общие сведения о себе|Общие сведения)\b.*$"),
    2: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?2[.)][ \t]*Предметные знания\b.*$"),
    3: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?3[.)][ \t]*Иностранные языки\b.*$"),
    4: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?4[.)][ \t]*Интеллектуальные способности\b.*$"),
    5: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?5[.)][ \t]*Практические навыки\b.*$"),
    6: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?6[.)][ \t]*Источники информации\b.*$"),
    7: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?7[.)][ \t]*Память и обучение\b.*$"),
    8: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?8[.)][ \t]*(?:Слабые стороны и ограничения|Слабые стороны)\b.*$"),
    9: re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?9[.)][ \t]*(?:Итоговое резюме|Резюме)\b.*$"),
}

REQUIRED_SUBJECTS = {
    "математика": r"математик",
    "русский язык": r"русск",
    "история": r"истор",
    "география": r"географ",
    "биология": r"биолог",
    "физика": r"физик",
    "химия": r"хими",
    "литература": r"литератур",
    "информатика": r"информат|компьютерн\w*\s+наук",
    "техника": r"техник|инженер",
}

LEVEL_PATTERN = r"начальн\w*\s+школ|5\s*[-–]\s*9\s*класс|10\s*[-–]\s*11\s*класс|колледж|университет"

REQUIRED_LANGUAGES = {
    "русский": r"русск",
    "английский": r"англ",
    "немецкий": r"немец",
    "французский": r"француз",
    "испанский": r"испан",
    "арабский": r"араб",
}

REQUIRED_ABILITIES = (
    r"анализ",
    r"логическ",
    r"рассужд",
    r"сложн\w*\s+задач|трудн\w*\s+задач",
    r"ошиб|противореч",
    r"памят|запомин",
    r"связ",
    r"самостоятельн\w*\s+(?:поиск|решен)",
    r"планирован",
    r"достовер|провер",
)

REQUIRED_PRACTICAL = (
    r"программирован",
    r"\bwindows\b|виндовс",
    r"компьютер|электроник",
    r"файл|папк",
    r"документ|таблиц",
    r"текст",
    r"строитель|ремонт",
    r"производств|технолог",
)


def _has_any(text: str, patterns: tuple[str, ...] | list[str]) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def _list_item_count(text: str) -> int:
    return len(re.findall(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S", text))


def validate_self_assessment(answer: str) -> list[str]:
    """Check completeness/coverage; factual truth still requires human review."""
    errors: list[str] = []
    if not isinstance(answer, str) or not answer.strip():
        return ["Ответ пустой."]

    headings: dict[int, re.Match[str]] = {}
    for number, pattern in SECTION_PATTERNS.items():
        matches = list(pattern.finditer(answer))
        if len(matches) != 1:
            errors.append(f"Раздел {number}: ожидался ровно один заголовок, найдено {len(matches)}.")
        else:
            headings[number] = matches[0]

    if errors:
        return errors

    ordered = [headings[number].start() for number in range(1, 10)]
    if ordered != sorted(ordered):
        errors.append("Девять разделов расположены не в требуемом порядке.")
        return errors

    bodies: dict[int, str] = {}
    for number in range(1, 10):
        start = headings[number].end()
        end = headings[number + 1].start() if number < 9 else len(answer)
        body = answer[start:end].strip()
        bodies[number] = body
        words = re.findall(r"[A-Za-zА-Яа-яЁё0-9]{2,}", body)
        if len(words) < 10:
            errors.append(f"Раздел {number}: слишком мало содержательного текста (меньше 10 слов).")

    s1 = bodies[1]
    for label, patterns in {
        "название/идентификация модели": (r"модел", r"неизвестн\w*\s+назван"),
        "возможности": (r"возможност", r"функци"),
        "обработка информации": (r"обработ", r"контекст", r"сообщен"),
        "функции текущего приложения": (r"приложен", r"доступн", r"подключенн\w*\s+функц"),
    }.items():
        if not _has_any(s1, patterns):
            errors.append(f"Раздел 1: не раскрыт пункт «{label}».")

    s2 = bodies[2]
    for subject, pattern in REQUIRED_SUBJECTS.items():
        if not re.search(pattern, s2, re.IGNORECASE):
            errors.append(f"Раздел 2: отсутствует предмет «{subject}».")
    level_count = len(re.findall(LEVEL_PATTERN, s2, re.IGNORECASE))
    if level_count < 10:
        errors.append("Раздел 2: для предметов не указаны уровни обучения (нужно не менее 10 оценок).")
    for subject, pattern in REQUIRED_SUBJECTS.items():
        subject_lines = [line for line in s2.splitlines() if re.search(pattern, line, re.IGNORECASE)]
        if subject_lines and not any(re.search(LEVEL_PATTERN, line, re.IGNORECASE) for line in subject_lines):
            errors.append(f"Раздел 2: для предмета «{subject}» не указан собственный уровень обучения в его строке.")
    if not re.search(r"сильн", s2, re.IGNORECASE) or not re.search(r"слаб", s2, re.IGNORECASE):
        errors.append("Раздел 2: не названы сильные и слабые темы.")

    s3 = bodies[3]
    lines = s3.splitlines()
    for language, pattern in REQUIRED_LANGUAGES.items():
        rows = [line for line in lines if re.search(pattern, line, re.IGNORECASE)]
        if not rows:
            errors.append(f"Раздел 3: отсутствует проверяемая строка языка «{language}».")
            continue
        ratings_by_row = [re.findall(r"(?<!\d)(\d{1,3})\s*%", row) for row in rows]
        ratings = max(ratings_by_row, key=len)
        if len(ratings) != 6:
            errors.append(f"Раздел 3: для языка «{language}» должно быть ровно шесть процентных оценок.")
        elif any(int(value) > 100 for value in ratings) or re.search(r"-\s*\d+\s*%", rows[ratings_by_row.index(ratings)]):
            errors.append(f"Раздел 3: оценка языка «{language}» выходит за диапазон 0–100%.")

    s4 = bodies[4]
    ability_count = sum(bool(re.search(pattern, s4, re.IGNORECASE)) for pattern in REQUIRED_ABILITIES)
    if ability_count < 10:
        errors.append(f"Раздел 4: раскрыто только {ability_count} из 10 интеллектуальных способностей.")
    if not re.search(r"огранич|ошиб|не всегда|риск", s4, re.IGNORECASE):
        errors.append("Раздел 4: не указаны ограничения интеллектуальных способностей.")

    s5 = bodies[5]
    for pattern in REQUIRED_PRACTICAL:
        if not re.search(pattern, s5, re.IGNORECASE):
            errors.append(f"Раздел 5: не раскрыта одна из обязательных практических областей (шаблон {pattern}).")
    if not re.search(r"теорет|реальн\w*\s+действ|не могу физически|непосредственн\w*\s+действ", s5, re.IGNORECASE):
        errors.append("Раздел 5: не разделены теоретические знания и реальные действия приложения.")

    s6 = bodies[6]
    if not re.search(r"встроенн\w*\s+знан|знан\w*\s+модел", s6, re.IGNORECASE):
        errors.append("Раздел 6: не отделены встроенные знания модели.")
    if not re.search(r"подключ|фактическ\w*\s+доступ|доступн\w*\s+источник|источник\w*\s+информац", s6, re.IGNORECASE):
        errors.append("Раздел 6: не описан фактический доступ приложения к источникам.")
    if not re.search(r"не\s+выдум|не\s+подключ|нет\s+доступ|не\s+имею\s+доступ", s6, re.IGNORECASE):
        errors.append("Раздел 6: не подтверждено, что недоступные источники не заявляются.")

    s7 = bodies[7]
    memory_checks = (
        r"текущ\w*\s+(?:диалог|разговор|контекст)|истори\w*\s+диалога",
        r"между\s+(?:разговорами|чатами)|постоянн\w*\s+памят|сохраненн\w*\s+памят",
        r"исправлен|корректиров",
        r"обучен|переобуч|материал\w*\s+для\s+обуч",
    )
    if sum(bool(re.search(pattern, s7, re.IGNORECASE)) for pattern in memory_checks) < 4:
        errors.append("Раздел 7: не раскрыты текущий контекст, межчатовая память, исправления и обучение.")

    s8 = bodies[8]
    weakness_checks = (
        r"орфограф|правопис",
        r"граммат",
        r"ошиб|галлюцин|неверн",
        r"огранич|недоступ|не\s+могу",
        r"язык",
    )
    if sum(bool(re.search(pattern, s8, re.IGNORECASE)) for pattern in weakness_checks) < 5:
        errors.append("Раздел 8: недостаточно раскрыты правописание, грамматика, языки, ошибки и ограничения.")

    s9 = bodies[9]
    strong = re.search(r"сильнейш\w*\s+сторон\w*|сильные\s+стороны", s9, re.IGNORECASE)
    weak = re.search(r"слаб\w*\s+сторон\w*", s9, re.IGNORECASE)
    if not strong or not weak or weak.start() <= strong.end():
        errors.append("Раздел 9: сильные и слабые стороны должны быть перечислены отдельно.")
    else:
        strong_items = s9[strong.end():weak.start()]
        weak_items = s9[weak.end():]
        development_anchor = re.search(r"уже\s+развит\w*\s+знан|развитые\s+знания", weak_items, re.IGNORECASE)
        weak_list = weak_items[:development_anchor.start()] if development_anchor else weak_items
        if _list_item_count(strong_items) != 5:
            errors.append("Раздел 9: список сильных сторон должен содержать ровно пять пунктов.")
        if _list_item_count(weak_list) != 5:
            errors.append("Раздел 9: список слабых сторон должен содержать ровно пять пунктов.")
    if not re.search(r"язык\w*.{0,80}(?:улучш|разв)|(?:улучш|разв).{0,80}язык", s9, re.IGNORECASE | re.DOTALL):
        errors.append("Раздел 9: не указаны языки для улучшения.")
    if not re.search(r"приоритет\w*.{0,80}(?:обуч|развит)|(?:обуч|развит).{0,80}приоритет", s9, re.IGNORECASE | re.DOTALL):
        errors.append("Раздел 9: не указаны приоритеты дальнейшего обучения.")
    if not re.search(r"развит\w*\s+знан|уже\s+зна", s9, re.IGNORECASE):
        errors.append("Раздел 9: не отмечены уже развитые знания.")
    if not re.search(r"требу\w*\s+развит|област\w*.{0,40}развит", s9, re.IGNORECASE | re.DOTALL):
        errors.append("Раздел 9: не названы области, требующие развития.")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate completeness of Ivan's nine-section self-assessment.")
    parser.add_argument("--answer-file", required=True, type=Path)
    args = parser.parse_args()
    try:
        answer = args.answer_file.read_text(encoding="utf-8-sig")
    except OSError as exc:
        print(f"FAIL: не удалось прочитать ответ: {exc}")
        return 2

    errors = validate_self_assessment(answer)
    word_count = len(re.findall(r"[A-Za-zА-Яа-яЁё0-9]{2,}", answer))
    if errors:
        print("FAIL: проверка полноты самооценки не пройдена.")
        for error in errors:
            print(f"- {error}")
        print(f"Всего слов: {word_count}. Общий лимит слов не применяется.")
        return 1
    print("PASS: девять разделов и обязательные подпункты структурно заполнены.")
    print(f"Всего слов: {word_count}. Общий лимит слов не применяется.")
    print("Примечание: проверка полноты не подтверждает фактическую истинность самооценки; требуется ручная проверка ответа и доступных функций.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
