from accounts.features.authentication.tests import (
    AuthenticationFeatureTests,
    AuthenticationHardeningTests,
)
from accounts.features.profile.tests import ProfileFeatureTests
from accounts.features.registration.tests import (
    RegistrationFeatureTests,
    RegistrationHardeningTests,
)

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from accounts.features.user_management.forms import (
    AdminUserCreationForm,
    AdminUserEditForm,
)
from accounts.models import CustomUser, Supplier
from dashboard.features.member_dashboard.models import LPGProduct, MemberTank


class ProfileHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = CustomUser.objects.create_user(
            username="member",
            email="member@example.com",
            first_name="Jane",
            last_name="Doe",
            role=CustomUser.Role.MEMBER,
            password="Secure-Test-Password-2026!",
        )
        self.other_user = CustomUser.objects.create_user(
            username="other",
            email="other@example.com",
            password="Secure-Test-Password-2026!",
        )
        self.supplier_record = Supplier.objects.get(supplier_name="Solane")
        self.product = LPGProduct.objects.get(
            supplier=self.supplier_record,
            product_name="Solane",
            tank_size=MemberTank.TankSize.MEDIUM,
        )
        MemberTank.objects.create(
            user=self.user,
            tank_size=MemberTank.TankSize.MEDIUM,
            lpg_brand="Solane",
            product=self.product,
            setup_complete=True,
        )
        self.profile_url = reverse("profile")
        self.login_url = reverse("login")

    def tearDown(self):
        cache.clear()

    def _valid_payload(self, **overrides):
        payload = {
            "first_name": "Updated",
            "last_name": "Member",
            "email": "member@example.com",
            "contact_number": "+15550001111",
            "product": self.product.pk,
        }
        payload.update(overrides)
        return payload

    def test_profile_requires_authentication(self):
        response = self.client.get(self.profile_url)
        self.assertRedirects(
            response,
            f"{self.login_url}?next={self.profile_url}",
            fetch_redirect_response=False,
        )

    def test_profile_post_requires_authentication(self):
        response = self.client.post(
            self.profile_url,
            self._valid_payload(first_name="Unauthenticated"),
        )

        self.assertRedirects(
            response,
            f"{self.login_url}?next={self.profile_url}",
            fetch_redirect_response=False,
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Jane")

    def test_profile_rejects_mass_assignment_of_privileged_fields(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.profile_url,
            self._valid_payload(
                role=CustomUser.Role.ADMIN,
                is_staff="true",
                is_superuser="true",
                is_active="false",
                username="hijacked",
            ),
        )

        self.assertRedirects(response, self.profile_url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "member")
        self.assertEqual(self.user.role, CustomUser.Role.MEMBER)
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)
        self.assertTrue(self.user.is_active)

    def test_driver_cannot_change_supplier_through_profile_submission(self):
        petron_supplier = Supplier.objects.get(supplier_name="Petron")
        supplier = CustomUser.objects.create_user(
            username="petron",
            role=CustomUser.Role.SUPPLIER,
            supplier=petron_supplier,
        )
        other_supplier = CustomUser.objects.create_user(
            username="solane",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=petron_supplier,
        )
        self.client.force_login(driver)

        response = self.client.post(
            self.profile_url,
            self._valid_payload(
                email="driver@example.com",
                created_by=other_supplier.pk,
            ),
        )

        self.assertRedirects(response, self.profile_url)
        driver.refresh_from_db()
        self.assertEqual(driver.created_by, supplier)

    def test_admin_forms_do_not_create_or_promote_unassociated_drivers(self):
        creation_form = AdminUserCreationForm(
            data={
                "username": "new-driver",
                "email": "new-driver@example.com",
                "first_name": "New",
                "last_name": "Driver",
                "contact_number": "",
                "role": CustomUser.Role.DRIVER,
                "password1": "Secure-Test-Password-2026!",
                "password2": "Secure-Test-Password-2026!",
            }
        )
        self.assertFalse(creation_form.is_valid())
        self.assertIn("supplier", creation_form.errors)

        edit_form = AdminUserEditForm(
            data={
                "username": self.user.username,
                "email": self.user.email,
                "first_name": self.user.first_name,
                "last_name": self.user.last_name,
                "contact_number": self.user.contact_number,
                "role": CustomUser.Role.DRIVER,
                "is_active": "on",
            },
            instance=self.user,
        )
        self.assertFalse(edit_form.is_valid())
        self.assertIn("supplier", edit_form.errors)

    def test_profile_does_not_allow_targeting_another_users_id(self):
        self.client.force_login(self.user)

        response = self.client.post(
            f"{self.profile_url}{self.other_user.pk}/",
            self._valid_payload(email="changed@example.com"),
        )

        self.assertEqual(response.status_code, 404)
        self.other_user.refresh_from_db()
        self.assertEqual(self.other_user.email, "other@example.com")

    def test_profile_rejects_duplicate_email_case_insensitive(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.profile_url,
            self._valid_payload(email="OTHER@EXAMPLE.COM"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "This email address is already in use by another account.",
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "member@example.com")

    def test_profile_throttles_repeated_attempts(self):
        self.client.force_login(self.user)
        for _ in range(5):
            self.client.post(
                self.profile_url,
                self._valid_payload(email="OTHER@EXAMPLE.COM"),
            )

        response = self.client.post(
            self.profile_url,
            self._valid_payload(first_name="Blocked"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Too many profile update attempts.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Jane")

    def test_successful_profile_updates_do_not_consume_failure_limit(self):
        self.client.force_login(self.user)

        for attempt in range(6):
            response = self.client.post(
                self.profile_url,
                self._valid_payload(first_name=f"Updated{attempt}"),
            )
            self.assertRedirects(response, self.profile_url)

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated5")

    def test_profile_rejects_blank_names_and_normalizes_contact_number(self):
        self.client.force_login(self.user)
        response = self.client.post(
            self.profile_url,
            self._valid_payload(first_name="   ", contact_number="  +15550002222  "),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "First name is required.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Jane")

        response = self.client.post(
            self.profile_url,
            self._valid_payload(contact_number="  +15550002222  "),
        )
        self.assertRedirects(response, self.profile_url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.contact_number, "+15550002222")

    def test_profile_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(
            self.profile_url,
            self._valid_payload(first_name="NoCsrf"),
        )

        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Jane")

    def test_database_rejects_case_insensitive_duplicate_emails(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CustomUser.objects.create_user(
                    username="duplicate-email",
                    email=self.user.email.upper(),
                    password="Secure-Test-Password-2026!",
                )

    def test_database_rejects_invalid_user_roles(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CustomUser.objects.create_user(
                    username="invalid-role",
                    role="UNKNOWN",
                )


__all__ = [
    "AuthenticationFeatureTests",
    "AuthenticationHardeningTests",
    "ProfileFeatureTests",
    "ProfileHardeningTests",
    "RegistrationFeatureTests",
    "RegistrationHardeningTests",
]
