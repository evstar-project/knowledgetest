from apps.catalog.models import Direction, Subject, Topic
from apps.questions.models import AnswerOption, Question
from apps.questions.services import save_revision


def create_catalog(direction_name="Направление", subject_name="Предмет", topic_name="Раздел"):
    direction = Direction.objects.create(name=direction_name)
    subject = Subject.objects.create(direction=direction, name=subject_name)
    topic = Topic.objects.create(subject=subject, name=topic_name)
    return direction, subject, topic


def create_question(
    topic,
    text="Вопрос?",
    answer_type=Question.AnswerType.SINGLE,
    options=None,
    correct_indices=None,
    code="",
    explanation="Пояснение",
    tags=None,
):
    options = options or ["Вариант 1", "Вариант 2", "Вариант 3"]
    correct_indices = correct_indices if correct_indices is not None else [1]
    question = Question.objects.create(
        topic=topic,
        text=text,
        answer_type=answer_type,
        code=code,
        explanation=explanation,
    )
    AnswerOption.objects.bulk_create(
        [
            AnswerOption(
                question=question,
                text=option,
                is_correct=(index in correct_indices),
                order=index,
            )
            for index, option in enumerate(options, start=1)
        ]
    )
    if tags:
        question.tags.set(tags)
    save_revision(question, comment="Тест")
    return question
