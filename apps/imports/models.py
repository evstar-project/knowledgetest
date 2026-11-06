from django.conf import settings
from django.db import models


class ImportJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает проверки"
        APPLIED = "applied", "Импортирован"
        FAILED = "failed", "Ошибка"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="import_jobs",
        verbose_name="Пользователь",
    )
    original_name = models.CharField("Имя файла", max_length=255)
    file = models.FileField("Файл", upload_to="imports/%Y/%m/")
    status = models.CharField(
        "Статус",
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    rows = models.JSONField("Строки", default=list)
    errors = models.JSONField("Ошибки", default=list)
    result = models.JSONField("Результат", default=dict)
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    applied_at = models.DateTimeField("Импортирован", null=True, blank=True)

    class Meta:
        verbose_name = "Импорт вопросов"
        verbose_name_plural = "Импорт вопросов"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.original_name} — {self.get_status_display()}"

    @property
    def has_errors(self):
        return bool(self.errors)
