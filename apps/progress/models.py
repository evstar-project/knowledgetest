from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.questions.models import Question


class UserQuestionProgress(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="question_progress",
        verbose_name="Пользователь",
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="progress",
        verbose_name="Вопрос",
    )
    correct_streak = models.PositiveIntegerField("Правильных подряд", default=0)
    wrong_count = models.PositiveIntegerField("Ошибок", default=0)
    total_attempts = models.PositiveIntegerField("Всего ответов", default=0)
    last_result = models.BooleanField("Последний ответ", null=True, blank=True)
    last_answered_at = models.DateTimeField("Последний ответ", null=True, blank=True)
    last_wrong_at = models.DateTimeField("Последняя ошибка", null=True, blank=True)
    next_review_at = models.DateTimeField("Следующее повторение", null=True, blank=True)
    interval_days = models.PositiveIntegerField("Интервал, дней", default=0)

    class Meta:
        verbose_name = "Прогресс по вопросу"
        verbose_name_plural = "Прогресс по вопросам"
        ordering = ["-wrong_count", "next_review_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "question"],
                name="unique_progress_per_user_question",
            )
        ]
        indexes = [
            models.Index(fields=["user", "next_review_at"]),
            models.Index(fields=["user", "wrong_count", "correct_streak"]),
        ]

    def __str__(self):
        return f"{self.user} — вопрос #{self.question_id}"

    @property
    def is_in_mistakes(self):
        return self.wrong_count > 0 and self.correct_streak < 3

    @property
    def is_due(self):
        return bool(self.next_review_at and self.next_review_at <= timezone.now())
