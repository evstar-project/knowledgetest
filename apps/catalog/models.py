from django.db import models
from django.urls import reverse


class Direction(models.Model):
    name = models.CharField("Название направления", max_length=150, unique=True)
    description = models.TextField("Описание", blank=True)
    is_active = models.BooleanField("Активно", default=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    updated_at = models.DateTimeField("Изменено", auto_now=True)

    class Meta:
        verbose_name = "Направление"
        verbose_name_plural = "Направления"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("direction_detail", args=[self.pk])


class Subject(models.Model):
    direction = models.ForeignKey(
        Direction,
        on_delete=models.PROTECT,
        related_name="subjects",
        verbose_name="Направление",
    )
    name = models.CharField("Название предмета", max_length=150)
    description = models.TextField("Описание", blank=True)
    is_active = models.BooleanField("Активен", default=True)
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Изменён", auto_now=True)

    class Meta:
        verbose_name = "Предмет"
        verbose_name_plural = "Предметы"
        ordering = ["direction__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["direction", "name"],
                name="unique_subject_per_direction",
            )
        ]

    def __str__(self):
        return f"{self.direction} → {self.name}"

    def get_absolute_url(self):
        return reverse("subject_detail", args=[self.pk])


class Topic(models.Model):
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="topics",
        verbose_name="Предмет",
    )
    name = models.CharField("Название раздела", max_length=150)
    description = models.TextField("Описание", blank=True)
    is_active = models.BooleanField("Активен", default=True)
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Изменён", auto_now=True)

    class Meta:
        verbose_name = "Раздел"
        verbose_name_plural = "Разделы"
        ordering = ["subject__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["subject", "name"],
                name="unique_topic_per_subject",
            )
        ]

    def __str__(self):
        return f"{self.subject} → {self.name}"

    def get_absolute_url(self):
        return reverse("topic_detail", args=[self.pk])
