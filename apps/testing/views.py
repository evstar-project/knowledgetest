from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.catalog.models import Direction, Subject, Topic

from .forms import TestStartForm
from .models import TestSession
from .services import (
    abandon_session,
    count_available_questions,
    create_test_session,
    finalize_session,
    next_unanswered_position,
    save_answer,
    set_current_position,
    skip_item,
)


def _initial_from_query(request):
    initial = {}
    for key in ("mode", "direction", "subject", "topic"):
        value = request.GET.get(key)
        if value:
            initial[key] = value
    return initial


def _resolve_scope(initial):
    direction = None
    subject = None
    topic = None
    if initial.get("direction"):
        direction = Direction.objects.filter(
            pk=initial["direction"],
            is_active=True,
        ).first()
    if initial.get("subject"):
        subject = Subject.objects.filter(
            pk=initial["subject"],
            is_active=True,
            direction__is_active=True,
        ).first()
    if initial.get("topic"):
        topic = Topic.objects.filter(
            pk=initial["topic"],
            is_active=True,
            subject__is_active=True,
            subject__direction__is_active=True,
        ).first()
    return direction, subject, topic


@login_required
def test_start(request):
    initial = _initial_from_query(request)
    available = None

    if request.method == "POST":
        form = TestStartForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                session = create_test_session(
                    user=request.user,
                    mode=data["mode"],
                    question_count=data["question_count"],
                    shuffle_questions=data["shuffle_questions"],
                    shuffle_options=data["shuffle_options"],
                    time_limit_minutes=data["time_limit_minutes"],
                    allow_skip=data["allow_skip"],
                    allow_back=data["allow_back"],
                    direction=data["direction"],
                    subject=data["subject"],
                    topic=data["topic"],
                )
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(
                    request,
                    f"Тест создан: {session.total_questions} вопросов.",
                )
                return redirect("test_run", session.pk)
    else:
        form = TestStartForm(initial=initial)

    if form.is_bound and form.is_valid():
        data = form.cleaned_data
        available = count_available_questions(
            request.user,
            data["mode"],
            direction=data["direction"],
            subject=data["subject"],
            topic=data["topic"],
        )
    elif not form.is_bound:
        direction, subject, topic = _resolve_scope(initial)
        mode = initial.get("mode") or TestSession.Mode.LEARNING
        if mode not in TestSession.Mode.values:
            mode = TestSession.Mode.LEARNING
        available = count_available_questions(
            request.user,
            mode,
            direction=direction,
            subject=subject,
            topic=topic,
        )

    return render(
        request,
        "testing/start.html",
        {
            "form": form,
            "available": available,
        },
    )


def _get_session(request, session_id):
    return get_object_or_404(
        TestSession.objects.select_related("direction", "subject", "topic"),
        pk=session_id,
        user=request.user,
    )


def _items_summary(session, current_position):
    return [
        {
            "position": item.position,
            "is_answered": item.is_answered,
            "is_correct": item.is_correct,
            "is_skipped": item.is_skipped,
            "is_current": item.position == current_position,
        }
        for item in session.items.only(
            "position",
            "is_answered",
            "is_correct",
            "is_skipped",
        ).order_by("position")
    ]


@login_required
def test_run(request, session_id):
    session = _get_session(request, session_id)

    if session.status == TestSession.Status.COMPLETED:
        return redirect("test_result", session.pk)
    if session.status == TestSession.Status.ABANDONED:
        messages.info(request, "Это тестирование было прервано.")
        return redirect("dashboard")
    if session.is_expired:
        finalize_session(session)
        messages.info(request, "Время тестирования истекло. Результат сохранён.")
        return redirect("test_result", session.pk)

    if request.method == "POST":
        action = request.POST.get("action")
        position = int(request.POST.get("position") or session.current_position)

        if action == "finish":
            finalize_session(session)
            messages.success(request, "Тестирование завершено.")
            return redirect("test_result", session.pk)

        if action == "abandon":
            abandon_session(session)
            messages.info(request, "Тестирование прервано.")
            return redirect("dashboard")

        item = get_object_or_404(session.items, position=position)

        if action == "answer":
            selected = []
            for value in request.POST.getlist("selected"):
                try:
                    selected.append(int(value))
                except (TypeError, ValueError):
                    continue
            if not selected:
                messages.error(request, "Выберите хотя бы один вариант ответа.")
                return redirect(
                    f"{reverse('test_run', args=[session.pk])}?position={position}"
                )
            try:
                answered_item = save_answer(session, item, selected)
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                if session.mode == TestSession.Mode.LEARNING:
                    messages.success(
                        request,
                        "Верно!" if answered_item.is_correct else "Ответ неверный.",
                    )
                    return redirect(
                        f"{reverse('test_run', args=[session.pk])}?position={position}"
                    )
                next_position = (
                    session.items.filter(position__gt=position, is_answered=False)
                    .order_by("position")
                    .values_list("position", flat=True)
                    .first()
                )
                next_position = next_position or next_unanswered_position(session)
                set_current_position(session, next_position or position)
                return redirect("test_run", session.pk)

        elif action == "skip":
            try:
                skip_item(session, item)
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                next_position = (
                    session.items.filter(position__gt=position, is_answered=False)
                    .order_by("position")
                    .values_list("position", flat=True)
                    .first()
                )
                next_position = next_position or next_unanswered_position(session)
                set_current_position(session, next_position or position)
            return redirect("test_run", session.pk)

        elif action == "move":
            if not session.allow_back and position < session.current_position:
                messages.error(request, "Возврат к предыдущим вопросам запрещён.")
            else:
                set_current_position(session, position)
            return redirect("test_run", session.pk)

    requested_position = request.GET.get("position")
    try:
        position = int(requested_position) if requested_position else session.current_position
    except (TypeError, ValueError):
        position = session.current_position

    if not session.allow_back and position < session.current_position:
        messages.error(request, "Возврат к предыдущим вопросам запрещён.")
        position = session.current_position

    if not session.items.filter(position=position).exists():
        first = session.items.order_by("position").only("position").first()
        position = first.position if first else 1
    if session.current_position != position:
        set_current_position(session, position)

    item = get_object_or_404(
        session.items.select_related("question", "question__topic"),
        position=position,
    )
    total = session.total_questions or session.items.count()
    prev_position = position - 1 if position > 1 else None
    next_position = position + 1 if position < total else None
    unanswered_position = next_unanswered_position(session)

    return render(
        request,
        "testing/run.html",
        {
            "session": session,
            "item": item,
            "question": item.question,
            "options": item.snapshot.get("options", []),
            "selected_ids": set(item.selected_options or []),
            "items_summary": _items_summary(session, position),
            "position": position,
            "total": total,
            "prev_position": prev_position,
            "next_position": next_position,
            "unanswered_position": unanswered_position,
            "is_learning": session.mode == TestSession.Mode.LEARNING,
            "remaining_seconds": session.remaining_seconds,
        },
    )


@login_required
def test_result(request, session_id):
    session = _get_session(request, session_id)
    if session.status == TestSession.Status.IN_PROGRESS:
        return redirect("test_run", session.pk)
    items = (
        session.items.select_related("question", "question__topic")
        .order_by("position")
    )
    query = urlencode(
        {
            "mode": session.mode,
            "direction": session.direction_id or "",
            "subject": session.subject_id or "",
            "topic": session.topic_id or "",
        }
    )
    return render(
        request,
        "testing/result.html",
        {
            "session": session,
            "items": items,
            "restart_query": query,
        },
    )


@login_required
def test_history(request):
    sessions = (
        TestSession.objects.filter(user=request.user)
        .exclude(status=TestSession.Status.IN_PROGRESS)
        .select_related("direction", "subject", "topic")
        .order_by("-started_at")
    )
    return render(request, "testing/history.html", {"sessions": sessions})


@login_required
@require_POST
def test_abandon(request, session_id):
    session = _get_session(request, session_id)
    abandon_session(session)
    messages.info(request, "Тестирование прервано.")
    return redirect("dashboard")
