from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.catalog.models import Topic


class Tag(models.Model):
    name = models.CharField("Название тега", max_length=50, unique=True)

    class Meta:
        verbose_name = "Тег"
        verbose_name_plural = "Теги"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Question(models.Model):
    class AnswerType(models.TextChoices):
        SINGLE = "single", "Один правильный ответ"
        MULTIPLE = "multiple", "Несколько правильных ответов"

    topic = models.ForeignKey(
        Topic,
        on_delete=models.PROTECT,
        related_name="questions",
        verbose_name="Раздел",
    )
    text = models.TextField("Текст вопроса")
    answer_type = models.CharField(
        "Тип ответа",
        max_length=10,
        choices=AnswerType.choices,
        default=AnswerType.SINGLE,
    )
    code = models.TextField("Фрагмент кода", blank=True)
    explanation = models.TextField("Пояснение", blank=True)
    image = models.ImageField(
        "Изображение",
        upload_to="questions/",
        blank=True,
        null=True,
    )
    tags = models.ManyToManyField(
        Tag,
        blank=True,
        related_name="questions",
        verbose_name="Теги",
    )
    is_active = models.BooleanField("Активен", default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_questions",
        verbose_name="Создал",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_questions",
        verbose_name="Изменил",
    )
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Изменён", auto_now=True)

    class Meta:
        verbose_name = "Вопрос"
        verbose_name_plural = "Вопросы"
        ordering = ["topic", "id"]
        indexes = [
            models.Index(fields=["topic", "is_active"]),
            models.Index(fields=["answer_type", "is_active"]),
        ]

    def __str__(self):
        return f"Вопрос #{self.pk}: {self.text[:70]}"

    def clean(self):
        super().clean()
        if not self.text or not self.text.strip():
            raise ValidationError({"text": "Введите текст вопроса."})
        if not self.pk:
            return

        options = list(self.options.all())
        if not options:
            return

        correct_count = sum(1 for option in options if option.is_correct)
        if self.answer_type == self.AnswerType.SINGLE and correct_count > 1:
            raise ValidationError(
                "Для вопроса с одним правильным ответом можно отметить только один вариант."
            )
        if self.answer_type == self.AnswerType.MULTIPLE and correct_count < 2:
            raise ValidationError(
                "Для вопроса с несколькими правильными ответами отметьте минимум два варианта."
            )
        if len(options) < 2:
            raise ValidationError("У вопроса должно быть минимум два варианта ответа.")


class AnswerOption(models.Model):
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="options",
        verbose_name="Вопрос",
    )
    text = models.CharField("Текст варианта", max_length=500)
    is_correct = models.BooleanField("Правильный ответ", default=False)
    order = models.PositiveSmallIntegerField("Порядок", default=0)

    class Meta:
        verbose_name = "Вариант ответа"
        verbose_name_plural = "Варианты ответов"
        ordering = ["order", "id"]

    def __str__(self):
        return self.text[:100]

    def clean(self):
        super().clean()
        if not self.text or not self.text.strip():
            raise ValidationError({"text": "Введите текст варианта ответа."})
        if self.is_correct and self.question_id:
            qs = AnswerOption.objects.filter(
                question_id=self.question_id,
                is_correct=True,
            ).exclude(pk=self.pk)
            if self.question.answer_type == Question.AnswerType.SINGLE and qs.exists():
                raise ValidationError(
                    "У вопроса с одним правильным ответом уже отмечен другой правильный вариант."
                )


class QuestionRevision(models.Model):
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="revisions",
        verbose_name="Вопрос",
    )
    editor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="question_revisions",
        verbose_name="Редактор",
    )
    snapshot = models.JSONField("Снимок", default=dict)
    comment = models.CharField("Комментарий", max_length=255, blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Версия вопроса"
        verbose_name_plural = "История изменений вопросов"
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["question", "-created_at"])]

    def __str__(self):
        return f"Версия вопроса #{self.question_id} от {self.created_at:%d.%m.%Y %H:%M}"
