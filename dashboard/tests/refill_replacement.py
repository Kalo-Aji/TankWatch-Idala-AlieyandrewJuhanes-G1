from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser, Supplier
from dashboard.models import (
    ConsumptionRecord,
    LPGProduct,
    LPGSupplyRequest,
    MemberTank,
)


class MemberSupplyRequestTests(TestCase):
    def setUp(self):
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
        self.supplier_record = Supplier.objects.get(supplier_name="Petron")
        self.supplier = CustomUser.objects.create_user(
            username="supplier",
            email="supplier@example.com",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.SUPPLIER,
            supplier=self.supplier_record,
        )
        self.products = {}
        solane_supplier = Supplier.objects.get(supplier_name="Solane")
        for product_name, tank_size, supplier_record in (
            ("Petron Gasul", "5-7", self.supplier_record),
            ("Petron Gasul", "22", self.supplier_record),
            ("Petron Gasul", "50", self.supplier_record),
            ("Solane", "5-7", solane_supplier),
            ("Solane", "22", solane_supplier),
            ("Solane", "50", solane_supplier),
        ):
            self.products[(product_name, tank_size)] = LPGProduct.objects.get(
                supplier=supplier_record,
                product_name=product_name,
                tank_size=tank_size,
            )
        self.admin = CustomUser.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="Secure-Test-Password-2026!",
        )
        self.member_dashboard_url = reverse("member_dashboard")
        self.profile_url = reverse("profile")
        self.request_url = reverse("member_supply_request")
        self.client.force_login(self.member)

    def _create_tank(self, user=None, remaining="14.20", capacity="14.20"):
        user = user or self.member
        product = self.products[("Petron Gasul", MemberTank.TankSize.SMALL)]
        return MemberTank.objects.create(
            user=user,
            tank_size=MemberTank.TankSize.SMALL,
            lpg_brand=product.product_name,
            product=product,
            setup_complete=True,
            capacity_kg=Decimal(capacity),
            remaining_kg=Decimal(remaining),
        )

    def _profile_payload(self, **overrides):
        payload = {
            "first_name": "Test",
            "last_name": "Member",
            "email": "member@example.com",
            "contact_number": "",
            "product": self.products[
                ("Petron Gasul", MemberTank.TankSize.SMALL)
            ].pk,
        }
        payload.update(overrides)
        return payload

    def _supply_request_payload(self, request_type, **overrides):
        payload = {
            "request_type": request_type,
            "product": self.products[
                ("Petron Gasul", MemberTank.TankSize.SMALL)
            ].pk,
        }
        payload.update(overrides)
        return payload

    def test_new_member_is_sent_to_tank_setup_before_dashboard(self):
        response = self.client.get(reverse("dashboard_dispatch"))

        self.assertRedirects(
            response,
            self.profile_url,
            fetch_redirect_response=False,
        )
        self.assertFalse(MemberTank.objects.get(user=self.member).setup_complete)

    def test_member_can_set_up_tank_size_and_brand(self):
        response = self.client.post(
            self.profile_url,
            self._profile_payload(
                product=self.products[("Solane", MemberTank.TankSize.MEDIUM)].pk,
            ),
        )

        self.assertRedirects(
            response,
            self.member_dashboard_url,
            fetch_redirect_response=False,
        )
        tank = MemberTank.objects.get(user=self.member)
        self.assertTrue(tank.setup_complete)
        self.assertEqual(tank.capacity_kg, Decimal("22.00"))
        self.assertEqual(tank.remaining_kg, Decimal("22.00"))
        self.assertEqual(tank.lpg_brand, "Solane")

    def test_changing_tank_size_preserves_remaining_percentage(self):
        tank = self._create_tank(remaining="11.00", capacity="22.00")

        self.client.post(
            self.profile_url,
            self._profile_payload(
                product=self.products[("Solane", MemberTank.TankSize.LARGE)].pk,
            ),
        )

        tank.refresh_from_db()
        self.assertEqual(tank.capacity_kg, Decimal("50.00"))
        self.assertEqual(tank.remaining_kg, Decimal("25.00"))

    def test_member_tank_setup_rejects_invalid_size_and_brand(self):
        self.client.post(
            self.profile_url,
            self._profile_payload(product="999999"),
        )

        self.assertFalse(MemberTank.objects.filter(user=self.member).exists())

    def test_low_lpg_alert_and_request_options_show_at_15_percent(self):
        self._create_tank(remaining="2.13", capacity="14.20")

        response = self.client.get(self.member_dashboard_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="low-lpg-alert"')
        self.assertContains(response, "</i>Order")
        self.assertNotContains(response, "Order Replacement")
        self.assertContains(response, "Acknowledge")

    def test_low_lpg_alert_is_hidden_above_15_percent(self):
        self._create_tank(remaining="2.20", capacity="14.20")

        response = self.client.get(self.member_dashboard_url)

        self.assertNotContains(response, 'id="low-lpg-alert"')

    def test_consumption_can_cross_low_threshold_and_redirects_after_post(self):
        tank = self._create_tank(remaining="2.20", capacity="14.20")

        response = self.client.post(
            self.member_dashboard_url,
            {"amount_kg": "0.10"},
        )

        self.assertRedirects(
            response,
            self.member_dashboard_url,
            fetch_redirect_response=False,
        )
        tank.refresh_from_db()
        self.assertEqual(tank.remaining_kg, Decimal("2.10"))
        self.assertEqual(
            ConsumptionRecord.objects.filter(user=self.member).count(),
            1,
        )
        self.assertContains(
            self.client.get(self.member_dashboard_url),
            'id="low-lpg-alert"',
        )

    def test_consumption_cannot_make_tank_balance_negative(self):
        tank = self._create_tank(remaining="1.00", capacity="14.20")

        response = self.client.post(
            self.member_dashboard_url,
            {"amount_kg": "1.01"},
        )

        self.assertEqual(response.status_code, 200)
        tank.refresh_from_db()
        self.assertEqual(tank.remaining_kg, Decimal("1.00"))
        self.assertFalse(ConsumptionRecord.objects.filter(user=self.member).exists())

    def test_member_can_submit_a_refill_request_when_tank_is_low(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(
                LPGSupplyRequest.RequestType.REFILL,
                user_id=self.other_member.pk,
            ),
        )

        self.assertRedirects(
            response,
            self.member_dashboard_url,
            fetch_redirect_response=False,
        )
        supply_request = LPGSupplyRequest.objects.get()
        self.assertEqual(supply_request.user, self.member)
        self.assertEqual(
            supply_request.request_type,
            LPGSupplyRequest.RequestType.REFILL,
        )
        self.assertEqual(supply_request.tank_size, MemberTank.TankSize.SMALL)
        self.assertEqual(supply_request.lpg_brand, "Petron Gasul")
        self.assertEqual(supply_request.status, LPGSupplyRequest.Status.PROCESSING)
        self.assertEqual(supply_request.estimated_total, Decimal("1000.00"))

    def test_replacement_order_saves_brand_and_size_purchase_price(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        self.client.post(
            self.request_url,
            self._supply_request_payload(
                LPGSupplyRequest.RequestType.REPLACEMENT,
                product=self.products[("Solane", MemberTank.TankSize.MEDIUM)].pk,
            ),
        )

        supply_request = LPGSupplyRequest.objects.get()
        self.assertEqual(supply_request.estimated_total, Decimal("2550.00"))

    def test_member_order_details_show_price_quantity_brand_and_status(self):
        order = LPGSupplyRequest.objects.create(
            user=self.member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            tank_size=MemberTank.TankSize.SMALL,
            lpg_brand="PETRON_GASUL",
            product=self.products[("Petron Gasul", MemberTank.TankSize.SMALL)],
            estimated_total=Decimal("1000.00"),
        )

        response = self.client.get(
            reverse("member_order_detail", kwargs={"pk": order.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "₱1,000.00")
        self.assertContains(response, "7 kg")
        self.assertContains(response, "Petron Gasul")
        self.assertContains(response, "Processing")
        self.assertContains(response, "Cancel Order")
        self.assertContains(response, "confirm(")

    def test_member_cannot_cancel_delivering_or_delivered_orders(self):
        for status in (
            LPGSupplyRequest.Status.DELIVERING,
            LPGSupplyRequest.Status.DELIVERED,
        ):
            with self.subTest(status=status):
                order = LPGSupplyRequest.objects.create(
                    user=self.member,
                    request_type=LPGSupplyRequest.RequestType.REFILL,
                    tank_size=MemberTank.TankSize.SMALL,
                    lpg_brand=MemberTank.LPGBrand.PETRON_GASUL,
                    status=status,
                )

                response = self.client.post(
                    reverse("member_order_delete", kwargs={"pk": order.pk})
                )

                self.assertRedirects(
                    response,
                    reverse("member_order_detail", kwargs={"pk": order.pk}),
                    fetch_redirect_response=False,
                )
                self.assertTrue(LPGSupplyRequest.objects.filter(pk=order.pk).exists())

    def test_supply_request_requires_a_completed_tank_setup(self):
        response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )

        self.assertRedirects(
            response,
            self.profile_url,
            fetch_redirect_response=False,
        )
        self.assertFalse(MemberTank.objects.filter(user=self.member).exists())
        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_invalid_product_selection_is_rejected(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(
                LPGSupplyRequest.RequestType.REFILL,
                product="999999",
            ),
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_refill_requires_a_product_matching_the_current_tank_size(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(
                LPGSupplyRequest.RequestType.REFILL,
                product=self.products[("Solane", MemberTank.TankSize.LARGE)].pk,
            ),
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_database_rejects_invalid_order_choices(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LPGSupplyRequest.objects.create(
                    user=self.member,
                    request_type="FREE_GAS",
                    tank_size="100",
                )

    def test_database_rejects_invalid_tank_choices(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MemberTank.objects.create(
                    user=self.member,
                    tank_size="100",
                    lpg_brand="UNLISTED_SUPPLIER",
                )

    def test_database_rejects_nonpositive_consumption_records(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ConsumptionRecord.objects.create(
                    user=self.member,
                    amount_kg=Decimal("0.00"),
                )

    def test_database_prevents_double_booking_a_driver(self):
        driver = CustomUser.objects.create_user(
            username="driver",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.DRIVER,
            created_by=self.supplier,
            supplier=self.supplier_record,
        )
        LPGSupplyRequest.objects.create(
            user=self.member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.ASSIGNED,
            supplier=self.supplier_record,
            assigned_driver=driver,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LPGSupplyRequest.objects.create(
                    user=self.other_member,
                    request_type=LPGSupplyRequest.RequestType.REFILL,
                    status=LPGSupplyRequest.Status.DELIVERING,
                    supplier=self.supplier_record,
                    assigned_driver=driver,
                )

    def test_processing_refill_suppresses_low_lpg_alert_and_notifies_once(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )
        response = self.client.get(self.member_dashboard_url)

        self.assertNotContains(response, 'id="low-lpg-alert"')
        self.assertContains(response, "Processing")
        notification = "Your order has been placed successfully."
        self.assertContains(response, notification)
        self.assertEqual(response.content.decode().count(notification), 1)

        response = self.client.get(self.member_dashboard_url)
        self.assertNotContains(response, notification)

    def test_member_can_choose_an_active_supplier_product(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        product = self.products[("Solane", MemberTank.TankSize.SMALL)]

        self.client.post(
            self.request_url,
            self._supply_request_payload(
                LPGSupplyRequest.RequestType.REFILL,
                product=product.pk,
            ),
        )

        supply_request = LPGSupplyRequest.objects.get()
        self.assertEqual(supply_request.product, product)
        self.assertEqual(supply_request.supplier, product.supplier)
        self.assertEqual(supply_request.tank_size, MemberTank.TankSize.SMALL)
        self.assertEqual(supply_request.lpg_brand, "Solane")

    def test_member_can_submit_a_replacement_request_when_tank_is_low(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REPLACEMENT),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            LPGSupplyRequest.objects.get().request_type,
            LPGSupplyRequest.RequestType.REPLACEMENT,
        )

    def test_replacement_request_is_allowed_at_exactly_15_percent(self):
        self._create_tank(remaining="2.13", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REPLACEMENT),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            LPGSupplyRequest.objects.get().request_type,
            LPGSupplyRequest.RequestType.REPLACEMENT,
        )

    def test_member_can_request_refill_when_tank_is_not_low(self):
        self._create_tank(remaining="3.00", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            LPGSupplyRequest.objects.get().request_type,
            LPGSupplyRequest.RequestType.REFILL,
        )

    def test_replacement_request_is_rejected_when_tank_is_not_low(self):
        self._create_tank(remaining="3.00", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REPLACEMENT),
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_invalid_supply_request_type_is_rejected(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        response = self.client.post(
            self.request_url,
            self._supply_request_payload("FREE_GAS"),
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_supply_request_requires_login_and_member_role(self):
        self.client.logout()
        anonymous_response = self.client.post(
            self.request_url,
            {"request_type": LPGSupplyRequest.RequestType.REFILL},
        )
        self.assertEqual(anonymous_response.status_code, 302)

        self.client.force_login(self.supplier)
        supplier_response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )
        self.assertEqual(supplier_response.status_code, 302)
        self.client.force_login(self.admin)
        admin_response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )
        self.assertEqual(admin_response.status_code, 302)
        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_supply_request_endpoint_rejects_get(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        response = self.client.get(self.request_url)

        self.assertEqual(response.status_code, 405)
        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_member_dashboard_shows_only_own_undelivered_supply_requests(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        delivered = LPGSupplyRequest.objects.create(
            user=self.member,
            request_type=LPGSupplyRequest.RequestType.REPLACEMENT,
            status=LPGSupplyRequest.Status.DELIVERED,
        )
        active = LPGSupplyRequest.objects.create(
            user=self.member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
        )
        LPGSupplyRequest.objects.create(
            user=self.other_member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
        )

        response = self.client.get(self.member_dashboard_url)

        self.assertContains(
            response,
            reverse("member_order_detail", kwargs={"pk": active.pk}),
        )
        self.assertNotContains(
            response,
            reverse("member_order_detail", kwargs={"pk": delivered.pk}),
        )
        self.assertEqual(
            list(response.context["lpg_supply_requests"]),
            list(
                LPGSupplyRequest.objects.filter(user=self.member).exclude(
                    status=LPGSupplyRequest.Status.DELIVERED
                )
            ),
        )
        self.assertIn(active, response.context["lpg_supply_requests"])
        self.assertNotIn(delivered, response.context["lpg_supply_requests"])

    def test_order_history_contains_only_delivered_member_orders(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        delivered = LPGSupplyRequest.objects.create(
            user=self.member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.DELIVERED,
        )
        LPGSupplyRequest.objects.create(
            user=self.member,
            request_type=LPGSupplyRequest.RequestType.REPLACEMENT,
            status=LPGSupplyRequest.Status.DELIVERING,
        )
        LPGSupplyRequest.objects.create(
            user=self.other_member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            status=LPGSupplyRequest.Status.DELIVERED,
        )

        response = self.client.get(
            reverse("member_order_history")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "#{}".format(delivered.pk))
        self.assertContains(response, 'class="badge bg-success">Delivered</span>')
        self.assertNotContains(response, "Cylinder replacement")

    def test_supply_request_requires_csrf_token(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.member)

        response = client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(LPGSupplyRequest.objects.exists())
