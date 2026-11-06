from django.urls import path

from . import views

urlpatterns = [
    path("", views.catalog_home, name="catalog_home"),
    path(
        "directions/<int:direction_id>/",
        views.direction_detail,
        name="direction_detail",
    ),
    path(
        "subjects/<int:subject_id>/",
        views.subject_detail,
        name="subject_detail",
    ),
    path(
        "topics/<int:topic_id>/",
        views.topic_detail,
        name="topic_detail",
    ),
]
