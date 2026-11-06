import io
from urllib.parse import quote

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.catalog.models import Topic

from .forms import ImportUploadForm
from .models import ImportJob
from .services import (
    ImportValidationError,
    apply_import,
    build_template_workbook,
    export_topic_workbook,
    parse_import_file,
)


def _workbook_response(workbook, filename):
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    response["Content-Disposition"] = (
        f"attachment; filename*=UTF-8''{quote(filename)}"
    )
    return response


@staff_member_required
def import_upload(request):
    if request.method == "POST":
        form = ImportUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded = form.cleaned_data["file"]
            job = ImportJob.objects.create(
                user=request.user,
                original_name=uploaded.name,
                file=uploaded,
            )
            try:
                rows, errors = parse_import_file(job.file.path, job.original_name)
            except ImportValidationError as exc:
                job.status = ImportJob.Status.FAILED
                job.errors = [{"row": 0, "errors": [str(exc)]}]
                job.save()
                messages.error(request, str(exc))
                return redirect("import_preview", job.pk)
            job.rows = rows
            job.errors = errors
            job.save(update_fields=["rows", "errors", "status"])
            if errors:
                messages.warning(
                    request,
                    "Файл загружен, но найдены ошибки. Исправьте их и загрузите файл снова.",
                )
            return redirect("import_preview", job.pk)
    else:
        form = ImportUploadForm()
    return render(request, "imports/upload.html", {"form": form})


@staff_member_required
def import_preview(request, job_id):
    job = get_object_or_404(ImportJob, pk=job_id, user=request.user)
    if job.status == ImportJob.Status.APPLIED:
        return redirect("import_result", job.pk)
    return render(request, "imports/preview.html", {"job": job})


@staff_member_required
@require_POST
def import_apply(request, job_id):
    job = get_object_or_404(ImportJob, pk=job_id, user=request.user)
    if job.status == ImportJob.Status.APPLIED:
        return redirect("import_result", job.pk)
    if job.errors:
        messages.error(request, "Нельзя импортировать файл с ошибками.")
        return redirect("import_preview", job.pk)
    try:
        result = apply_import(job.rows, request.user)
    except Exception as exc:  # noqa: BLE001 - показываем администратору причину
        job.status = ImportJob.Status.FAILED
        job.errors = [{"row": 0, "errors": [f"Ошибка импорта: {exc}"]}]
        job.save(update_fields=["status", "errors"])
        messages.error(request, f"Импорт не выполнен: {exc}")
        return redirect("import_preview", job.pk)

    job.status = ImportJob.Status.APPLIED
    job.result = result
    job.applied_at = timezone.now()
    job.save(update_fields=["status", "result", "applied_at"])
    messages.success(request, "Импорт завершён.")
    return redirect("import_result", job.pk)


@staff_member_required
def import_result(request, job_id):
    job = get_object_or_404(ImportJob, pk=job_id, user=request.user)
    return render(request, "imports/result.html", {"job": job})


@staff_member_required
def download_template(request):
    return _workbook_response(
        build_template_workbook(),
        "knowledge_test_import_template.xlsx",
    )


@staff_member_required
def export_topic(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("subject", "subject__direction"),
        pk=topic_id,
    )
    return _workbook_response(
        export_topic_workbook(topic),
        f"topic_{topic_id}.xlsx",
    )
