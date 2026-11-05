from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from apps.catalog import views as catalog_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", catalog_views.home, name="home"),
    path("directions/<int:direction_id>/", catalog_views.direction_detail, name="direction_detail"),
    path("subjects/<int:subject_id>/", catalog_views.subject_detail, name="subject_detail"),
    path("topics/<int:topic_id>/", catalog_views.topic_detail, name="topic_detail"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
