from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse

from accounts.models import CustomUser
from dashboard.views import server_error


class RoleDashboardHardeningTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            username="admin",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.ADMIN,
        )
        self.operator = CustomUser.objects.create_user(
            username="operator",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.OPERATOR,
        )
        self.member = CustomUser.objects.create_user(
            username="member",
            email="member@example.com",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.MEMBER,
        )
        self.other_member = CustomUser.objects.create_user(
            username="other",
            email="other@example.com",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.MEMBER,
        )

    def _admin_create_payload(self, **overrides):
        payload = {
            "username": "newoperator",
            "email": "newoperator@example.com",
            "first_name": "New",
            "last_name": "Operator",
            "contact_number": "",
            "role": CustomUser.Role.OPERATOR,
            "password1": "Secure-New-Password-2026!",
            "password2": "Secure-New-Password-2026!",
        }
        payload.update(overrides)
        return payload

    def _admin_update_payload(self, user, **overrides):
        payload = {
            "username": user.username,
            "email": user.email or f"{user.username}@example.com",
            "first_name": "Updated",
            "last_name": "Account",
            "contact_number": user.contact_number,
            "role": user.role,
            "is_active": "on",
        }
        payload.update(overrides)
        return payload

    def test_dashboard_dispatch_routes_each_role(self):
        cases = (
            (self.admin, "admin_dashboard"),
            (self.operator, "operator_dashboard"),
            (self.member, "member_dashboard"),
        )
        for user, route_name in cases:
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.get(reverse("dashboard_dispatch"))
                self.assertRedirects(
                    response,
                    reverse(route_name),
                    fetch_redirect_response=False,
                )

    def test_role_dashboards_require_login(self):
        dashboard_urls = (
            "admin_dashboard",
            "operator_dashboard",
            "member_dashboard",
        )
        for route_name in dashboard_urls:
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response["Location"].startswith(reverse("login")))

    def test_each_role_is_blocked_from_other_role_dashboards(self):
        self.client.force_login(self.member)
        member_to_operator = self.client.get(reverse("operator_dashboard"))
        member_to_admin = self.client.get(reverse("admin_dashboard"))
        self.client.force_login(self.operator)
        operator_to_member = self.client.get(reverse("member_dashboard"))

        for response in (member_to_operator, member_to_admin, operator_to_member):
            self.assertRedirects(
                response,
                reverse("dashboard_dispatch"),
                fetch_redirect_response=False,
            )

    def test_admin_can_access_admin_console_and_dashboard(self):
        self.client.force_login(self.admin)
        dashboard_response = self.client.get(reverse("admin_dashboard"))
        console_response = self.client.get(reverse("custom_admin:home"))

        self.assertEqual(dashboard_response.status_code, 200)
        self.assertEqual(console_response.status_code, 200)

    def test_admin_console_requires_admin_role(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse("custom_admin:user_list"))

        self.assertRedirects(
            response,
            reverse("dashboard_dispatch"),
            fetch_redirect_response=False,
        )

    def test_invalid_dashboard_role_is_denied_without_redirect_loop(self):
        self.member.role = "UNKNOWN"
        self.member.save(update_fields=["role"])
        self.client.force_login(self.member)

        response = self.client.get(reverse("dashboard_dispatch"))

        self.assertEqual(response.status_code, 403)

    def test_public_registration_cannot_assign_privileged_role(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "publicadmin",
                "email": "publicadmin@example.com",
                "first_name": "Public",
                "last_name": "Admin",
                "contact_number": "",
                "role": CustomUser.Role.ADMIN,
                "password1": "Secure-New-Password-2026!",
                "password2": "Secure-New-Password-2026!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username="publicadmin").exists())

    def test_admin_can_create_staff_account_with_valid_input(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("custom_admin:user_create"),
            self._admin_create_payload(),
        )

        self.assertRedirects(
            response,
            reverse("custom_admin:user_list"),
            fetch_redirect_response=False,
        )
        created = CustomUser.objects.get(username="newoperator")
        self.assertEqual(created.role, CustomUser.Role.OPERATOR)

    def test_admin_account_creation_rejects_duplicate_email(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("custom_admin:user_create"),
            self._admin_create_payload(email=self.member.email.upper()),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This email address is already registered.")
        self.assertFalse(CustomUser.objects.filter(username="newoperator").exists())

    def test_non_admin_cannot_edit_another_users_account_by_id(self):
        self.client.force_login(self.member)
        response = self.client.post(
            reverse("custom_admin:user_edit", kwargs={"pk": self.other_member.pk}),
            self._admin_update_payload(
                self.other_member,
                email="changed@example.com",
            ),
        )

        self.assertRedirects(
            response,
            reverse("dashboard_dispatch"),
            fetch_redirect_response=False,
        )
        self.other_member.refresh_from_db()
        self.assertEqual(self.other_member.email, "other@example.com")

    def test_admin_user_edit_rejects_unknown_id(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("custom_admin:user_edit", kwargs={"pk": 999999})
        )

        self.assertEqual(response.status_code, 404)

    def test_admin_cannot_demote_or_deactivate_self(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("custom_admin:user_edit", kwargs={"pk": self.admin.pk}),
            self._admin_update_payload(
                self.admin,
                role=CustomUser.Role.OPERATOR,
                is_active="",
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You cannot remove your own administrator access")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, CustomUser.Role.ADMIN)
        self.assertTrue(self.admin.is_active)

    def test_account_status_changes_are_post_only_and_protected(self):
        self.client.force_login(self.admin)
        toggle_url = reverse(
            "custom_admin:user_toggle_status",
            kwargs={"pk": self.operator.pk},
        )

        get_response = self.client.get(toggle_url)
        self.assertEqual(get_response.status_code, 405)

        post_response = self.client.post(toggle_url)
        self.assertRedirects(
            post_response,
            reverse("custom_admin:user_list"),
            fetch_redirect_response=False,
        )
        self.operator.refresh_from_db()
        self.assertFalse(self.operator.is_active)

    def test_account_deletion_is_post_only_and_shows_confirmation(self):
        self.client.force_login(self.admin)
        list_response = self.client.get(reverse("custom_admin:user_list"))
        delete_url = reverse(
            "custom_admin:user_delete",
            kwargs={"pk": self.other_member.pk},
        )

        self.assertContains(list_response, "PERMANENTLY delete user")
        self.assertEqual(self.client.get(delete_url).status_code, 405)
        response = self.client.post(delete_url)

        self.assertRedirects(
            response,
            reverse("custom_admin:user_list"),
            fetch_redirect_response=False,
        )
        self.assertFalse(
            CustomUser.objects.filter(pk=self.other_member.pk).exists()
        )

    def test_account_deletion_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        delete_url = reverse(
            "custom_admin:user_delete",
            kwargs={"pk": self.other_member.pk},
        )

        response = client.post(delete_url)

        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            CustomUser.objects.filter(pk=self.other_member.pk).exists()
        )

    @override_settings(DEBUG=False)
    def test_unknown_url_uses_custom_404_page(self):
        response = self.client.get("/not-a-real-dashboard-route/")

        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)

    def test_server_error_handler_returns_generic_500_page(self):
        response = server_error(RequestFactory().get("/"))

        self.assertEqual(response.status_code, 500)
        self.assertIn(b"An unexpected error occurred", response.content)
