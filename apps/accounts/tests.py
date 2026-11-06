from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AccountViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "user",
            password="old-pass-12345",
            email="user@example.com",
        )

    def test_login_page_is_public(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Самостоятельная регистрация отключена")

    def test_login_and_logout(self):
        response = self.client.post(
            reverse("login"),
            {"username": "user", "password": "old-pass-12345"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("dashboard"))
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)

        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(reverse("profile")).status_code, 302)

    def test_profile_requires_login(self):
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_password_change(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "old-pass-12345",
                "new_password1": "new-pass-12345",
                "new_password2": "new-pass-12345",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("new-pass-12345"))

    def test_registration_url_does_not_exist(self):
        response = self.client.get("/accounts/register/")
        self.assertEqual(response.status_code, 404)
