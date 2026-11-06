from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog.models import Direction, Subject, Topic
from apps.questions.models import AnswerOption, Question, Tag
from apps.questions.services import save_revision

User = get_user_model()

CATALOG = {
    "Программирование": {
        "Python": {
            "Основы синтаксиса": [
                {
                    "text": "Что выведет следующий код?",
                    "code": "numbers = [1, 2, 3]\nnumbers.append([4, 5])\nprint(len(numbers))",
                    "answer_type": "single",
                    "options": [
                        ("3", False),
                        ("4", True),
                        ("5", False),
                        ("6", False),
                    ],
                    "explanation": "append добавляет один элемент — список [4, 5]. Итоговая длина списка равна 4.",
                    "tags": ["python", "списки"],
                },
                {
                    "text": "Какие типы данных в Python являются изменяемыми?",
                    "answer_type": "multiple",
                    "options": [
                        ("list", True),
                        ("tuple", False),
                        ("dict", True),
                        ("str", False),
                    ],
                    "explanation": "Списки и словари изменяемы, кортежи и строки — нет.",
                    "tags": ["python", "типы данных"],
                },
                {
                    "text": "Какой оператор используется для проверки равенства значений?",
                    "answer_type": "single",
                    "options": [
                        ("=", False),
                        ("==", True),
                        ("is", False),
                        ("===", False),
                    ],
                    "explanation": "Оператор == сравнивает значения, а is сравнивает идентичность объектов.",
                    "tags": ["python", "операторы"],
                },
                {
                    "text": "Что делает конструкция try/except?",
                    "answer_type": "single",
                    "options": [
                        ("Прерывает выполнение программы", False),
                        ("Обрабатывает исключения", True),
                        ("Создаёт цикл", False),
                        ("Объявляет функцию", False),
                    ],
                    "explanation": "try/except позволяет перехватить и обработать исключение.",
                    "tags": ["python", "исключения"],
                },
            ],
            "ООП": [
                {
                    "text": "Какой метод вызывается при создании нового экземпляра класса?",
                    "answer_type": "single",
                    "options": [
                        ("__new__", False),
                        ("__init__", True),
                        ("__call__", False),
                        ("__str__", False),
                    ],
                    "explanation": "Метод __init__ инициализирует уже созданный экземпляр.",
                    "tags": ["python", "ооп"],
                },
                {
                    "text": "Что описывает принцип инкапсуляции?",
                    "answer_type": "single",
                    "options": [
                        ("Сокрытие внутреннего состояния и доступ через интерфейс", True),
                        ("Создание подклассов", False),
                        ("Замену одного объекта другим", False),
                        ("Автоматическое удаление объектов", False),
                    ],
                    "explanation": "Инкапсуляция объединяет данные и методы и ограничивает прямой доступ к внутреннему состоянию.",
                    "tags": ["ооп"],
                },
                {
                    "text": "Какие утверждения о наследовании в Python верны?",
                    "answer_type": "multiple",
                    "options": [
                        ("Класс может наследоваться от нескольких классов", True),
                        ("Наследование всегда обязательно", False),
                        ("Подкласс может переопределять методы", True),
                        ("super() позволяет обратиться к родительскому классу", True),
                    ],
                    "explanation": "Python поддерживает множественное наследование, переопределение методов и super().",
                    "tags": ["python", "ооп"],
                },
            ],
            "Работа с базами данных": [
                {
                    "text": "Какой оператор SQL выбирает данные из таблицы?",
                    "answer_type": "single",
                    "options": [
                        ("INSERT", False),
                        ("SELECT", True),
                        ("UPDATE", False),
                        ("DELETE", False),
                    ],
                    "explanation": "SELECT используется для чтения данных.",
                    "tags": ["sql"],
                },
                {
                    "text": "Что делает команда JOIN в SQL?",
                    "answer_type": "single",
                    "options": [
                        ("Объединяет строки двух таблиц по условию", True),
                        ("Удаляет таблицу", False),
                        ("Создаёт индекс", False),
                        ("Меняет тип колонки", False),
                    ],
                    "explanation": "JOIN соединяет данные из нескольких таблиц по связанным полям.",
                    "tags": ["sql", "join"],
                },
            ],
        },
        "JavaScript": {
            "Основы языка": [
                {
                    "text": "Какой оператор используется для строгого сравнения в JavaScript?",
                    "answer_type": "single",
                    "options": [
                        ("==", False),
                        ("===", True),
                        ("=", False),
                        ("!=", False),
                    ],
                    "explanation": "=== сравнивает значения без приведения типов.",
                    "tags": ["javascript"],
                },
                {
                    "text": "Что вернёт выражение typeof null?",
                    "answer_type": "single",
                    "options": [
                        ("null", False),
                        ("object", True),
                        ("undefined", False),
                        ("boolean", False),
                    ],
                    "explanation": "Историческая особенность JavaScript: typeof null возвращает object.",
                    "tags": ["javascript"],
                },
            ],
        },
    },
    "Фундамент IT": {
        "Quality assurance": {
            "ISTQB Glossary": [
                {
                    "text": "Что такое регрессионное тестирование?",
                    "answer_type": "single",
                    "options": [
                        ("Проверка, что изменения не сломали существующую функциональность", True),
                        ("Тестирование только новой функциональности", False),
                        ("Тестирование производительности", False),
                        ("Проверка документации", False),
                    ],
                    "explanation": "Регрессионное тестирование ищет побочные эффекты изменений.",
                    "tags": ["qa", "istqb"],
                },
                {
                    "text": "Какие виды тестирования относятся к функциональным?",
                    "answer_type": "multiple",
                    "options": [
                        ("Модульное тестирование", True),
                        ("Интеграционное тестирование", True),
                        ("Тестирование удобства использования", False),
                        ("Системное тестирование", True),
                    ],
                    "explanation": "Функциональные виды проверяют поведение системы; удобство использования — нефункциональное.",
                    "tags": ["qa", "istqb"],
                },
                {
                    "text": "Что означает аббревиатура ISTQB?",
                    "answer_type": "single",
                    "options": [
                        ("International Software Testing Qualifications Board", True),
                        ("International System Testing Quality Bureau", False),
                        ("Information Security Testing Quality Base", False),
                        ("Integrated Software Test Quality Board", False),
                    ],
                    "explanation": "Это международный совет по сертификации специалистов в области тестирования.",
                    "tags": ["qa", "istqb"],
                },
                {
                    "text": "Что такое тест-кейс?",
                    "answer_type": "single",
                    "options": [
                        ("Набор условий и шагов для проверки поведения системы", True),
                        ("Список всех дефектов проекта", False),
                        ("Документ с требованиями заказчика", False),
                        ("Инструмент автоматизации", False),
                    ],
                    "explanation": "Тест-кейс описывает предусловия, шаги и ожидаемый результат.",
                    "tags": ["qa", "istqb"],
                },
            ],
        },
    },
}


class Command(BaseCommand):
    help = "Создаёт демонстрационный каталог, вопросы и тестового пользователя."

    @transaction.atomic
    def handle(self, *args, **options):
        created_questions = 0
        for direction_name, subjects in CATALOG.items():
            direction, _ = Direction.objects.get_or_create(
                name=direction_name,
                defaults={"description": f"Демонстрационное направление «{direction_name}»."},
            )
            for subject_name, topics in subjects.items():
                subject, _ = Subject.objects.get_or_create(
                    direction=direction,
                    name=subject_name,
                    defaults={"description": f"Демонстрационный предмет «{subject_name}»."},
                )
                for topic_name, questions in topics.items():
                    topic, _ = Topic.objects.get_or_create(
                        subject=subject,
                        name=topic_name,
                        defaults={"description": f"Демонстрационный раздел «{topic_name}»."},
                    )
                    for data in questions:
                        if Question.objects.filter(topic=topic, text=data["text"]).exists():
                            continue
                        question = Question.objects.create(
                            topic=topic,
                            text=data["text"],
                            code=data.get("code", ""),
                            answer_type=data["answer_type"],
                            explanation=data.get("explanation", ""),
                        )
                        AnswerOption.objects.bulk_create(
                            [
                                AnswerOption(
                                    question=question,
                                    text=text,
                                    is_correct=is_correct,
                                    order=index,
                                )
                                for index, (text, is_correct) in enumerate(
                                    data["options"],
                                    start=1,
                                )
                            ]
                        )
                        tags = []
                        for tag_name in data.get("tags", []):
                            tag, _ = Tag.objects.get_or_create(name=tag_name)
                            tags.append(tag)
                        if tags:
                            question.tags.set(tags)
                        save_revision(question, comment="Демонстрационные данные")
                        created_questions += 1

        demo, created = User.objects.get_or_create(
            username="demo",
            defaults={
                "email": "demo@example.com",
                "first_name": "Демо",
                "last_name": "Пользователь",
            },
        )
        if created:
            demo.set_password("Demo12345!")
            demo.save(update_fields=["password"])

        self.stdout.write(
            self.style.SUCCESS(
                f"Демо-данные готовы. Добавлено вопросов: {created_questions}. "
                f"Пользователь demo: {'создан' if created else 'уже существует'}."
            )
        )
