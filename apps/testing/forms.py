from django import forms

from apps.catalog.models import Direction, Subject, Topic

from .models import TestSession


class RelatedSelect(forms.Select):
    """Select с data-атрибутом родителя у каждого option для каскадной фильтрации."""

    def __init__(self, parent_attr=None, attrs=None, choices=()):
        self.parent_attr = parent_attr
        super().__init__(attrs=attrs, choices=choices)

    def create_option(
        self, name, value, label, selected, index, subindex=None, attrs=None
    ):
        option = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs
        )
        if self.parent_attr and hasattr(value, "instance"):
            parent_id = getattr(value.instance, f"{self.parent_attr}_id")
            option["attrs"][f"data-{self.parent_attr}"] = parent_id
        return option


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
        widget=RelatedSelect(parent_attr="direction"),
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
        widget=RelatedSelect(parent_attr="subject"),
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
        initial=False,
    )
    allow_back = forms.BooleanField(
        label="Разрешить возврат к предыдущим вопросам",
        required=False,
        initial=False,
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
        self.fields["subject"].label_from_instance = lambda obj: obj.name
        self.fields["topic"].label_from_instance = lambda obj: obj.name
        for _name, field in self.fields.items():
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
