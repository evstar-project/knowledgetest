from django.urls import path

from . import views

urlpatterns = [
    path("", views.import_upload, name="import_upload"),
    path("template/", views.download_template, name="import_template"),
    path("topics/<int:topic_id>/export/", views.export_topic, name="export_topic"),
    path("<int:job_id>/preview/", views.import_preview, name="import_preview"),
    path("<int:job_id>/apply/", views.import_apply, name="import_apply"),
    path("<int:job_id>/result/", views.import_result, name="import_result"),
]
