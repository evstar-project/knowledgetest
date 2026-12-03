from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client

settings.ALLOWED_HOSTS.append("testserver")

User = get_user_model()
print("DEBUG:", settings.DEBUG)
print("BASE_DIR:", settings.BASE_DIR)
print("DB:", settings.DATABASES["default"]["HOST"], settings.DATABASES["default"]["NAME"])
print("users:", list(User.objects.values_list("username", "is_staff", "is_superuser")))

client = Client()
for password in ("Support1", "k8P4P3H6pPn0kvhC"):
    print("login", password, "->", client.login(username="admin", password=password))

client.force_login(User.objects.get(username="admin"))
for url in (
    "/",
    "/catalog/",
    "/imports/",
    "/imports/template/",
    "/admin/",
    "/admin/catalog/topic/",
    "/admin/questions/question/",
):
    response = client.get(url)
    text = response.content.decode("utf-8", errors="replace")
    print(
        url,
        response.status_code,
        len(text),
        "Загрузить и проверить:",
        "Загрузить и проверить" in text,
        "Скачать XLSX:",
        "Скачать XLSX" in text,
    )
