from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from .models import Direction, Subject, Topic


@login_required
def home(request):
    directions = (
        Direction.objects.filter(is_active=True)
        .prefetch_related("subjects__topics")
    )
    return render(request, "home.html", {"directions": directions})


@login_required
def direction_detail(request, direction_id):
    direction = get_object_or_404(
        Direction.objects.prefetch_related("subjects__topics"),
        pk=direction_id,
        is_active=True,
    )
    subjects = direction.subjects.filter(is_active=True).prefetch_related("topics")
    return render(
        request,
        "catalog/direction_detail.html",
        {"direction": direction, "subjects": subjects},
    )


@login_required
def subject_detail(request, subject_id):
    subject = get_object_or_404(
        Subject.objects.select_related("direction").prefetch_related("topics"),
        pk=subject_id,
        is_active=True,
        direction__is_active=True,
    )
    topics = subject.topics.filter(is_active=True)
    return render(
        request,
        "catalog/subject_detail.html",
        {"subject": subject, "topics": topics},
    )


@login_required
def topic_detail(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("subject__direction"),
        pk=topic_id,
        is_active=True,
        subject__is_active=True,
        subject__direction__is_active=True,
    )
    return render(request, "catalog/topic_detail.html", {"topic": topic})
