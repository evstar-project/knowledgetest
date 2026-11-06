from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("mistakes/", views.mistakes, name="mistakes"),
    path("review/", views.review, name="review"),
    path("reports/", views.reports, name="reports"),
    path("reports/users/<int:user_id>/", views.report_user, name="report_user"),
]
