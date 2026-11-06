from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone

from apps.catalog.models import Direction
from apps.testing.models import QuestionAttempt, TestSession

from .models import UserQuestionProgress

User = get_user_model()

REVIEW_INTERVALS = {
    1: 1,
    2: 3,
    3: 7,
    4: 14,
}
MAX_REVIEW_INTERVAL_DAYS = 90


def next_interval_days(streak):
    if streak <= 0:
        return 0
    if streak in REVIEW_INTERVALS:
        return REVIEW_INTERVALS[streak]
    return min(REVIEW_INTERVALS[4] * (2 ** (streak - 4)), MAX_REVIEW_INTERVAL_DAYS)


def update_progress(user, question, is_correct, answered_at=None):
    now = answered_at or timezone.now()
    progress, _ = UserQuestionProgress.objects.get_or_create(
        user=user,
        question=question,
    )
    progress.total_attempts += 1
    progress.last_result = is_correct
    progress.last_answered_at = now

    if is_correct:
        progress.correct_streak += 1
        progress.interval_days = next_interval_days(progress.correct_streak)
        progress.next_review_at = now + timedelta(days=progress.interval_days)
    else:
        progress.wrong_count += 1
        progress.correct_streak = 0
        progress.interval_days = 0
        progress.last_wrong_at = now
        progress.next_review_at = now + timedelta(minutes=10)

    progress.save()
    return progress


def apply_progress_for_item(item):
    if item.progress_applied or not item.is_answered or item.is_correct is None:
        return None
    progress = update_progress(
        user=item.session.user,
        question=item.question,
        is_correct=item.is_correct,
        answered_at=item.answered_at,
    )
    item.progress_applied = True
    item.save(update_fields=["progress_applied"])
    return progress


def get_dashboard_stats(user):
    attempts = QuestionAttempt.objects.filter(user=user).filter(
        Q(session__status=TestSession.Status.COMPLETED)
        | Q(session__mode=TestSession.Mode.LEARNING)
    )
    total = attempts.count()
    correct = attempts.filter(is_correct=True).count()
    percent = round(correct * 100 / total, 1) if total else 0

    now = timezone.now()
    progress = UserQuestionProgress.objects.filter(user=user)
    review_count = progress.filter(next_review_at__lte=now).count()
    mistake_count = progress.filter(
        wrong_count__gt=0,
        correct_streak__lt=3,
    ).count()

    recent_sessions = (
        TestSession.objects.filter(
            user=user,
            status=TestSession.Status.COMPLETED,
        )
        .select_related("direction", "subject", "topic")
        .order_by("-finished_at")[:5]
    )
    active_sessions = (
        TestSession.objects.filter(
            user=user,
            status=TestSession.Status.IN_PROGRESS,
        )
        .select_related("direction", "subject", "topic")
        .order_by("-started_at")[:5]
    )

    return {
        "total_attempts": total,
        "correct_attempts": correct,
        "correct_percent": percent,
        "review_count": review_count,
        "mistake_count": mistake_count,
        "recent_sessions": recent_sessions,
        "active_sessions": active_sessions,
    }


def get_topic_stats(user):
    rows = (
        QuestionAttempt.objects.filter(user=user)
        .filter(
            Q(session__status=TestSession.Status.COMPLETED)
            | Q(session__mode=TestSession.Mode.LEARNING)
        )
        .values(
            "question__topic__subject__direction__name",
            "question__topic__subject__name",
            "question__topic__name",
        )
        .annotate(
            total=Count("id"),
            correct=Count("id", filter=Q(is_correct=True)),
        )
        .order_by(
            "question__topic__subject__direction__name",
            "question__topic__subject__name",
            "question__topic__name",
        )
    )
    result = []
    for row in rows:
        total = row["total"]
        correct = row["correct"]
        result.append(
            {
                "direction": row["question__topic__subject__direction__name"],
                "subject": row["question__topic__subject__name"],
                "topic": row["question__topic__name"],
                "total": total,
                "correct": correct,
                "percent": round(correct * 100 / total, 1) if total else 0,
            }
        )
    return result


def get_weak_questions(user, limit=50):
    return (
        UserQuestionProgress.objects.filter(
            user=user,
            wrong_count__gt=0,
            correct_streak__lt=3,
            question__is_active=True,
        )
        .select_related("question", "question__topic")
        .order_by("-wrong_count", "-last_wrong_at", "question_id")[:limit]
    )


def get_review_questions(user, limit=100):
    return (
        UserQuestionProgress.objects.filter(
            user=user,
            next_review_at__lte=timezone.now(),
            question__is_active=True,
        )
        .select_related("question", "question__topic")
        .order_by("next_review_at", "question_id")[:limit]
    )


def get_staff_overview():
    users = (
        User.objects.filter(is_active=True)
        .annotate(
            attempts_count=Count(
                "question_attempts",
                filter=Q(
                    question_attempts__session__status=TestSession.Status.COMPLETED
                )
                | Q(question_attempts__session__mode=TestSession.Mode.LEARNING),
            ),
            correct_count=Count(
                "question_attempts",
                filter=(
                    Q(question_attempts__session__status=TestSession.Status.COMPLETED)
                    | Q(question_attempts__session__mode=TestSession.Mode.LEARNING)
                )
                & Q(question_attempts__is_correct=True),
            ),
            sessions_count=Count(
                "test_sessions",
                filter=Q(test_sessions__status=TestSession.Status.COMPLETED),
                distinct=True,
            ),
        )
        .order_by("username")
    )
    for user in users:
        user.correct_percent = (
            round(user.correct_count * 100 / user.attempts_count, 1)
            if user.attempts_count
            else 0
        )
    return users


def get_staff_totals():
    attempts = QuestionAttempt.objects.filter(
        Q(session__status=TestSession.Status.COMPLETED)
        | Q(session__mode=TestSession.Mode.LEARNING)
    )
    total = attempts.count()
    correct = attempts.filter(is_correct=True).count()
    return {
        "users": User.objects.filter(is_active=True).count(),
        "directions": Direction.objects.filter(is_active=True).count(),
        "sessions": TestSession.objects.filter(
            status=TestSession.Status.COMPLETED
        ).count(),
        "attempts": total,
        "correct_percent": round(correct * 100 / total, 1) if total else 0,
    }
