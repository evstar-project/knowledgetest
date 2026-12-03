from django.contrib import admin, messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_POST

from .forms import ImportUploadForm
from .models import ImportJob
from .services import (
    apply_import_job,
    build_template_workbook,
    create_import_job,
    workbook_response,
)


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    change_list_template = "admin/imports/importjob/change_list.html"

    list_display = (
        "original_name",
        "user",
        "status",
        "action_link",
        "created_at",
        "applied_at",
    )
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

    def has_view_permission(self, request, obj=None):
        return request.user.is_staff

    def has_change_permission(self, request, obj=None):
        return False

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "upload/",
                self.admin_site.admin_view(self.upload_view),
                name="imports_importjob_upload",
            ),
            path(
                "template/",
                self.admin_site.admin_view(self.template_view),
                name="imports_importjob_template",
            ),
            path(
                "<int:job_id>/preview/",
                self.admin_site.admin_view(self.preview_view),
                name="imports_importjob_preview",
            ),
            path(
                "<int:job_id>/apply/",
                self.admin_site.admin_view(require_POST(self.apply_view)),
                name="imports_importjob_apply",
            ),
            path(
                "<int:job_id>/result/",
                self.admin_site.admin_view(self.result_view),
                name="imports_importjob_result",
            ),
        ]
        return custom + urls

    @admin.display(description="Действия", ordering="status")
    def action_link(self, obj):
        if obj.status == ImportJob.Status.APPLIED:
            url = reverse("admin:imports_importjob_result", args=[obj.pk])
            return format_html('<a href="{}">Результат</a>', url)
        url = reverse("admin:imports_importjob_preview", args=[obj.pk])
        return format_html('<a href="{}">Предпросмотр</a>', url)

    def upload_view(self, request):
        if request.method == "POST":
            form = ImportUploadForm(request.POST, request.FILES)
            if form.is_valid():
                job = create_import_job(request.user, form.cleaned_data["file"])
                if job.status == ImportJob.Status.FAILED:
                    messages.error(request, job.errors[0]["errors"][0])
                elif job.errors:
                    messages.warning(
                        request,
                        "Файл загружен, но найдены ошибки. Исправьте их и загрузите файл снова.",
                    )
                return redirect("admin:imports_importjob_preview", job.pk)
        else:
            form = ImportUploadForm()
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Импорт вопросов: загрузка файла",
            "form": form,
        }
        return render(request, "admin/imports/importjob/upload.html", context)

    def preview_view(self, request, job_id):
        job = get_object_or_404(ImportJob, pk=job_id)
        if job.status == ImportJob.Status.APPLIED:
            return redirect("admin:imports_importjob_result", job.pk)
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": f"Проверка импорта: {job.original_name}",
            "job": job,
        }
        return render(request, "admin/imports/importjob/preview.html", context)

    def apply_view(self, request, job_id):
        job = get_object_or_404(ImportJob, pk=job_id)
        if job.status == ImportJob.Status.APPLIED:
            return redirect("admin:imports_importjob_result", job.pk)
        if job.errors:
            messages.error(request, "Нельзя импортировать файл с ошибками.")
            return redirect("admin:imports_importjob_preview", job.pk)
        job = apply_import_job(job, request.user)
        if job.status == ImportJob.Status.FAILED:
            messages.error(
                request, f"Импорт не выполнен: {job.errors[0]['errors'][0]}"
            )
            return redirect("admin:imports_importjob_preview", job.pk)
        messages.success(request, "Импорт завершён.")
        return redirect("admin:imports_importjob_result", job.pk)

    def result_view(self, request, job_id):
        job = get_object_or_404(ImportJob, pk=job_id)
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": f"Результат импорта: {job.original_name}",
            "job": job,
        }
        return render(request, "admin/imports/importjob/result.html", context)

    def template_view(self, request):
        return workbook_response(
            build_template_workbook(),
            "knowledge_test_import_template.xlsx",
        )
