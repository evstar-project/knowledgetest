from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.progress.models import UserQuestionProgress
from apps.questions.models import Question

from .helpers import create_catalog, create_question
from .models import TestSession
from .services import (
    create_test_session,
    finalize_session,
    save_answer,
    skip_item,
)

User = get_user_model()


class TestEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("user", password="pass12345")
        self.other = User.objects.create_user("other", password="pass12345")
        self.direction, self.subject, self.topic = create_catalog()
        self.single = create_question(
            self.topic,
            text="Один правильный?",
            options=["Неверно", "Верно", "Тоже неверно"],
            correct_indices=[2],
        )
        self.multiple = create_question(
            self.topic,
            text="Несколько правильных?",
            answer_type=Question.AnswerType.MULTIPLE,
            options=["A", "B", "C", "D"],
            correct_indices=[1, 3],
        )

    def _session(self, mode=TestSession.Mode.LEARNING, **kwargs):
        return create_test_session(
            user=self.user,
            mode=mode,
            question_count=kwargs.pop("question_count", 2),
            shuffle_questions=kwargs.pop("shuffle_questions", False),
            shuffle_options=kwargs.pop("shuffle_options", False),
            topic=self.topic,
            **kwargs,
        )

    def test_learning_mode_applies_progress_and_result(self):
        session = self._session(question_count=1)
        item = session.items.first()
        correct = item.question.options.get(is_correct=True)
        save_answer(session, item, [correct.pk])

        progress = UserQuestionProgress.objects.get(
            user=self.user,
            question=item.question,
        )
        self.assertEqual(progress.correct_streak, 1)
        self.assertEqual(progress.total_attempts, 1)
        self.assertTrue(progress.last_result)

        finalize_session(session)
        session.refresh_from_db()
        self.assertEqual(session.status, TestSession.Status.COMPLETED)
        self.assertEqual(session.correct_count, 1)
        self.assertEqual(session.score_percent, 100)

    def test_multiple_choice_requires_exact_set(self):
        session = self._session(mode=TestSession.Mode.TOPIC, question_count=1)
        item = session.items.first()
        item.question = self.multiple
        item.save(update_fields=["question"])
        options = list(self.multiple.options.all())
        correct = {option.pk for option in options if option.is_correct}

        partial = save_answer(session, item, [options[0].pk])
        self.assertFalse(partial.is_correct)

        extra = save_answer(session, item, [options[0].pk, options[1].pk, options[2].pk])
        self.assertFalse(extra.is_correct)

        exact = save_answer(session, item, [options[0].pk, options[2].pk])
        self.assertTrue(exact.is_correct)
        self.assertEqual(
            set(extra.selected_options),
            {options[0].pk, options[1].pk, options[2].pk},
        )
        self.assertEqual(set(exact.selected_options), correct)

    def test_mistakes_and_review_modes_use_progress(self):
        wrong_session = self._session(mode=TestSession.Mode.TOPIC, question_count=2)
        for item in wrong_session.items.all():
            save_answer(wrong_session, item, [])
        finalize_session(wrong_session)

        mistakes = self._session(mode=TestSession.Mode.MISTAKES, question_count=10)
        self.assertEqual(mistakes.total_questions, 2)

        progress = UserQuestionProgress.objects.filter(user=self.user)
        progress.update(next_review_at=timezone.now() - timedelta(minutes=1))
        review = self._session(mode=TestSession.Mode.REVIEW, question_count=10)
        self.assertEqual(review.total_questions, 2)

        with self.assertRaises(ValueError):
            create_test_session(
                user=self.other,
                mode=TestSession.Mode.MISTAKES,
                question_count=10,
                topic=self.topic,
            )

    def test_skip_and_time_limit(self):
        session = self._session(mode=TestSession.Mode.TOPIC, question_count=2)
        first = session.items.first()
        skip_item(session, first)
        first.refresh_from_db()
        self.assertTrue(first.is_skipped)
        self.assertFalse(first.is_answered)

        session.deadline_at = timezone.now() - timedelta(seconds=1)
        session.save(update_fields=["deadline_at"])
        self.assertTrue(session.is_expired)
        self.assertEqual(session.remaining_seconds, 0)

    def test_progress_is_applied_once_on_finalize(self):
        session = self._session(mode=TestSession.Mode.TOPIC, question_count=1)
        item = session.items.first()
        correct = item.question.options.get(is_correct=True)
        save_answer(session, item, [correct.pk])
        finalize_session(session)
        finalize_session(session)

        progress = UserQuestionProgress.objects.get(
            user=self.user,
            question=item.question,
        )
        self.assertEqual(progress.total_attempts, 1)
        self.assertEqual(progress.correct_streak, 1)

    def test_create_session_rejects_empty_scope(self):
        Question.objects.update(is_active=False)
        with self.assertRaises(ValueError):
            self._session(mode=TestSession.Mode.RANDOM)

    def test_duplicate_answer_updates_single_attempt(self):
        session = self._session(mode=TestSession.Mode.TOPIC, question_count=1)
        item = session.items.first()
        options = list(item.question.options.all())
        wrong = [option.pk for option in options if not option.is_correct][0]
        right = [option.pk for option in options if option.is_correct][0]

        save_answer(session, item, [wrong])
        save_answer(session, item, [right])
        self.assertEqual(session.attempts.count(), 1)
        self.assertTrue(session.attempts.first().is_correct)


class TestViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("user", password="pass12345")
        self.admin = User.objects.create_user(
            "admin",
            password="pass12345",
            is_staff=True,
        )
        self.direction, self.subject, self.topic = create_catalog()
        self.question = create_question(self.topic, options=["A", "B"], correct_indices=[1])

    def test_login_required(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_staff_only_pages(self):
        self.client.force_login(self.user)
        for name in ("reports", "import_upload"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn("/admin/login/", response.url)
        self.client.force_login(self.admin)
        for name in ("reports", "import_upload"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_catalog_pages_render(self):
        self.client.force_login(self.user)
        for name, args in (
            ("catalog_home", []),
            ("direction_detail", [self.direction.pk]),
            ("subject_detail", [self.subject.pk]),
            ("topic_detail", [self.topic.pk]),
        ):
            response = self.client.get(reverse(name, args=args))
            self.assertEqual(response.status_code, 200)

    def test_full_test_flow(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("test_start"),
            {
                "mode": TestSession.Mode.TOPIC,
                "direction": self.direction.pk,
                "subject": self.subject.pk,
                "topic": self.topic.pk,
                "question_count": 1,
                "shuffle_questions": "on",
                "shuffle_options": "on",
                "allow_skip": "on",
                "allow_back": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        session = TestSession.objects.get(user=self.user)
        self.assertEqual(session.total_questions, 1)

        item = session.items.first()
        correct = item.question.options.get(is_correct=True)
        response = self.client.post(
            reverse("test_run", args=[session.pk]),
            {
                "action": "answer",
                "position": item.position,
                "selected": [correct.pk],
            },
        )
        self.assertEqual(response.status_code, 302)
        response = self.client.post(
            reverse("test_run", args=[session.pk]),
            {"action": "finish", "position": item.position},
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        self.assertEqual(session.status, TestSession.Status.COMPLETED)
        self.assertEqual(session.score_percent, 100)
        response = self.client.get(reverse("test_result", args=[session.pk]))
        self.assertContains(response, "100")

    def test_user_cannot_open_other_session(self):
        session = create_test_session(
            user=self.admin,
            mode=TestSession.Mode.TOPIC,
            question_count=1,
            topic=self.topic,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("test_run", args=[session.pk]))
        self.assertEqual(response.status_code, 404)
