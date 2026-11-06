from django.urls import path

from . import views

urlpatterns = [
    path("start/", views.test_start, name="test_start"),
    path("history/", views.test_history, name="test_history"),
    path("<int:session_id>/", views.test_run, name="test_run"),
    path("<int:session_id>/result/", views.test_result, name="test_result"),
    path("<int:session_id>/abandon/", views.test_abandon, name="test_abandon"),
]
