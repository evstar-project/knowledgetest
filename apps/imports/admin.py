from django.contrib import admin

from .models import ImportJob


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = ("original_name", "user", "status", "created_at", "applied_at")
    list_filter = ("status", "created_at", "user")
    search_fields = ("original_name", "user__username")
    readonly_fields = (
        "user",
        "original_name",
        "file",
        "status",
        "rows",
        "errors",
        "result",
        "created_at",
        "applied_at",
    )
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
