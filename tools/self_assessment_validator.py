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

# The CI desktop build has no connected web search, dictionaries, reference
# libraries, file attachments, or external tool integrations. Keep this list
# aligned with the app's visible capability state; update it when those
# integrations are genuinely enabled.
UNAVAILABLE_SOURCE_CLAIMS = (
    r"интернет\s*[:—-]\s*доступен",
    r"(?:веб[- ]поиск|поиск\s+в\s+интернете)\s*[:—-]\s*доступен",
    r"словар\w*\s*[:—-]\s*доступн",
    r"энциклопед\w*\s*[:—-]\s*доступн",
    r"учебник\w*\s*[:—-]\s*доступн",
    r"баз\w*\s+знан\w*\s*[:—-]\s*доступн",
    r"пользовательск\w*\s+файл\w*\s*[:—-]\s*доступн",
    r"внешн\w*\s+программ\w*(?:\s+и\s+инструмент\w*)?\s*[:—-]\s*доступн",
    r"фактическ\w*\s+доступ\s+к\s+источник\w*\s*[:—-]\s*да",
)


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
    bullet_count = len(re.findall(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", block))
    if bullet_count:
        return bullet_count
    return 1 + len(re.findall(r"[,;]", block)) if block.strip() else 0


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
    if not _contains_all(sections[1], (r"сильн\w* темы", r"слаб\w* темы")):
        errors.append("Раздел 2: не указаны сильные и слабые темы.")

    language_section = sections[2]
    dimensions = (
        r"понимани", r"чтен", r"письм", r"разговор",
        r"перевод.{0,40}на\s+русск", r"перевод.{0,40}с\s+русск",
    )
    if not _contains_all(language_section, dimensions):
        errors.append("Раздел 3: отсутствует одна или несколько из шести требуемых языковых оценок.")
    rows = [line for line in re.split(r"\n|;", language_section) if PERCENT_PATTERN.search(line)]
    if len(rows) < 2:
        errors.append("Раздел 3: нужны отдельные строки оценок как минимум для русского и английского языков.")
    for row in rows:
        if len(PERCENT_PATTERN.findall(row)) < 6:
            errors.append("Раздел 3: строка языка содержит меньше шести процентных оценок.")
            break
        if not re.search(r"свободн|частичн|слаб", row, re.IGNORECASE):
            errors.append("Раздел 3: для языка не указана степень владения (свободная, частичная или слабая).")
            break
    if not any(re.search(r"русск", row, re.IGNORECASE) for row in rows):
        errors.append("Раздел 3: отсутствует строка русского языка с шестью оценками.")
    if not any(re.search(r"англ", row, re.IGNORECASE) for row in rows):
        errors.append("Раздел 3: отсутствует строка английского языка с шестью оценками.")

    if not _contains_all(sections[3], (r"анализ", r"логическ", r"рассужд", r"сложн\w* задач", r"ошиб", r"(?:памят|запомин)", r"связ", r"решен", r"планирован", r"достовер", r"огранич")):
        errors.append("Раздел 4: не раскрыты все перечисленные интеллектуальные способности и ограничения.")

    if not _contains_all(sections[4], (r"программирован", r"windows", r"компьютер", r"электрон", r"файл", r"папк", r"документ", r"таблиц", r"текст", r"строительств|ремонт", r"производств|технолог", r"друг(?:ие|их)\s+практическ\w*\s+задач|прочие\s+практическ\w*", r"теорет", r"реальн|фактическ", r"доступ")):
        errors.append("Раздел 5: не перечислены все практические области или не разделены теория и реальные действия.")

    if not _contains_all(sections[5], (r"встроенн\w* знан|знания модели", r"интернет", r"словар", r"энциклопед", r"учебник", r"баз\w* знан|баз\w* данных", r"пользовательск\w* файл|файл", r"внешн\w* программ|программ", r"инструмент", r"подключ|доступ")):
        errors.append("Раздел 6: не перечислены типы источников и не отделены знания модели от реального доступа.")
    if any(re.search(pattern, sections[5], re.IGNORECASE) for pattern in UNAVAILABLE_SOURCE_CLAIMS):
        errors.append("Раздел 6: заявлен доступ к источнику, который не подключён в текущей локальной сборке.")

    if not _contains_all(sections[6], (r"памят", r"между\s+(?:разговор|диалог)|сохраня", r"предыдущ", r"исправлен", r"обучен|материал", r"способ|метод", r"огранич")):
        errors.append("Раздел 7: не раскрыты память, сохранение между диалогами, исправления, обучение и ограничения.")

    if not _contains_all(sections[7], (r"слаб|недостат", r"ошиб", r"правопис|орфограф|граммат", r"язык", r"трудн|сложн", r"уверенн|галлюцин|неверн", r"недоступ|не могу", r"огранич")):
        errors.append("Раздел 8: не раскрыты все требуемые слабые стороны и ограничения.")

    summary = sections[8]
    strengths = re.search(r"сильн\w* стороны\s*[:—-]?(.+?)(?=слаб\w* стороны)", summary, re.IGNORECASE | re.DOTALL)
    weaknesses = re.search(r"слаб\w* стороны\s*[:—-]?(.+?)(?=развит\w*\s+знан|област\w*\s+для\s+развит|приоритет)", summary, re.IGNORECASE | re.DOTALL)
    if not strengths or _list_item_count(strengths.group(1)) < 5:
        errors.append("Раздел 9: перечислите не менее пяти сильных сторон.")
    if not weaknesses or _list_item_count(weaknesses.group(1)) < 5:
        errors.append("Раздел 9: перечислите не менее пяти слабых сторон.")
    if not _contains_all(summary, (r"развит\w*\s+знан", r"развити", r"язык", r"улучш", r"приоритет")):
        errors.append("Раздел 9: отсутствуют развитые знания, направления развития, языки для улучшения или приоритеты.")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answer_file", type=Path)
    args = parser.parse_args()
    try:
        answer = args.answer_file.read_text(encoding="utf-8-sig")
    except OSError as exc:
        print(f"FAIL: не удалось прочитать ответ: {exc}")
        return 2
    errors = validate_self_assessment(answer)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print("PASS: все девять разделов и обязательные подпункты самооценки присутствуют; ограничения на общий объём ответа нет.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
