import csv
import io
import re
from pathlib import Path
from urllib.parse import quote

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.catalog.models import Direction, Subject, Topic
from apps.questions.models import AnswerOption, Question, Tag
from apps.questions.services import save_revision

from .models import ImportJob

MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_ROWS = 1000
MAX_OPTIONS = 20

BASE_HEADERS = [
    "Направление",
    "Предмет",
    "Раздел",
    "Тип",
    "Вопрос",
    "Код",
    "Пояснение",
]
OPTION_HEADERS = [f"Вариант {index}" for index in range(1, 11)]
TAIL_HEADERS = ["Правильные", "Теги", "Изображение"]
TEMPLATE_HEADERS = BASE_HEADERS + OPTION_HEADERS + TAIL_HEADERS

TYPE_MAP = {
    "single": Question.AnswerType.SINGLE,
    "один": Question.AnswerType.SINGLE,
    "один правильный": Question.AnswerType.SINGLE,
    "один правильный ответ": Question.AnswerType.SINGLE,
    "multiple": Question.AnswerType.MULTIPLE,
    "несколько": Question.AnswerType.MULTIPLE,
    "несколько правильных": Question.AnswerType.MULTIPLE,
    "несколько правильных ответов": Question.AnswerType.MULTIPLE,
}


class ImportValidationError(ValueError):
    pass


def workbook_response(workbook, filename):
    """Отдаёт openpyxl-книгу как HTTP-ответ со скачиванием XLSX."""
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    response["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    return response


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value)).strip()
    return str(value).strip()


def _append_literal(sheet, values):
    """Добавляет строку, сохраняя текст, начинающийся с =, +, - или @, литералом."""
    sheet.append(values)
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str) and cell.value.startswith(("=", "+", "-", "@")):
            cell.data_type = "s"


def build_template_workbook():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Вопросы"
    _append_literal(sheet, TEMPLATE_HEADERS)

    example = [
        "Программирование",
        "Python",
        "Основы синтаксиса",
        "single",
        "Что выведет код?",
        "print(len([1, 2, 3]))",
        "Функция len возвращает количество элементов.",
        "1",
        "2",
        "3",
        "4",
        "",
        "",
        "",
        "",
        "",
        "",
        "3",
        "python, основы",
        "",
    ]
    _append_literal(sheet, example)

    header_fill = PatternFill("solid", fgColor="DDEBF7")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
    widths = [22, 22, 26, 18, 50, 40, 50] + [18] * 10 + [16, 24, 24]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for row in sheet.iter_rows(min_row=2, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    workbook.properties.title = "Шаблон импорта вопросов KnowledgeTest"
    return workbook


def _read_xlsx(path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    rows_iter = sheet.iter_rows(values_only=True)
    try:
        headers = [_text(value) for value in next(rows_iter)]
    except StopIteration:
        workbook.close()
        return []
    rows = []
    for row in rows_iter:
        if all(_text(value) == "" for value in row):
            continue
        rows.append(
            {
                headers[index]: row[index] if index < len(row) else None
                for index in range(len(headers))
                if headers[index]
            }
        )
    workbook.close()
    return rows


def _read_csv(path):
    text = None
    for encoding in ("utf-8-sig", "cp1251", "utf-8"):
        try:
            text = path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ImportValidationError(
            "Не удалось определить кодировку CSV. Сохраните файл в UTF-8."
        )
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return []
    headers = [_text(name) for name in reader.fieldnames]
    rows = []
    for raw in reader:
        values = {_text(key): value for key, value in raw.items()}
        if all(_text(value) == "" for value in values.values()):
            continue
        rows.append({headers[index]: values.get(headers[index]) for index in range(len(headers))})
    return rows


def _parse_correct_indices(value):
    text = _text(value)
    if not text:
        return []
    parts = [part for part in re.split(r"[,;\s]+", text) if part]
    indices = []
    for part in parts:
        if not part.isdigit():
            raise ImportValidationError(
                f"«{part}» не является номером варианта. Укажите номера через запятую."
            )
        indices.append(int(part))
    return sorted(set(indices))


def _parse_tags(value):
    text = _text(value)
    if not text:
        return []
    return [tag.strip() for tag in re.split(r"[,;]+", text) if tag.strip()]


def _normalize_type(value):
    key = _text(value).lower()
    if key not in TYPE_MAP:
        raise ImportValidationError(
            "Тип должен быть single/multiple или «один»/«несколько»."
        )
    return TYPE_MAP[key]


def _option_headers(row):
    headers = []
    for header in row:
        if header.startswith("Вариант "):
            suffix = header.replace("Вариант ", "", 1)
            if suffix.isdigit():
                headers.append((int(suffix), header))
    return [header for _, header in sorted(headers)]


def _validate_row(raw, row_number):
    errors = []
    direction = _text(raw.get("Направление"))
    subject = _text(raw.get("Предмет"))
    topic = _text(raw.get("Раздел"))
    question_text = _text(raw.get("Вопрос"))
    code = _text(raw.get("Код"))
    explanation = _text(raw.get("Пояснение"))
    tags = _parse_tags(raw.get("Теги"))
    image = _text(raw.get("Изображение"))

    if not direction:
        errors.append("Не заполнено направление.")
    elif len(direction) > 150:
        errors.append("Название направления длиннее 150 символов.")
    if not subject:
        errors.append("Не заполнен предмет.")
    elif len(subject) > 150:
        errors.append("Название предмета длиннее 150 символов.")
    if not topic:
        errors.append("Не заполнен раздел.")
    elif len(topic) > 150:
        errors.append("Название раздела длиннее 150 символов.")
    if not question_text:
        errors.append("Не заполнен текст вопроса.")

    try:
        answer_type = _normalize_type(raw.get("Тип"))
    except ImportValidationError as exc:
        answer_type = Question.AnswerType.SINGLE
        errors.append(str(exc))

    option_headers = _option_headers(raw)
    options = []
    for header in option_headers:
        text = _text(raw.get(header))
        if text:
            options.append(text)
    if len(options) < 2:
        errors.append("Нужно минимум два непустых варианта ответа.")
    if len(options) > MAX_OPTIONS:
        errors.append(f"Слишком много вариантов ответа (максимум {MAX_OPTIONS}).")
    for option in options:
        if len(option) > 500:
            errors.append("Текст варианта ответа длиннее 500 символов.")
            break
    if len({option.lower() for option in options}) != len(options):
        errors.append("Тексты вариантов ответа не должны повторяться.")

    try:
        correct_indices = _parse_correct_indices(raw.get("Правильные"))
    except ImportValidationError as exc:
        correct_indices = []
        errors.append(str(exc))

    if not correct_indices:
        errors.append("Не указаны правильные варианты.")
    else:
        if any(index < 1 or index > len(options) for index in correct_indices):
            errors.append("Номер правильного варианта выходит за пределы списка вариантов.")
        if answer_type == Question.AnswerType.SINGLE and len(correct_indices) != 1:
            errors.append("Для типа single должен быть ровно один правильный вариант.")
        if answer_type == Question.AnswerType.MULTIPLE and len(correct_indices) < 2:
            errors.append("Для типа multiple нужно минимум два правильных варианта.")

    for tag in tags:
        if len(tag) > 50:
            errors.append(f"Тег «{tag}» длиннее 50 символов.")
            break

    if image:
        normalized_image = image.replace("\\", "/")
        parts = normalized_image.split("/")
        if (
            normalized_image.startswith("/")
            or ".." in parts
            or not normalized_image.lower().endswith(
                (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
            )
        ):
            errors.append(
                "Изображение должно быть путём внутри media и иметь расширение "
                "PNG, JPG, GIF, WEBP или BMP."
            )
        elif len(image) > 255:
            errors.append("Путь к изображению длиннее 255 символов.")

    normalized = {
        "row": row_number,
        "direction": direction,
        "subject": subject,
        "topic": topic,
        "answer_type": answer_type,
        "question": question_text,
        "code": code,
        "explanation": explanation,
        "options": options,
        "correct_indices": correct_indices,
        "tags": tags,
        "image": image,
    }
    return normalized, errors


def parse_import_file(path, original_name):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in {".xlsx", ".csv"}:
        raise ImportValidationError("Поддерживаются только файлы XLSX и CSV.")
    if path.stat().st_size > MAX_FILE_SIZE:
        raise ImportValidationError("Файл больше 5 МБ.")

    rows = _read_xlsx(path) if suffix == ".xlsx" else _read_csv(path)
    if not rows:
        raise ImportValidationError("В файле нет строк с данными.")
    if len(rows) > MAX_ROWS:
        raise ImportValidationError(f"В файле больше {MAX_ROWS} строк.")

    first_row = rows[0]
    required = ["Направление", "Предмет", "Раздел", "Тип", "Вопрос", "Правильные"]
    missing = [header for header in required if header not in first_row]
    if missing:
        raise ImportValidationError(
            "В файле нет обязательных колонок: " + ", ".join(missing)
        )
    if not _option_headers(first_row):
        raise ImportValidationError("В файле нет колонок «Вариант 1», «Вариант 2» и т.д.")

    valid_rows = []
    errors = []
    for index, raw in enumerate(rows, start=2):
        normalized, row_errors = _validate_row(raw, index)
        if row_errors:
            errors.append({"row": index, "errors": row_errors})
        else:
            valid_rows.append(normalized)
    return valid_rows, errors


@transaction.atomic
def apply_import(rows, user):
    result = {
        "questions": 0,
        "directions": 0,
        "subjects": 0,
        "topics": 0,
        "tags": 0,
    }
    for row in rows:
        direction, direction_created = Direction.objects.get_or_create(
            name=row["direction"],
            defaults={"description": ""},
        )
        subject, subject_created = Subject.objects.get_or_create(
            direction=direction,
            name=row["subject"],
            defaults={"description": ""},
        )
        topic, topic_created = Topic.objects.get_or_create(
            subject=subject,
            name=row["topic"],
            defaults={"description": ""},
        )
        result["directions"] += int(direction_created)
        result["subjects"] += int(subject_created)
        result["topics"] += int(topic_created)

        question = Question.objects.create(
            topic=topic,
            text=row["question"],
            answer_type=row["answer_type"],
            code=row.get("code", ""),
            explanation=row.get("explanation", ""),
            image=row.get("image") or "",
            created_by=user,
            updated_by=user,
        )
        correct_indices = set(row["correct_indices"])
        options = [
            AnswerOption(
                question=question,
                text=text,
                is_correct=(index in correct_indices),
                order=index,
            )
            for index, text in enumerate(row["options"], start=1)
        ]
        AnswerOption.objects.bulk_create(options)

        tags = []
        for tag_name in row.get("tags", []):
            tag, tag_created = Tag.objects.get_or_create(name=tag_name)
            tags.append(tag)
            result["tags"] += int(tag_created)
        if tags:
            question.tags.set(tags)

        save_revision(question, editor=user, comment="Импорт вопросов")
        result["questions"] += 1
    return result


def create_import_job(user, uploaded):
    """Создаёт задание импорта, парсит файл и сохраняет строки и ошибки проверки."""
    job = ImportJob.objects.create(
        user=user,
        original_name=uploaded.name,
        file=uploaded,
    )
    try:
        rows, errors = parse_import_file(job.file.path, job.original_name)
    except ImportValidationError as exc:
        job.status = ImportJob.Status.FAILED
        job.errors = [{"row": 0, "errors": [str(exc)]}]
        job.save(update_fields=["status", "errors"])
        return job
    job.rows = rows
    job.errors = errors
    job.save(update_fields=["rows", "errors", "status"])
    return job


def apply_import_job(job, user):
    """Применяет проверенные строки задания; при сбое помечает задание FAILED."""
    try:
        result = apply_import(job.rows, user)
    except Exception as exc:  # noqa: BLE001 - показываем администратору причину
        job.status = ImportJob.Status.FAILED
        job.errors = [{"row": 0, "errors": [f"Ошибка импорта: {exc}"]}]
        job.save(update_fields=["status", "errors"])
        return job
    job.status = ImportJob.Status.APPLIED
    job.result = result
    job.applied_at = timezone.now()
    job.save(update_fields=["status", "result", "applied_at"])
    return job


def export_topic_workbook(topic):
    questions = list(
        topic.questions.select_related("topic").prefetch_related("options", "tags")
    )
    max_options = 10
    for question in questions:
        max_options = max(max_options, question.options.count())
    option_headers = [f"Вариант {index}" for index in range(1, max_options + 1)]
    headers = BASE_HEADERS + option_headers + TAIL_HEADERS

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = re.sub(r"[\\/*?:\[\]]", "-", topic.name)[:31] or "Тема"
    _append_literal(sheet, headers)

    for question in questions:
        options = list(question.options.all())
        option_texts = [option.text for option in options]
        option_texts += [""] * (max_options - len(option_texts))
        correct = ",".join(
            str(index)
            for index, option in enumerate(options, start=1)
            if option.is_correct
        )
        _append_literal(
            sheet,
            [
                question.topic.subject.direction.name,
                question.topic.subject.name,
                question.topic.name,
                question.answer_type,
                question.text,
                question.code,
                question.explanation,
                *option_texts,
                correct,
                ", ".join(question.tags.values_list("name", flat=True)),
                question.image.name if question.image else "",
            ],
        )

    header_fill = PatternFill("solid", fgColor="DDEBF7")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
    for index in range(1, len(headers) + 1):
        sheet.column_dimensions[get_column_letter(index)].width = 24
    workbook.properties.title = f"Экспорт темы: {topic.name}"
    return workbook
