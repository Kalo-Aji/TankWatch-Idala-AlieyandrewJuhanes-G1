from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser


class RegistrationFeatureTests(TestCase):
    def test_signup_page_renders_and_creates_account(self):
        response = self.client.get(reverse("signup"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "System Administrator")

        response = self.client.post(
            reverse("signup"),
            {
                "username": "newmember",
                "email": "newmember@example.com",
                "first_name": "New",
                "last_name": "Member",
                "contact_number": "",
                "role": CustomUser.Role.MEMBER,
                "password1": "TankWatch-Test-2026!",
                "password2": "TankWatch-Test-2026!",
            },
        )

        self.assertRedirects(response, reverse("login"))
        self.assertTrue(CustomUser.objects.filter(username="newmember").exists())

    def test_public_signup_rejects_admin_role_submitted_directly(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "attemptedadmin",
                "email": "attemptedadmin@example.com",
                "first_name": "Attempted",
                "last_name": "Admin",
                "contact_number": "",
                "role": CustomUser.Role.ADMIN,
                "password1": "TankWatch-Test-2026!",
                "password2": "TankWatch-Test-2026!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["form"].errors.as_data()["role"][0].code,
            "invalid_choice",
        )
        self.assertFalse(
            CustomUser.objects.filter(username="attemptedadmin").exists()
        )

    def test_public_signup_rejects_supplier_role_submitted_directly(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "attemptedsupplier",
                "email": "attemptedsupplier@example.com",
                "first_name": "Attempted",
                "last_name": "Supplier",
                "contact_number": "",
                "role": CustomUser.Role.SUPPLIER,
                "password1": "TankWatch-Test-2026!",
                "password2": "TankWatch-Test-2026!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["form"].errors.as_data()["role"][0].code,
            "invalid_choice",
        )
        self.assertFalse(
            CustomUser.objects.filter(username="attemptedsupplier").exists()
        )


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
