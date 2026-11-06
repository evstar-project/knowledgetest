from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from apps.testing.models import TestSession

from .services import (
    get_dashboard_stats,
    get_review_questions,
    get_staff_overview,
    get_staff_totals,
    get_topic_stats,
    get_weak_questions,
)

User = get_user_model()


@login_required
def dashboard(request):
    stats = get_dashboard_stats(request.user)
    return render(
        request,
        "dashboard.html",
        {
            "stats": stats,
            "topic_stats": get_topic_stats(request.user),
        },
    )


@login_required
def mistakes(request):
    return render(
        request,
        "progress/mistakes.html",
        {
            "progress_rows": get_weak_questions(request.user),
            "mode": TestSession.Mode.MISTAKES,
        },
    )


@login_required
def review(request):
    return render(
        request,
        "progress/review.html",
        {
            "progress_rows": get_review_questions(request.user),
            "mode": TestSession.Mode.REVIEW,
        },
    )


@staff_member_required
def reports(request):
    return render(
        request,
        "reports/overview.html",
        {
            "users": get_staff_overview(),
            "totals": get_staff_totals(),
        },
    )


@staff_member_required
def report_user(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    return render(
        request,
        "reports/user.html",
        {
            "target_user": user,
            "stats": get_dashboard_stats(user),
            "topic_stats": get_topic_stats(user),
            "sessions": TestSession.objects.filter(user=user)
            .exclude(status=TestSession.Status.IN_PROGRESS)
            .select_related("direction", "subject", "topic")
            .order_by("-started_at")[:20],
        },
    )
