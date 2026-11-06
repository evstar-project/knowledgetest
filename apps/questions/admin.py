from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet

from .models import AnswerOption, Question, QuestionRevision, Tag
from .services import save_revision


class AnswerOptionInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        forms = [
            form
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE")
            and form.cleaned_data.get("text")
        ]
        if len(forms) < 2:
            raise ValidationError("Добавьте минимум два варианта ответа.")

        answer_type = self.data.get("answer_type") or getattr(
            self.instance, "answer_type", Question.AnswerType.SINGLE
        )
        correct_count = sum(1 for form in forms if form.cleaned_data.get("is_correct"))

        if answer_type == Question.AnswerType.SINGLE and correct_count != 1:
            raise ValidationError(
                "Для вопроса с одним правильным ответом отметьте ровно один вариант."
            )
        if answer_type == Question.AnswerType.MULTIPLE and correct_count < 2:
            raise ValidationError(
                "Для вопроса с несколькими правильными ответами отметьте минимум два варианта."
            )

        texts = [form.cleaned_data["text"].strip().lower() for form in forms]
        if len(texts) != len(set(texts)):
            raise ValidationError("Тексты вариантов ответа не должны повторяться.")


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    formset = AnswerOptionInlineFormSet
    extra = 4
    fields = ("text", "is_correct", "order")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "short_text",
        "topic",
        "answer_type",
        "is_active",
        "revision_count",
        "updated_at",
    )
    list_filter = (
        "answer_type",
        "is_active",
        "topic__subject__direction",
        "topic__subject",
        "topic",
        "tags",
    )
    search_fields = ("text", "explanation", "code", "topic__name", "tags__name")
    filter_horizontal = ("tags",)
    inlines = [AnswerOptionInline]
    list_select_related = ("topic", "topic__subject", "topic__subject__direction")
    save_on_top = True
    actions = ("activate_questions", "deactivate_questions")

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("tags")

    @admin.display(description="Вопрос")
    def short_text(self, obj):
        return obj.text[:90]

    @admin.display(description="Версий")
    def revision_count(self, obj):
        return obj.revisions.count()

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        save_revision(form.instance, editor=request.user)

    @admin.action(description="Активировать выбранные вопросы")
    def activate_questions(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"Активировано вопросов: {updated}.")

    @admin.action(description="Деактивировать выбранные вопросы")
    def deactivate_questions(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"Деактивировано вопросов: {updated}.")


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    list_display = ("name",)


@admin.register(QuestionRevision)
class QuestionRevisionAdmin(admin.ModelAdmin):
    list_display = ("question", "editor", "created_at", "comment")
    list_filter = ("created_at", "editor")
    search_fields = ("question__text", "editor__username", "comment")
    readonly_fields = ("question", "editor", "snapshot", "comment", "created_at")
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser
