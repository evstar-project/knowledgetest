from django import forms

from apps.catalog.models import Direction, Subject, Topic

from .models import TestSession


class TestStartForm(forms.Form):
    mode = forms.ChoiceField(
        label="Режим",
        choices=TestSession.Mode.choices,
        initial=TestSession.Mode.LEARNING,
    )
    direction = forms.ModelChoiceField(
        label="Направление",
        queryset=Direction.objects.filter(is_active=True),
        required=False,
        empty_label="Все направления",
    )
    subject = forms.ModelChoiceField(
        label="Предмет",
        queryset=Subject.objects.filter(
            is_active=True,
            direction__is_active=True,
        ).select_related("direction"),
        required=False,
        empty_label="Все предметы",
    )
    topic = forms.ModelChoiceField(
        label="Раздел",
        queryset=Topic.objects.filter(
            is_active=True,
            subject__is_active=True,
            subject__direction__is_active=True,
        ).select_related("subject", "subject__direction"),
        required=False,
        empty_label="Все разделы",
    )
    question_count = forms.IntegerField(
        label="Количество вопросов",
        min_value=1,
        max_value=100,
        initial=20,
    )
    shuffle_questions = forms.BooleanField(
        label="Перемешивать вопросы",
        required=False,
        initial=True,
    )
    shuffle_options = forms.BooleanField(
        label="Перемешивать варианты ответов",
        required=False,
        initial=True,
    )
    time_limit_minutes = forms.IntegerField(
        label="Ограничение времени, минут",
        min_value=1,
        max_value=240,
        required=False,
        help_text="Оставьте пустым, если ограничение не нужно.",
    )
    allow_skip = forms.BooleanField(
        label="Разрешить пропуск вопросов",
        required=False,
        initial=True,
    )
    allow_back = forms.BooleanField(
        label="Разрешить возврат к предыдущим вопросам",
        required=False,
        initial=True,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["direction"].queryset = Direction.objects.filter(is_active=True)
        self.fields["subject"].queryset = Subject.objects.filter(
            is_active=True,
            direction__is_active=True,
        ).select_related("direction")
        self.fields["topic"].queryset = Topic.objects.filter(
            is_active=True,
            subject__is_active=True,
            subject__direction__is_active=True,
        ).select_related("subject", "subject__direction")
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "form-check-input"
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = "form-select"
            else:
                widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get("mode")
        direction = cleaned.get("direction")
        subject = cleaned.get("subject")
        topic = cleaned.get("topic")

        if mode == TestSession.Mode.TOPIC and not (direction or subject or topic):
            raise forms.ValidationError(
                "Для режима «По теме» выберите направление, предмет или раздел."
            )

        if subject and direction and subject.direction_id != direction.pk:
            raise forms.ValidationError(
                "Выбранный предмет не относится к выбранному направлению."
            )
        if topic and subject and topic.subject_id != subject.pk:
            raise forms.ValidationError(
                "Выбранный раздел не относится к выбранному предмету."
            )
        if topic and direction and topic.subject.direction_id != direction.pk:
            raise forms.ValidationError(
                "Выбранный раздел не относится к выбранному направлению."
            )
        return cleaned
