from urllib.parse import quote

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import Topic

from .forms import ImportUploadForm
from .models import ImportJob
from .services import (
    apply_import_job,
    build_template_workbook,
    create_import_job,
    export_topic_workbook,
    workbook_response,
)


@staff_member_required
def import_upload(request):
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
    job = apply_import_job(job, request.user)
    if job.status == ImportJob.Status.FAILED:
        messages.error(request, f"Импорт не выполнен: {job.errors[0]['errors'][0]}")
        return redirect("import_preview", job.pk)
    messages.success(request, "Импорт завершён.")
    return redirect("import_result", job.pk)


@staff_member_required
def import_result(request, job_id):
    job = get_object_or_404(ImportJob, pk=job_id, user=request.user)
    return render(request, "imports/result.html", {"job": job})


@staff_member_required
def download_template(request):
    return workbook_response(
        build_template_workbook(),
        "knowledge_test_import_template.xlsx",
    )


@staff_member_required
def export_topic(request, topic_id):
    topic = get_object_or_404(
        Topic.objects.select_related("subject", "subject__direction"),
        pk=topic_id,
    )
    return workbook_response(
        export_topic_workbook(topic),
        f"topic_{topic_id}.xlsx",
    )
