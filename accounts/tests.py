from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser


class AuthenticationHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user(
            username="member",
            password="Secure-Test-Password-2026!",
        )
        self.login_url = reverse("login")
        self.logout_url = reverse("logout")

    def tearDown(self):
        cache.clear()

    def test_login_rejects_invalid_credentials_with_generic_error(self):
        response = self.client.post(
            self.login_url,
            {"username": "member", "password": "incorrect-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid username or password.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_throttles_repeated_failed_attempts(self):
        for _ in range(5):
            self.client.post(
                self.login_url,
                {"username": "member", "password": "incorrect-password"},
            )

        response = self.client.post(
            self.login_url,
            {"username": "member", "password": "Secure-Test-Password-2026!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Too many unsuccessful sign-in attempts.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_successful_login_redirects_and_clears_failed_attempts(self):
        for _ in range(2):
            self.client.post(
                self.login_url,
                {"username": "member", "password": "incorrect-password"},
            )

        response = self.client.post(
            self.login_url,
            {"username": "member", "password": "Secure-Test-Password-2026!"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard_dispatch"))
        self.assertIn("_auth_user_id", self.client.session)

    def test_login_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(
            self.login_url,
            {"username": "member", "password": "Secure-Test-Password-2026!"},
        )

        self.assertEqual(response.status_code, 403)

    def test_logout_rejects_get_and_accepts_post(self):
        self.client.force_login(self.user)

        response = self.client.get(self.logout_url)
        self.assertEqual(response.status_code, 405)
        self.assertTrue(self.client.session.get("_auth_user_id"))

        response = self.client.post(self.logout_url)
        self.assertRedirects(response, self.login_url)
        self.assertNotIn("_auth_user_id", self.client.session)
