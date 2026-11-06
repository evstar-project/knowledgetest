import os

from django.conf import settings
from django.test import Client

settings.ALLOWED_HOSTS.append("testserver")

password = os.environ.get("SMOKE_ADMIN_PASSWORD")
if not password:
    raise SystemExit("Укажите SMOKE_ADMIN_PASSWORD в окружении.")

client = Client()
if not client.login(username=os.environ.get("SMOKE_ADMIN_USER", "admin"), password=password):
    raise SystemExit("Не удалось войти под администратором.")

for url in [
    "/",
    "/catalog/",
    "/tests/start/",
    "/tests/history/",
    "/mistakes/",
    "/review/",
    "/reports/",
    "/imports/",
    "/imports/template/",
    "/accounts/profile/",
    "/accounts/password/",
    "/health/",
]:
    response = client.get(url)
    print(f"{response.status_code} {url}")
