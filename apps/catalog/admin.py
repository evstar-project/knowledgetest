from django.contrib import admin
from .models import Direction, Subject, Topic

@admin.register(Direction)
class DirectionAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)

@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "direction", "is_active")
    list_filter = ("direction", "is_active")
    search_fields = ("name", "direction__name")

@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("name", "subject", "is_active")
    list_filter = ("subject__direction", "subject", "is_active")
    search_fields = ("name", "subject__name")
