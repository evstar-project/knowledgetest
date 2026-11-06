from django.contrib import admin
from django.db.models import Count, Q
from django.urls import reverse
from django.utils.html import format_html

from .models import Direction, Subject, Topic


@admin.register(Direction)
class DirectionAdmin(admin.ModelAdmin):
    list_display = ("name", "subject_count", "question_count", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _subject_count=Count("subjects", filter=Q(subjects__is_active=True), distinct=True),
            _question_count=Count(
                "subjects__topics__questions",
                filter=Q(
                    subjects__is_active=True,
                    subjects__topics__is_active=True,
                    subjects__topics__questions__is_active=True,
                ),
                distinct=True,
            ),
        )

    @admin.display(description="Предметов", ordering="_subject_count")
    def subject_count(self, obj):
        return obj._subject_count

    @admin.display(description="Вопросов", ordering="_question_count")
    def question_count(self, obj):
        return obj._question_count


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "direction", "topic_count", "question_count", "is_active")
    list_filter = ("direction", "is_active")
    search_fields = ("name", "direction__name")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("direction").annotate(
            _topic_count=Count("topics", filter=Q(topics__is_active=True), distinct=True),
            _question_count=Count(
                "topics__questions",
                filter=Q(
                    topics__is_active=True,
                    topics__questions__is_active=True,
                ),
                distinct=True,
            ),
        )

    @admin.display(description="Разделов", ordering="_topic_count")
    def topic_count(self, obj):
        return obj._topic_count

    @admin.display(description="Вопросов", ordering="_question_count")
    def question_count(self, obj):
        return obj._question_count


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("name", "subject", "question_count", "is_active", "export_link")
    list_filter = ("subject__direction", "subject", "is_active")
    search_fields = ("name", "subject__name", "subject__direction__name")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            "subject", "subject__direction"
        ).annotate(
            _question_count=Count(
                "questions",
                filter=Q(questions__is_active=True),
                distinct=True,
            )
        )

    @admin.display(description="Вопросов", ordering="_question_count")
    def question_count(self, obj):
        return obj._question_count

    @admin.display(description="Экспорт")
    def export_link(self, obj):
        url = reverse("export_topic", args=[obj.pk])
        return format_html('<a class="button" href="{}">Скачать XLSX</a>', url)
