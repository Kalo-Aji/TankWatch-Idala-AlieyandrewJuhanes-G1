from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.urls import reverse

from accounts.models import CustomUser, Supplier
from dashboard.features.dashboard_dispatch.views import server_error
from dashboard.features.member_dashboard.models import MemberTank


class RoleDashboardHardeningTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            username="admin",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.ADMIN,
        )
        supplier_record = Supplier.objects.create(supplier_name="Test Supplier")
        self.supplier = CustomUser.objects.create_user(
            username="supplier",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=supplier_record,
        )
        self.driver = CustomUser.objects.create_user(
            username="driver",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=self.supplier,
            supplier=supplier_record,
        )
        self.member = CustomUser.objects.create_user(
            username="member",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.MEMBER,
        )
        MemberTank.objects.create(
            user=self.member,
            setup_complete=True,
        )

    def test_dashboard_dispatch_routes_users_by_role(self):
        cases = (
            (self.admin, "admin_dashboard"),
            (self.supplier, "supplier_dashboard"),
            (self.driver, "driver_dashboard"),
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

    def test_users_cannot_access_another_roles_dashboard(self):
        self.client.force_login(self.member)
        member_to_admin = self.client.get(reverse("admin_dashboard"))
        member_to_supplier = self.client.get(reverse("supplier_dashboard"))
        self.client.force_login(self.supplier)
        supplier_to_member = self.client.get(reverse("member_dashboard"))
        self.client.force_login(self.driver)
        driver_to_supplier = self.client.get(reverse("supplier_dashboard"))

        for response in (
            member_to_admin,
            member_to_supplier,
            supplier_to_member,
            driver_to_supplier,
        ):
            self.assertRedirects(
                response,
                reverse("dashboard_dispatch"),
                fetch_redirect_response=False,
            )

    def test_invalid_role_is_rejected_by_database(self):
        for role in ("UNKNOWN", "OPERATOR", "STUDENT"):
            with self.subTest(role=role):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        CustomUser.objects.filter(pk=self.member.pk).update(
                            role=role
                        )

    def test_non_admin_cannot_access_admin_console(self):
        self.client.force_login(self.member)

        response = self.client.get(reverse("custom_admin:user_list"))

        self.assertRedirects(
            response,
            reverse("dashboard_dispatch"),
            fetch_redirect_response=False,
        )

    def test_admin_cannot_remove_own_admin_access(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("custom_admin:user_edit", kwargs={"pk": self.admin.pk}),
            {
                "username": self.admin.username,
                "email": "admin@example.com",
                "first_name": "Admin",
                "last_name": "User",
                "contact_number": "",
                "role": CustomUser.Role.MEMBER,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You cannot remove your own administrator access")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, CustomUser.Role.ADMIN)

    def test_admin_cannot_toggle_or_delete_own_account(self):
        self.client.force_login(self.admin)
        toggle_url = reverse(
            "custom_admin:user_toggle_status",
            kwargs={"pk": self.admin.pk},
        )
        delete_url = reverse(
            "custom_admin:user_delete",
            kwargs={"pk": self.admin.pk},
        )

        self.assertEqual(self.client.get(toggle_url).status_code, 405)
        self.client.post(toggle_url)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

        self.client.post(delete_url)
        self.assertTrue(CustomUser.objects.filter(pk=self.admin.pk).exists())

    def test_server_error_handler_returns_generic_500_page(self):
        response = server_error(RequestFactory().get("/"))

        self.assertEqual(response.status_code, 500)
        self.assertContains(response, "An unexpected error occurred", status_code=500)
