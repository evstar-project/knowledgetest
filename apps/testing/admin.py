from django.contrib import admin

from .models import QuestionAttempt, TestItem, TestSession


class TestItemInline(admin.TabularInline):
    model = TestItem
    extra = 0
    can_delete = False
    fields = (
        "position",
        "question",
        "is_answered",
        "is_correct",
        "is_skipped",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(TestSession)
class TestSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "mode",
        "scope_label",
        "status",
        "score_percent",
        "answered_count",
        "total_questions",
        "started_at",
    )
    list_filter = ("mode", "status", "started_at", "user")
    search_fields = ("user__username",)
    readonly_fields = (
        "user",
        "mode",
        "status",
        "direction",
        "subject",
        "topic",
        "question_count",
        "shuffle_questions",
        "shuffle_options",
        "time_limit_minutes",
        "allow_skip",
        "allow_back",
        "started_at",
        "deadline_at",
        "finished_at",
        "updated_at",
        "total_questions",
        "answered_count",
        "correct_count",
        "score_percent",
        "current_position",
    )
    inlines = [TestItemInline]
    date_hierarchy = "started_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(QuestionAttempt)
class QuestionAttemptAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "question",
        "is_correct",
        "session",
        "answered_at",
    )
    list_filter = ("is_correct", "session__mode", "answered_at", "user")
    search_fields = ("user__username", "question__text")
    readonly_fields = (
        "user",
        "session",
        "item",
        "question",
        "selected_options",
        "is_correct",
        "snapshot",
        "answered_at",
        "updated_at",
    )
    date_hierarchy = "answered_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
