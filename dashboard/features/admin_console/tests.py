from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser, Supplier
from dashboard.features.member_dashboard.models import LPGSupplyRequest, MemberTank


class AdminConsoleFeatureTests(TestCase):
    def setUp(self):
        self.supplier_record = Supplier.objects.create(
            supplier_name="Test Supplier"
        )
        admin = CustomUser.objects.create_user(
            username="admin",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.ADMIN,
        )
        self.client.force_login(admin)

    def test_each_admin_console_screen_renders(self):
        urls = [
            reverse("custom_admin:home"),
            reverse("custom_admin:user_list"),
            reverse("custom_admin:user_create"),
            reverse("custom_admin:tanks"),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'data-theme="dark"')
                self.assertContains(response, 'data-bs-theme="dark"')
                self.assertNotContains(response, 'id="theme-toggle"')
                self.assertNotContains(response, "Light mode")

    def test_lpg_simulation_shows_each_members_account_level(self):
        member = CustomUser.objects.create_user(
            username="client",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
            first_name="Client",
        )
        tank = MemberTank.objects.create(
            user=member,
            remaining_kg=Decimal("1.70"),
        )

        response = self.client.get(reverse("custom_admin:tanks"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Live LPG levels for each client and member account.")
        self.assertContains(response, 'data-user-id="{}"'.format(member.pk))
        self.assertContains(response, "12.0%")
        self.assertContains(
            response,
            reverse("custom_admin:user_tank_level", kwargs={"pk": member.pk}),
        )
        self.assertNotContains(response, "Domestic Cooking Gas Cylinder Bank")

    def test_lpg_simulation_marks_40_percent_as_refill_soon(self):
        member = CustomUser.objects.create_user(
            username="client",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        MemberTank.objects.create(
            user=member,
            remaining_kg=Decimal("5.68"),
        )

        response = self.client.get(reverse("custom_admin:tanks"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "40.0%")
        self.assertContains(response, "Refill soon")
        self.assertContains(response, "bg-warning-subtle")
        self.assertContains(response, "text-warning")
        self.assertContains(response, "bg-warning")

    def test_lpg_simulation_status_endpoint_returns_members_only(self):
        member = CustomUser.objects.create_user(
            username="client",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        MemberTank.objects.create(user=member, remaining_kg=Decimal("1.70"))
        MemberTank.objects.create(user=supplier, remaining_kg=Decimal("7.10"))

        response = self.client.get(reverse("custom_admin:tank_status"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["members"],
            [
                {
                    "user_id": member.pk,
                    "name": "client",
                    "username": "client",
                    "role": "Client / Member",
                    "level_percent": float(Decimal("1.70") / Decimal("14.20") * 100),
                    "remaining_kg": "1.70",
                    "capacity_kg": "14.20",
                }
            ],
        )

    def test_user_directory_has_readable_light_rows(self):
        response = self.client.get(reverse("custom_admin:user_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "user-directory-table")
        self.assertContains(response, "color: #1f2937 !important")
        self.assertContains(response, "background-color: #ffffff !important")
        self.assertContains(response, "td:first-child .fw-semibold")
        self.assertContains(response, "td:nth-child(2)")
        self.assertContains(response, "color: #000000 !important")

    def test_user_edit_screen_renders(self):
        user = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
        )

        response = self.client.get(
            reverse("custom_admin:user_edit", kwargs={"pk": user.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Account Active")

    def test_admin_can_still_create_admin_accounts(self):
        url = reverse("custom_admin:user_create")
        response = self.client.get(url)

        self.assertContains(response, "System Administrator")

        response = self.client.post(
            url,
            {
                "username": "newadmin",
                "email": "newadmin@example.com",
                "first_name": "New",
                "last_name": "Admin",
                "contact_number": "",
                "role": CustomUser.Role.ADMIN,
                "password1": "TankWatch-Test-2026!",
                "password2": "TankWatch-Test-2026!",
            },
        )

        self.assertRedirects(response, reverse("custom_admin:user_list"))
        self.assertTrue(
            CustomUser.objects.filter(
                username="newadmin",
                role=CustomUser.Role.ADMIN,
            ).exists()
        )

    def test_admin_can_create_supplier_account(self):
        url = reverse("custom_admin:user_create")

        response = self.client.get(url)
        self.assertContains(response, "Supplier")

        response = self.client.post(
            url,
            {
                "username": "supplier",
                "email": "supplier@example.com",
                "first_name": "Fuel",
                "last_name": "Supplier",
                "contact_number": "",
                "role": CustomUser.Role.SUPPLIER,
                "supplier": self.supplier_record.pk,
                "password1": "TankWatch-Test-2026!",
                "password2": "TankWatch-Test-2026!",
            },
        )

        self.assertRedirects(response, reverse("custom_admin:user_list"))
        supplier = CustomUser.objects.get(username="supplier")
        self.assertEqual(supplier.role, CustomUser.Role.SUPPLIER)
        self.assertFalse(supplier.is_superuser)

    def test_supplier_account_opens_supplier_dashboard(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        self.client.force_login(supplier)

        response = self.client.get(reverse("dashboard_dispatch"))

        self.assertRedirects(
            response,
            reverse("supplier_dashboard"),
            fetch_redirect_response=False,
        )
        dashboard = self.client.get(reverse("supplier_dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "Supplier Dashboard")

    def test_supplier_dashboard_moves_delivered_orders_to_order_history(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        active_order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            supplier=self.supplier_record,
        )
        delivered_order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.DELIVERED,
            supplier=self.supplier_record,
            assigned_driver=driver,
        )
        self.client.force_login(supplier)

        dashboard = self.client.get(reverse("supplier_dashboard"))

        self.assertContains(dashboard, "Order History")
        self.assertIn(active_order, dashboard.context["orders"])
        self.assertNotIn(delivered_order, dashboard.context["orders"])
        self.assertEqual(dashboard.context["order_count"], 2)

        history = self.client.get(reverse("supplier_order_history"))

        self.assertEqual(history.status_code, 200)
        self.assertContains(history, f"#{delivered_order.pk}")
        self.assertContains(history, "Delivered")
        self.assertContains(history, "@driver")
        self.assertNotContains(history, f"<td>#{active_order.pk}</td>")
        self.assertEqual(list(history.context["orders"]), [delivered_order])

    def test_supplier_can_create_driver_and_dashboard_shows_counts(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            supplier=self.supplier_record,
        )
        self.client.force_login(supplier)

        response = self.client.post(
            reverse("supplier_driver_create"),
            {
                "username": "driver1",
                "email": "driver1@example.com",
                "first_name": "Delivery",
                "last_name": "Driver",
                "contact_number": "",
                "password1": "TankWatch-Test-2026!",
                "password2": "TankWatch-Test-2026!",
            },
        )

        self.assertRedirects(response, reverse("supplier_dashboard"))
        driver = CustomUser.objects.get(username="driver1")
        self.assertEqual(driver.role, CustomUser.Role.DRIVER)
        self.assertEqual(driver.created_by, supplier)

        dashboard = self.client.get(reverse("supplier_dashboard"))
        self.assertContains(dashboard, "Total Orders")
        self.assertContains(dashboard, "Processing Orders")
        self.assertContains(dashboard, "Your Drivers")
        self.assertContains(dashboard, "@driver1")

    def test_driver_dispatches_to_driver_dashboard(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        self.client.force_login(driver)

        response = self.client.get(reverse("dashboard_dispatch"))
        self.assertRedirects(
            response,
            reverse("driver_dashboard"),
            fetch_redirect_response=False,
        )

    def test_driver_dashboard_shows_only_its_supplier_and_own_orders(self):
        petron_supplier_record = Supplier.objects.get(supplier_name="Petron")
        solane_supplier_record = Supplier.objects.get(supplier_name="Solane")
        supplier = CustomUser.objects.create_user(
            username="petron",
            first_name="Petron",
            role=CustomUser.Role.SUPPLIER,
            supplier=petron_supplier_record,
        )
        other_supplier = CustomUser.objects.create_user(
            username="solane",
            first_name="Solane",
            role=CustomUser.Role.SUPPLIER,
            supplier=solane_supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="petron-driver",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=petron_supplier_record,
        )
        other_driver = CustomUser.objects.create_user(
            username="solane-driver",
            role=CustomUser.Role.DRIVER,
            created_by=other_supplier,
            supplier=solane_supplier_record,
        )
        other_delivering_driver = CustomUser.objects.create_user(
            username="solane-driver-2",
            role=CustomUser.Role.DRIVER,
            created_by=other_supplier,
            supplier=solane_supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            role=CustomUser.Role.MEMBER,
        )
        own_order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.ASSIGNED,
            supplier=petron_supplier_record,
            assigned_driver=driver,
        )
        other_assigned_order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.ASSIGNED,
            supplier=solane_supplier_record,
            assigned_driver=other_driver,
        )
        other_delivering_order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.DELIVERING,
            supplier=solane_supplier_record,
            assigned_driver=other_delivering_driver,
        )
        self.client.force_login(driver)

        response = self.client.get(
            reverse("driver_dashboard"),
            {"supplier": "Solane", "supplier_id": other_supplier.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "PETRON DRIVER")
        self.assertNotContains(response, "SOLANE DRIVER")
        self.assertContains(response, f"Order #{own_order.pk}")
        self.assertNotContains(response, f"Order #{other_assigned_order.pk}")
        self.assertNotContains(response, f"Order #{other_delivering_order.pk}")
        self.assertEqual(response.context["supplier_name"], "Petron")
        self.assertEqual(list(response.context["assigned_orders"]), [own_order])
        self.assertEqual(list(response.context["delivering_orders"]), [])

        response = self.client.post(
            reverse(
                "driver_order_respond",
                kwargs={"pk": other_assigned_order.pk},
            ),
            {"response": "accept"},
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.post(
            reverse(
                "driver_order_complete",
                kwargs={"pk": other_delivering_order.pk},
            )
        )
        self.assertEqual(response.status_code, 404)

    def test_supplier_assigns_order_to_selected_driver(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            supplier=self.supplier_record,
        )
        self.client.force_login(supplier)

        dashboard = self.client.get(reverse("supplier_dashboard"))
        self.assertContains(dashboard, "Choose driver")
        self.assertContains(dashboard, "Assign Order")
        self.assertNotContains(dashboard, ">Accept</button>")

        assigned = self.client.post(
            reverse("supplier_order_assign", kwargs={"pk": order.pk}),
            {"driver_id": driver.pk},
        )
        self.assertRedirects(assigned, reverse("supplier_dashboard"))
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.ASSIGNED)
        self.assertEqual(order.assigned_driver, driver)

    def test_supplier_cannot_assign_a_driver_who_is_already_busy(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        assigned_order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.ASSIGNED,
            supplier=self.supplier_record,
            assigned_driver=driver,
        )
        available_order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REPLACEMENT,
            supplier=self.supplier_record,
        )
        self.client.force_login(supplier)

        response = self.client.post(
            reverse("supplier_order_assign", kwargs={"pk": available_order.pk}),
            {"driver_id": driver.pk},
        )

        self.assertRedirects(response, reverse("supplier_dashboard"))
        available_order.refresh_from_db()
        self.assertEqual(available_order.status, LPGSupplyRequest.Status.PROCESSING)
        self.assertIsNone(available_order.assigned_driver)
        assigned_order.refresh_from_db()
        self.assertEqual(assigned_order.assigned_driver, driver)

    def test_driver_accepts_assigned_order_and_status_becomes_delivering(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.ASSIGNED,
            supplier=self.supplier_record,
            assigned_driver=driver,
        )
        self.client.force_login(driver)

        response = self.client.post(
            reverse("driver_order_respond", kwargs={"pk": order.pk}),
            {"response": "accept"},
        )

        self.assertRedirects(response, reverse("driver_dashboard"))
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.DELIVERING)
        self.assertEqual(order.assigned_driver, driver)

    def test_driver_refuses_assigned_order_for_reassignment(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.ASSIGNED,
            supplier=self.supplier_record,
            assigned_driver=driver,
        )
        self.client.force_login(driver)

        response = self.client.post(
            reverse("driver_order_respond", kwargs={"pk": order.pk}),
            {"response": "refuse"},
        )

        self.assertRedirects(response, reverse("driver_dashboard"))
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.ACCEPTED)
        self.assertIsNone(order.assigned_driver)

    def test_driver_can_mark_assigned_order_delivered(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        tank = MemberTank.objects.create(
            user=member,
            tank_size=MemberTank.TankSize.SMALL,
            lpg_brand=MemberTank.LPGBrand.PETRON_GASUL,
            setup_complete=True,
            capacity_kg=Decimal("7.00"),
            remaining_kg=Decimal("2.00"),
        )
        order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            tank_size=MemberTank.TankSize.SMALL,
            lpg_brand=MemberTank.LPGBrand.SOLANE,
            status=LPGSupplyRequest.Status.DELIVERING,
            supplier=self.supplier_record,
            assigned_driver=driver,
        )
        self.client.force_login(driver)

        response = self.client.post(
            reverse("driver_order_complete", kwargs={"pk": order.pk})
        )

        self.assertRedirects(response, reverse("driver_dashboard"))
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.DELIVERED)
        tank.refresh_from_db()
        self.assertEqual(tank.remaining_kg, Decimal("7.00"))
        self.assertEqual(tank.capacity_kg, Decimal("7.00"))
        self.assertEqual(tank.lpg_brand, MemberTank.LPGBrand.SOLANE)

    def test_driver_delivery_replaces_tank_size_and_fills_new_cylinder(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        tank = MemberTank.objects.create(
            user=member,
            tank_size=MemberTank.TankSize.SMALL,
            lpg_brand=MemberTank.LPGBrand.PETRON_GASUL,
            setup_complete=True,
            capacity_kg=Decimal("7.00"),
            remaining_kg=Decimal("2.00"),
        )
        order = LPGSupplyRequest.objects.create(
            user=member,
            request_type=LPGSupplyRequest.RequestType.REPLACEMENT,
            tank_size=MemberTank.TankSize.MEDIUM,
            lpg_brand=MemberTank.LPGBrand.REGASCO,
            status=LPGSupplyRequest.Status.DELIVERING,
            supplier=self.supplier_record,
            assigned_driver=driver,
        )
        self.client.force_login(driver)

        response = self.client.post(
            reverse("driver_order_complete", kwargs={"pk": order.pk})
        )

        self.assertRedirects(response, reverse("driver_dashboard"))
        tank.refresh_from_db()
        self.assertEqual(tank.tank_size, MemberTank.TankSize.MEDIUM)
        self.assertEqual(tank.capacity_kg, Decimal("22.00"))
        self.assertEqual(tank.remaining_kg, Decimal("22.00"))
        self.assertEqual(tank.lpg_brand, MemberTank.LPGBrand.REGASCO)

    def test_admin_can_adjust_member_tank_percentage(self):
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        tank, _ = MemberTank.objects.get_or_create(user=member)
        url = reverse("custom_admin:user_tank_level", kwargs={"pk": member.pk})

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Set tank level (%)")

        response = self.client.post(url, {"level_percent": "50"})

        self.assertRedirects(response, reverse("custom_admin:user_list"))
        tank.refresh_from_db()
        self.assertEqual(tank.remaining_kg, Decimal("7.10"))

    def test_refilling_member_tank_is_reflected_in_member_dashboard(self):
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        tank = MemberTank.objects.create(
            user=member,
            remaining_kg=Decimal("2.02"),
        )
        adjustment_url = reverse(
            "custom_admin:user_tank_level",
            kwargs={"pk": member.pk},
        )

        response = self.client.post(adjustment_url, {"level_percent": "100"})

        self.assertRedirects(response, reverse("custom_admin:user_list"))
        tank.refresh_from_db()
        self.assertEqual(tank.remaining_kg, tank.capacity_kg)

        self.client.force_login(member)
        status_response = self.client.get(reverse("member_tank_status"))
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(
            status_response.json(),
            {
                "level_percent": 100.0,
                "remaining_kg": "14.20",
                "capacity_kg": "14.20",
                "tank_size": "",
                "lpg_brand": "",
                "supplier_name": "",
                "delivered_orders": [],
            },
        )

        dashboard_response = self.client.get(reverse("member_dashboard"))
        self.assertContains(dashboard_response, "100.0% Full")
        self.assertContains(dashboard_response, '<span id="tank-remaining-kg">14.20</span>')

    def test_tank_level_adjustment_rejects_out_of_range_percentages(self):
        member = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.MEMBER,
        )
        tank, _ = MemberTank.objects.get_or_create(user=member)
        url = reverse("custom_admin:user_tank_level", kwargs={"pk": member.pk})

        response = self.client.post(url, {"level_percent": "101"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["form"].errors.as_data()["level_percent"][0].code,
            "max_value",
        )
        tank.refresh_from_db()
        self.assertEqual(tank.remaining_kg, Decimal("14.20"))

    def test_tank_level_adjustment_only_applies_to_members(self):
        supplier = CustomUser.objects.create_user(
            username="supplier",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        driver = CustomUser.objects.create_user(
            username="driver",
            password="TankWatch-Test-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=supplier,
            supplier=self.supplier_record,
        )

        response = self.client.get(
            reverse("custom_admin:user_tank_level", kwargs={"pk": driver.pk})
        )

        self.assertEqual(response.status_code, 404)
