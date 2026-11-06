from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.testing.helpers import create_catalog, create_question
from apps.testing.models import TestSession
from apps.testing.services import create_test_session, finalize_session, save_answer

from .models import UserQuestionProgress
from .services import (
    get_dashboard_stats,
    get_review_questions,
    get_staff_overview,
    get_staff_totals,
    get_topic_stats,
    get_weak_questions,
    next_interval_days,
    update_progress,
)

User = get_user_model()


class ProgressServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("user", password="pass12345")
        self.staff = User.objects.create_user(
            "staff",
            password="pass12345",
            is_staff=True,
        )
        self.direction, self.subject, self.topic = create_catalog()
        self.question = create_question(self.topic)

    def test_next_interval_grows(self):
        self.assertEqual(next_interval_days(0), 0)
        self.assertEqual(next_interval_days(1), 1)
        self.assertEqual(next_interval_days(2), 3)
        self.assertEqual(next_interval_days(3), 7)
        self.assertEqual(next_interval_days(4), 14)
        self.assertGreater(next_interval_days(8), next_interval_days(4))
        self.assertLessEqual(next_interval_days(50), 90)

    def test_update_progress_wrong_then_correct(self):
        update_progress(self.user, self.question, False)
        progress = UserQuestionProgress.objects.get(
            user=self.user,
            question=self.question,
        )
        self.assertEqual(progress.wrong_count, 1)
        self.assertEqual(progress.correct_streak, 0)
        self.assertTrue(progress.is_in_mistakes)
        delay = progress.next_review_at - timezone.now()
        self.assertGreater(delay, timedelta(minutes=9))
        self.assertLessEqual(delay, timedelta(minutes=10))

        for _ in range(3):
            update_progress(self.user, self.question, True)
        progress.refresh_from_db()
        self.assertEqual(progress.correct_streak, 3)
        self.assertFalse(progress.is_in_mistakes)
        self.assertEqual(progress.interval_days, 7)

    def test_mistakes_and_review_queries(self):
        update_progress(self.user, self.question, False)
        self.assertEqual(
            [row.question_id for row in get_weak_questions(self.user)],
            [self.question.pk],
        )

        progress = self.question.progress.get()
        progress.next_review_at = timezone.now() - timedelta(minutes=1)
        progress.save(update_fields=["next_review_at"])
        self.assertEqual(
            [row.question_id for row in get_review_questions(self.user)],
            [self.question.pk],
        )

        other = User.objects.create_user("other", password="pass12345")
        self.assertEqual(list(get_weak_questions(other)), [])

    def test_dashboard_stats(self):
        session = create_test_session(
            user=self.user,
            mode=TestSession.Mode.TOPIC,
            question_count=1,
            shuffle_questions=False,
            shuffle_options=False,
            topic=self.topic,
        )
        item = session.items.first()
        correct = item.question.options.get(is_correct=True)
        save_answer(session, item, [correct.pk])
        finalize_session(session)

        stats = get_dashboard_stats(self.user)
        self.assertEqual(stats["total_attempts"], 1)
        self.assertEqual(stats["correct_percent"], 100)
        self.assertEqual(len(stats["recent_sessions"]), 1)

        topic_stats = get_topic_stats(self.user)
        self.assertEqual(len(topic_stats), 1)
        self.assertEqual(topic_stats[0]["percent"], 100)
        self.assertEqual(topic_stats[0]["topic"], self.topic.name)

    def test_staff_overview_and_totals(self):
        update_progress(self.user, self.question, True)
        overview = {row.username: row for row in get_staff_overview()}
        self.assertIn("user", overview)
        self.assertIn("staff", overview)
        self.assertEqual(overview["user"].correct_percent, 0)

        totals = get_staff_totals()
        self.assertGreaterEqual(totals["users"], 2)
        self.assertEqual(totals["directions"], 1)
        self.assertEqual(totals["attempts"], 0)

    def test_report_user_is_staff_only(self):
        from django.urls import reverse

        url = reverse("report_user", args=[self.user.pk])
        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)

        self.client.force_login(self.staff)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.user.username)
        self.assertContains(response, "Личная статистика")
