from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Direction, Subject, Topic
from apps.questions.models import Question


class TestSession(models.Model):
    class Mode(models.TextChoices):
        LEARNING = "learning", "Обучение"
        TOPIC = "topic", "По теме"
        RANDOM = "random", "Случайный тест"
        MISTAKES = "mistakes", "Работа над ошибками"
        REVIEW = "review", "Повторение"

    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "В процессе"
        COMPLETED = "completed", "Завершён"
        ABANDONED = "abandoned", "Прерван"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="test_sessions",
        verbose_name="Пользователь",
    )
    mode = models.CharField("Режим", max_length=20, choices=Mode.choices)
    status = models.CharField(
        "Статус",
        max_length=20,
        choices=Status.choices,
        default=Status.IN_PROGRESS,
    )
    direction = models.ForeignKey(
        Direction,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="test_sessions",
        verbose_name="Направление",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="test_sessions",
        verbose_name="Предмет",
    )
    topic = models.ForeignKey(
        Topic,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="test_sessions",
        verbose_name="Раздел",
    )

    question_count = models.PositiveIntegerField("Запрошено вопросов", default=20)
    shuffle_questions = models.BooleanField("Перемешивать вопросы", default=True)
    shuffle_options = models.BooleanField("Перемешивать варианты", default=True)
    time_limit_minutes = models.PositiveIntegerField(
        "Ограничение времени, минут",
        null=True,
        blank=True,
    )
    allow_skip = models.BooleanField("Разрешить пропуск", default=True)
    allow_back = models.BooleanField("Разрешить возврат", default=True)

    started_at = models.DateTimeField("Начато", auto_now_add=True)
    deadline_at = models.DateTimeField("Дедлайн", null=True, blank=True)
    finished_at = models.DateTimeField("Завершено", null=True, blank=True)
    updated_at = models.DateTimeField("Изменено", auto_now=True)

    total_questions = models.PositiveIntegerField("Всего вопросов", default=0)
    answered_count = models.PositiveIntegerField("Отвечено", default=0)
    correct_count = models.PositiveIntegerField("Правильно", default=0)
    score_percent = models.DecimalField(
        "Результат, %",
        max_digits=5,
        decimal_places=2,
        default=0,
    )
    current_position = models.PositiveIntegerField("Текущая позиция", default=1)

    class Meta:
        verbose_name = "Тестирование"
        verbose_name_plural = "Тестирования"
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["user", "-started_at"]),
        ]

    def __str__(self):
        return f"{self.get_mode_display()} от {self.started_at:%d.%m.%Y %H:%M}"

    def get_absolute_url(self):
        return reverse("test_run", args=[self.pk])

    @property
    def is_expired(self):
        return bool(self.deadline_at and timezone.now() >= self.deadline_at)

    @property
    def remaining_seconds(self):
        if not self.deadline_at:
            return None
        return max(0, int((self.deadline_at - timezone.now()).total_seconds()))

    @property
    def duration_seconds(self):
        end = self.finished_at or timezone.now()
        return max(0, int((end - self.started_at).total_seconds()))

    @property
    def duration_display(self):
        minutes, seconds = divmod(self.duration_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours} ч {minutes} мин"
        if minutes:
            return f"{minutes} мин {seconds} с"
        return f"{seconds} с"

    @property
    def scope_label(self):
        if self.topic_id:
            return str(self.topic)
        if self.subject_id:
            return str(self.subject)
        if self.direction_id:
            return str(self.direction)
        return "Весь каталог"

    @property
    def scope_name(self):
        """Название области без цепочки родителей (только раздел/предмет/направление)."""
        if self.topic_id:
            return self.topic.name
        if self.subject_id:
            return self.subject.name
        if self.direction_id:
            return self.direction.name
        return "Весь каталог"

    @property
    def answered_items(self):
        return self.items.exclude(answered_at=None)

    @property
    def unanswered_items(self):
        return self.items.filter(answered_at=None)


class TestItem(models.Model):
    session = models.ForeignKey(
        TestSession,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Тестирование",
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="test_items",
        verbose_name="Вопрос",
    )
    position = models.PositiveIntegerField("Позиция")
    option_order = models.JSONField("Порядок вариантов", default=list)
    snapshot = models.JSONField("Снимок вопроса", default=dict)
    selected_options = models.JSONField("Выбранные варианты", default=list)
    is_answered = models.BooleanField("Отвечен", default=False)
    is_skipped = models.BooleanField("Пропущен", default=False)
    is_correct = models.BooleanField("Правильно", null=True, blank=True)
    answered_at = models.DateTimeField("Отвечен в", null=True, blank=True)
    progress_applied = models.BooleanField("Прогресс учтён", default=False)

    class Meta:
        verbose_name = "Вопрос теста"
        verbose_name_plural = "Вопросы теста"
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "question"],
                name="unique_question_per_session",
            ),
            models.UniqueConstraint(
                fields=["session", "position"],
                name="unique_position_per_session",
            ),
        ]

    def __str__(self):
        question_text = (
            str(self.question) if self.question_id else self.snapshot.get("text", "")
        )
        return f"#{self.position} {question_text}"

    @property
    def correct_options(self):
        return [
            option
            for option in self.snapshot.get("options", [])
            if option.get("is_correct")
        ]

    @property
    def selected_option_objects(self):
        selected = set(self.selected_options or [])
        return [
            option
            for option in self.snapshot.get("options", [])
            if option.get("id") in selected
        ]


class QuestionAttempt(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="question_attempts",
        verbose_name="Пользователь",
    )
    session = models.ForeignKey(
        TestSession,
        on_delete=models.CASCADE,
        related_name="attempts",
        verbose_name="Тестирование",
    )
    item = models.OneToOneField(
        TestItem,
        on_delete=models.CASCADE,
        related_name="attempt",
        verbose_name="Вопрос теста",
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attempts",
        verbose_name="Вопрос",
    )
    selected_options = models.JSONField("Выбранные варианты", default=list)
    is_correct = models.BooleanField("Правильно")
    snapshot = models.JSONField("Снимок вопроса", default=dict)
    answered_at = models.DateTimeField("Ответ дан", auto_now_add=True)
    updated_at = models.DateTimeField("Изменён", auto_now=True)

    class Meta:
        verbose_name = "Ответ на вопрос"
        verbose_name_plural = "Ответы на вопросы"
        ordering = ["-answered_at"]
        indexes = [
            models.Index(fields=["user", "-answered_at"]),
            models.Index(fields=["question", "is_correct"]),
            models.Index(fields=["session", "is_correct"]),
        ]

    def __str__(self):
        return f"{self.user} — {self.question_id}: {'верно' if self.is_correct else 'ошибка'}"
