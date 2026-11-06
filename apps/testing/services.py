from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.progress.services import apply_progress_for_item
from apps.questions.models import Question
from apps.questions.services import (
    is_answer_correct,
    item_snapshot,
    options_for_question,
)

from .models import QuestionAttempt, TestItem, TestSession


def scoped_questions(direction=None, subject=None, topic=None):
    queryset = Question.objects.filter(
        is_active=True,
        topic__is_active=True,
        topic__subject__is_active=True,
        topic__subject__direction__is_active=True,
    ).select_related("topic", "topic__subject", "topic__subject__direction")
    if topic is not None:
        queryset = queryset.filter(topic=topic)
    elif subject is not None:
        queryset = queryset.filter(topic__subject=subject)
    elif direction is not None:
        queryset = queryset.filter(topic__subject__direction=direction)
    return queryset


def available_questions(user, mode, direction=None, subject=None, topic=None):
    queryset = scoped_questions(
        direction=direction,
        subject=subject,
        topic=topic,
    )
    if mode == TestSession.Mode.MISTAKES:
        queryset = queryset.filter(
            progress__user=user,
            progress__wrong_count__gt=0,
            progress__correct_streak__lt=3,
        ).distinct()
    elif mode == TestSession.Mode.REVIEW:
        queryset = queryset.filter(
            progress__user=user,
            progress__next_review_at__lte=timezone.now(),
        ).distinct()
    return queryset


def count_available_questions(user, mode, direction=None, subject=None, topic=None):
    return available_questions(
        user,
        mode,
        direction=direction,
        subject=subject,
        topic=topic,
    ).count()


@transaction.atomic
def create_test_session(
    *,
    user,
    mode,
    question_count=20,
    shuffle_questions=True,
    shuffle_options=True,
    time_limit_minutes=None,
    allow_skip=True,
    allow_back=True,
    direction=None,
    subject=None,
    topic=None,
):
    if mode == TestSession.Mode.TOPIC and not (direction or subject or topic):
        raise ValueError("Для режима «По теме» выберите направление, предмет или раздел.")
    if topic and subject and topic.subject_id != subject.pk:
        raise ValueError("Выбранный раздел не относится к выбранному предмету.")
    if subject and direction and subject.direction_id != direction.pk:
        raise ValueError("Выбранный предмет не относится к выбранному направлению.")

    queryset = available_questions(
        user,
        mode,
        direction=direction,
        subject=subject,
        topic=topic,
    )

    if mode == TestSession.Mode.MISTAKES:
        queryset = queryset.order_by(
            "-progress__wrong_count",
            "progress__next_review_at",
            "id",
        )
    elif mode == TestSession.Mode.REVIEW:
        queryset = queryset.order_by("progress__next_review_at", "id")
    elif shuffle_questions:
        queryset = queryset.order_by("?")
    else:
        queryset = queryset.order_by("topic_id", "id")

    total_available = queryset.count()
    if total_available == 0:
        raise ValueError("По выбранным условиям нет доступных вопросов.")

    questions = list(queryset[:question_count])
    if shuffle_questions and mode in (
        TestSession.Mode.MISTAKES,
        TestSession.Mode.REVIEW,
    ):
        import random

        random.shuffle(questions)

    now = timezone.now()
    deadline_at = (
        now + timedelta(minutes=time_limit_minutes)
        if time_limit_minutes
        else None
    )
    session = TestSession.objects.create(
        user=user,
        mode=mode,
        direction=direction,
        subject=subject,
        topic=topic,
        question_count=question_count,
        shuffle_questions=shuffle_questions,
        shuffle_options=shuffle_options,
        time_limit_minutes=time_limit_minutes,
        allow_skip=allow_skip,
        allow_back=allow_back,
        deadline_at=deadline_at,
        total_questions=len(questions),
        current_position=1,
    )

    items = []
    for position, question in enumerate(questions, start=1):
        options = options_for_question(question, shuffle=shuffle_options)
        option_ids = [option.pk for option in options]
        items.append(
            TestItem(
                session=session,
                question=question,
                position=position,
                option_order=option_ids,
                snapshot=item_snapshot(question, option_ids),
            )
        )
    TestItem.objects.bulk_create(items)
    return session


@transaction.atomic
def save_answer(session, item, selected_ids):
    locked_item = TestItem.objects.select_for_update().get(pk=item.pk)
    if locked_item.session_id != session.pk:
        raise ValueError("Вопрос не относится к этому тестированию.")
    if session.mode == TestSession.Mode.LEARNING and locked_item.is_answered:
        raise ValueError("В режиме обучения ответ уже принят.")

    valid_ids = list(
        locked_item.question.options.filter(id__in=selected_ids).values_list(
            "id", flat=True
        )
    )
    if len(valid_ids) != len(set(selected_ids)):
        raise ValueError("Выбран некорректный вариант ответа.")

    is_correct = is_answer_correct(locked_item.question, valid_ids)
    now = timezone.now()
    locked_item.selected_options = valid_ids
    locked_item.is_answered = True
    locked_item.is_skipped = False
    locked_item.is_correct = is_correct
    locked_item.answered_at = now
    locked_item.progress_applied = False
    locked_item.save(
        update_fields=[
            "selected_options",
            "is_answered",
            "is_skipped",
            "is_correct",
            "answered_at",
            "progress_applied",
        ]
    )

    attempt, _ = QuestionAttempt.objects.get_or_create(
        item=locked_item,
        defaults={
            "user": session.user,
            "session": session,
            "question": locked_item.question,
            "selected_options": valid_ids,
            "is_correct": is_correct,
            "snapshot": locked_item.snapshot,
        },
    )
    if attempt.pk and (
        attempt.selected_options != valid_ids or attempt.is_correct != is_correct
    ):
        attempt.selected_options = valid_ids
        attempt.is_correct = is_correct
        attempt.snapshot = locked_item.snapshot
        attempt.save(
            update_fields=["selected_options", "is_correct", "snapshot", "updated_at"]
        )

    if session.mode == TestSession.Mode.LEARNING:
        apply_progress_for_item(locked_item)

    session.answered_count = session.items.filter(is_answered=True).count()
    session.correct_count = session.items.filter(is_correct=True).count()
    session.save(update_fields=["answered_count", "correct_count", "updated_at"])
    return locked_item


@transaction.atomic
def skip_item(session, item):
    if not session.allow_skip:
        raise ValueError("В этом тестировании пропуск вопросов запрещён.")
    locked_item = TestItem.objects.select_for_update().get(pk=item.pk)
    if locked_item.is_answered:
        return locked_item
    locked_item.is_skipped = True
    locked_item.save(update_fields=["is_skipped"])
    return locked_item


@transaction.atomic
def finalize_session(session):
    locked = TestSession.objects.select_for_update().get(pk=session.pk)
    if locked.status != TestSession.Status.IN_PROGRESS:
        return locked

    for item in locked.items.select_related("question", "session").all():
        if item.is_answered and not item.progress_applied:
            apply_progress_for_item(item)

    answered = locked.items.filter(is_answered=True).count()
    correct = locked.items.filter(is_correct=True).count()
    total = locked.total_questions or locked.items.count()
    locked.answered_count = answered
    locked.correct_count = correct
    locked.score_percent = round(correct * 100 / total, 2) if total else 0
    locked.status = TestSession.Status.COMPLETED
    locked.finished_at = timezone.now()
    locked.save(
        update_fields=[
            "answered_count",
            "correct_count",
            "score_percent",
            "status",
            "finished_at",
            "updated_at",
        ]
    )
    return locked


@transaction.atomic
def abandon_session(session):
    locked = TestSession.objects.select_for_update().get(pk=session.pk)
    if locked.status == TestSession.Status.IN_PROGRESS:
        locked.status = TestSession.Status.ABANDONED
        locked.finished_at = timezone.now()
        locked.save(update_fields=["status", "finished_at", "updated_at"])
    return locked


def next_unanswered_position(session):
    item = (
        session.items.filter(is_answered=False)
        .order_by("position")
        .only("position")
        .first()
    )
    return item.position if item else None


def set_current_position(session, position):
    total = session.total_questions or session.items.count()
    position = max(1, min(int(position), max(total, 1)))
    session.current_position = position
    session.save(update_fields=["current_position", "updated_at"])
    return position
