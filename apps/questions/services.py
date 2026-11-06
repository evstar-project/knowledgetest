import random

from .models import QuestionRevision


def question_snapshot(question):
    """Сериализует вопрос и его варианты для истории и снимков ответов."""
    options = list(question.options.all().order_by("order", "id"))
    image_url = ""
    if question.image:
        try:
            image_url = question.image.url
        except ValueError:
            image_url = ""
    return {
        "id": question.pk,
        "text": question.text,
        "answer_type": question.answer_type,
        "code": question.code,
        "explanation": question.explanation,
        "topic_id": question.topic_id,
        "topic": str(question.topic),
        "tags": list(question.tags.values_list("name", flat=True)),
        "image": image_url,
        "is_active": question.is_active,
        "options": [
            {
                "id": option.pk,
                "text": option.text,
                "is_correct": option.is_correct,
                "order": option.order,
            }
            for option in options
        ],
    }


def options_for_question(question, shuffle=False):
    options = list(question.options.all().order_by("order", "id"))
    if shuffle:
        random.shuffle(options)
    return options


def item_snapshot(question, option_ids):
    """Снимок вопроса на момент ответа с фиксированным порядком вариантов."""
    snapshot = question_snapshot(question)
    by_id = {option["id"]: option for option in snapshot["options"]}
    snapshot["options"] = [by_id[option_id] for option_id in option_ids if option_id in by_id]
    return snapshot


def correct_option_ids(question):
    return set(question.options.filter(is_correct=True).values_list("id", flat=True))


def is_answer_correct(question, selected_ids):
    selected = {
        int(value)
        for value in selected_ids or []
        if str(value).strip().isdigit()
    }
    if not selected:
        return False
    return selected == correct_option_ids(question)


def save_revision(question, editor=None, comment=""):
    """Сохраняет снимок текущего состояния вопроса, если он изменился."""
    snapshot = question_snapshot(question)
    last = question.revisions.first()
    if last and last.snapshot == snapshot:
        return None
    return QuestionRevision.objects.create(
        question=question,
        editor=editor,
        snapshot=snapshot,
        comment=comment,
    )
