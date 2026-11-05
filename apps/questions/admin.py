from django.contrib import admin
from .models import Question, AnswerOption, Tag

class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    extra = 4
    fields = ("text", "is_correct", "order")

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("id", "short_text", "topic", "answer_type", "is_active", "updated_at")
    list_filter = ("answer_type", "is_active", "topic__subject")
    search_fields = ("text", "explanation", "topic__name")
    filter_horizontal = ("tags",)
    inlines = [AnswerOptionInline]

    @admin.display(description="Вопрос")
    def short_text(self, obj):
        return obj.text[:90]

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    list_display = ("name",)
