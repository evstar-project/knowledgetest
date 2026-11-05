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

    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, related_name="questions", verbose_name="Раздел")
    text = models.TextField("Текст вопроса")
    answer_type = models.CharField("Тип ответа", max_length=10, choices=AnswerType.choices, default=AnswerType.SINGLE)
    code = models.TextField("Фрагмент кода", blank=True)
    explanation = models.TextField("Пояснение", blank=True)
    image = models.ImageField("Изображение", upload_to="questions/", blank=True, null=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="questions", verbose_name="Теги")
    is_active = models.BooleanField("Активен", default=True)
    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Изменён", auto_now=True)

    class Meta:
        verbose_name = "Вопрос"
        verbose_name_plural = "Вопросы"
        ordering = ["topic", "id"]

    def __str__(self):
        return f"Вопрос #{self.pk}: {self.text[:70]}"

    def clean(self):
        super().clean()
        if self.pk:
            correct_count = self.options.filter(is_correct=True).count()
            if self.answer_type == self.AnswerType.SINGLE and correct_count > 1:
                raise ValidationError("Для вопроса с одним правильным ответом можно отметить только один вариант.")


class AnswerOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options", verbose_name="Вопрос")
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
        if self.is_correct and self.question_id:
            qs = AnswerOption.objects.filter(question_id=self.question_id, is_correct=True).exclude(pk=self.pk)
            if self.question.answer_type == Question.AnswerType.SINGLE and qs.exists():
                raise ValidationError("У вопроса с одним правильным ответом уже отмечен другой правильный вариант.")
