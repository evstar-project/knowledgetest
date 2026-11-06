from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render

from .models import Direction, Subject, Topic


@login_required
def catalog_home(request):
    directions = (
        Direction.objects.filter(is_active=True)
        .annotate(
            subject_count=Count(
                "subjects",
                filter=Q(subjects__is_active=True),
                distinct=True,
            ),
            topic_count=Count(
                "subjects__topics",
                filter=Q(
                    subjects__is_active=True,
                    subjects__topics__is_active=True,
                ),
                distinct=True,
            ),
            question_count=Count(
                "subjects__topics__questions",
                filter=Q(
                    subjects__is_active=True,
                    subjects__topics__is_active=True,
                    subjects__topics__questions__is_active=True,
                ),
                distinct=True,
            ),
        )
        .order_by("name")
    )
    return render(request, "catalog/home.html", {"directions": directions})


@login_required
def direction_detail(request, direction_id):
    direction = get_object_or_404(Direction, pk=direction_id, is_active=True)
    subjects = (
        direction.subjects.filter(is_active=True)
        .annotate(
            topic_count=Count(
                "topics",
                filter=Q(topics__is_active=True),
                distinct=True,
            ),
            question_count=Count(
                "topics__questions",
                filter=Q(
                    topics__is_active=True,
                    topics__questions__is_active=True,
                ),
                distinct=True,
            ),
        )
        .order_by("name")
    )
    return render(
        request,
        "catalog/direction_detail.html",
        {"direction": direction, "subjects": subjects},
    )


@login_required
def subject_detail(request, subject_id):
    subject = get_object_or_404(
        Subject.objects.select_related("direction"),
        pk=subject_id,
        is_active=True,
        direction__is_active=True,
    )
    topics = (
        subject.topics.filter(is_active=True)
        .annotate(
            question_count=Count(
                "questions",
                filter=Q(questions__is_active=True),
                distinct=True,
            )
        )
        .order_by("name")
    )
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
    questions = topic.questions.filter(is_active=True)
    return render(
        request,
        "catalog/topic_detail.html",
        {"topic": topic, "question_count": questions.count()},
    )
