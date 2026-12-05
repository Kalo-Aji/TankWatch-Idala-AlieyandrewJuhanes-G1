from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser


class RegistrationFeatureTests(TestCase):
    def test_signup_page_renders_and_creates_account(self):
        response = self.client.get(reverse("signup"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "System Administrator")
        self.assertNotContains(response, "Assigned Operational Role")
        self.assertNotIn("role", response.context["form"].fields)

        response = self.client.post(
            reverse("signup"),
            {
                "username": "newmember",
                "email": "newmember@example.com",
                "first_name": "New",
                "last_name": "Member",
                "contact_number": "",
                "password1": "TankWatch-Test-2026!",
                "password2": "TankWatch-Test-2026!",
            },
        )

        self.assertRedirects(response, reverse("login"))
        user = CustomUser.objects.get(username="newmember")
        self.assertEqual(user.role, CustomUser.Role.MEMBER)

    def test_public_signup_always_creates_member_when_role_is_submitted(self):
        cache.clear()
        elevated_roles = (
            "ADMIN",
            "OPERATOR",
            "SUPPLIER",
            "DRIVER",
            "STUDENT",
        )

        for index, role in enumerate(elevated_roles, start=1):
            username = f"attemptedrole{index}"
            with self.subTest(role=role):
                response = self.client.post(
                    reverse("signup"),
                    {
                        "username": username,
                        "email": f"{username}@example.com",
                        "first_name": "Attempted",
                        "last_name": "Role",
                        "contact_number": "",
                        "role": role,
                        "password1": "TankWatch-Test-2026!",
                        "password2": "TankWatch-Test-2026!",
                    },
                    REMOTE_ADDR=f"192.0.2.{index}",
                )

                self.assertRedirects(response, reverse("login"))
                user = CustomUser.objects.get(username=username)
                self.assertEqual(user.role, CustomUser.Role.MEMBER)
                self.assertFalse(user.is_staff)
                self.assertFalse(user.is_superuser)


class RegistrationHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.signup_url = reverse("signup")
        self.login_url = reverse("login")

    def tearDown(self):
        cache.clear()

    def _valid_payload(self, **overrides):
        payload = {
            "username": "newmember",
            "email": "newmember@example.com",
            "first_name": "New",
            "last_name": "Member",
            "contact_number": "+15551234567",
            "password1": "Secure-Test-Password-2026!",
            "password2": "Secure-Test-Password-2026!",
        }
        payload.update(overrides)
        return payload

    def test_signup_rejects_duplicate_username_and_email_case_insensitive(self):
        CustomUser.objects.create_user(
            username="ExistingUser",
            email="existing@example.com",
            password="Secure-Test-Password-2026!",
        )

        response = self.client.post(
            self.signup_url,
            self._valid_payload(
                username="existinguser",
                email="EXISTING@EXAMPLE.COM",
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This username is already taken.")
        self.assertContains(response, "This email address is already registered.")
        self.assertEqual(CustomUser.objects.count(), 1)

    def test_signup_throttles_repeated_attempts(self):
        for i in range(5):
            self.client.post(
                self.signup_url,
                self._valid_payload(
                    username=f"user{i}",
                    email=f"user{i}@example.com",
                    password2="Mismatch-Password!",
                ),
            )

        response = self.client.post(
            self.signup_url,
            self._valid_payload(username="blockeduser", email="blocked@example.com"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Too many registration attempts.")
        self.assertFalse(CustomUser.objects.filter(username="blockeduser").exists())

    def test_signup_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(self.signup_url, self._valid_payload())

        self.assertEqual(response.status_code, 403)
        self.assertFalse(CustomUser.objects.filter(username="newmember").exists())

    def test_authenticated_user_is_redirected_from_signup(self):
        user = CustomUser.objects.create_user(
            username="loggedin",
            password="Secure-Test-Password-2026!",
        )
        self.client.force_login(user)

        response = self.client.get(self.signup_url)
        self.assertRedirects(
            response,
            reverse("dashboard_dispatch"),
            fetch_redirect_response=False,
        )
