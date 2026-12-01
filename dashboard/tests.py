from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from dashboard.models import ConsumptionRecord, LPGSupplyRequest, MemberTank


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
        self.operator = CustomUser.objects.create_user(
            username="operator",
            email="operator@example.com",
            password="Secure-Test-Password-2026!",
            role=CustomUser.Role.OPERATOR,
        )
        self.admin = CustomUser.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="Secure-Test-Password-2026!",
        )
        self.member_dashboard_url = reverse("member_dashboard")
        self.profile_url = reverse("profile")
        self.request_url = reverse("member_supply_request")
        self.tracking_url = reverse("order_tracking")
        self.client.force_login(self.member)

    def _create_tank(self, user=None, remaining="14.20", capacity="14.20"):
        user = user or self.member
        return MemberTank.objects.create(
            user=user,
            tank_size=MemberTank.TankSize.SMALL,
            lpg_brand=MemberTank.LPGBrand.PETRON_GASUL,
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
            "tank_size": MemberTank.TankSize.SMALL,
            "lpg_brand": MemberTank.LPGBrand.PETRON_GASUL,
        }
        payload.update(overrides)
        return payload

    def _supply_request_payload(self, request_type, **overrides):
        payload = {
            "request_type": request_type,
            "tank_size": MemberTank.TankSize.SMALL,
            "lpg_brand": MemberTank.LPGBrand.PETRON_GASUL,
            "preferred_delivery_at": self._future_datetime_input(),
        }
        payload.update(overrides)
        return payload

    def _future_datetime_input(self, days=1):
        future_time = timezone.localtime(timezone.now() + timedelta(days=days))
        return future_time.strftime("%Y-%m-%dT%H:%M")

    def _create_supply_request(self, user=None, **overrides):
        return LPGSupplyRequest.objects.create(
            user=user or self.member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
            tank_size=MemberTank.TankSize.SMALL,
            lpg_brand=MemberTank.LPGBrand.PETRON_GASUL,
            preferred_delivery_at=timezone.now() + timedelta(days=1),
            **overrides,
        )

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
                tank_size=MemberTank.TankSize.MEDIUM,
                lpg_brand=MemberTank.LPGBrand.SOLANE,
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
        self.assertEqual(tank.lpg_brand, MemberTank.LPGBrand.SOLANE)

    def test_changing_tank_size_preserves_remaining_percentage(self):
        tank = self._create_tank(remaining="11.00", capacity="22.00")

        self.client.post(
            self.profile_url,
            self._profile_payload(
                tank_size=MemberTank.TankSize.LARGE,
                lpg_brand=MemberTank.LPGBrand.SOLANE,
            ),
        )

        tank.refresh_from_db()
        self.assertEqual(tank.capacity_kg, Decimal("50.00"))
        self.assertEqual(tank.remaining_kg, Decimal("25.00"))

    def test_member_tank_setup_rejects_invalid_size_and_brand(self):
        self.client.post(
            self.profile_url,
            self._profile_payload(tank_size="999", lpg_brand="UNKNOWN"),
        )

        self.assertFalse(MemberTank.objects.filter(user=self.member).exists())

    def test_low_lpg_alert_and_request_options_show_at_15_percent(self):
        self._create_tank(remaining="2.13", capacity="14.20")

        response = self.client.get(self.member_dashboard_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="low-lpg-alert"')
        self.assertContains(response, "Request Refill")
        self.assertContains(response, "Request Replacement")
        self.assertContains(response, "Acknowledge")

    def test_low_lpg_alert_is_hidden_above_15_percent(self):
        self._create_tank(remaining="2.20", capacity="14.20")

        response = self.client.get(self.member_dashboard_url)

        self.assertNotContains(response, 'id="low-lpg-alert"')

    def test_dashboard_shows_refill_and_replacement_estimates(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        response = self.client.get(self.member_dashboard_url)

        self.assertContains(response, "PHP 550.00")
        self.assertContains(response, "PHP 1200.00")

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
        payload = self._supply_request_payload(
            LPGSupplyRequest.RequestType.REFILL,
            user_id=self.other_member.pk,
        )

        response = self.client.post(
            self.request_url,
            payload,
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
        self.assertEqual(supply_request.lpg_brand, MemberTank.LPGBrand.PETRON_GASUL)
        self.assertEqual(supply_request.status, LPGSupplyRequest.Status.PREPARING)
        self.assertEqual(supply_request.active_owner, self.member)
        self.assertEqual(supply_request.estimated_total, Decimal("550.00"))
        self.assertEqual(
            supply_request.preferred_delivery_at.strftime("%Y-%m-%dT%H:%M"),
            payload["preferred_delivery_at"],
        )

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

    def test_member_order_history_contains_only_their_orders(self):
        member_order = self._create_supply_request()
        self._create_supply_request(user=self.other_member)

        response = self.client.get(reverse("member_order_history"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["orders"]),
            [member_order],
        )
        self.assertContains(response, f"Order #{member_order.pk}")

    def test_order_history_requires_member_access(self):
        self.client.logout()
        anonymous_response = self.client.get(reverse("member_order_history"))
        self.assertEqual(anonymous_response.status_code, 302)

        self.client.force_login(self.operator)
        operator_response = self.client.get(reverse("member_order_history"))
        self.assertEqual(operator_response.status_code, 302)

    def test_member_can_delete_their_preparing_order(self):
        order = self._create_supply_request()

        response = self.client.post(
            reverse("member_order_delete", args=[order.pk]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your preparing order was deleted.")
        self.assertFalse(LPGSupplyRequest.objects.filter(pk=order.pk).exists())

    def test_member_cannot_delete_an_order_after_it_is_ready(self):
        order = self._create_supply_request(
            status=LPGSupplyRequest.Status.READY_TO_GO,
            delivery_at=timezone.now() + timedelta(days=2),
        )

        response = self.client.post(
            reverse("member_order_delete", args=[order.pk]),
            follow=True,
        )

        self.assertContains(response, "Only orders that are still preparing can be deleted.")
        self.assertTrue(LPGSupplyRequest.objects.filter(pk=order.pk).exists())

    def test_member_cannot_delete_another_members_order(self):
        order = self._create_supply_request(user=self.other_member)

        response = self.client.post(
            reverse("member_order_delete", args=[order.pk]),
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(LPGSupplyRequest.objects.filter(pk=order.pk).exists())

    def test_order_delete_endpoint_rejects_get(self):
        order = self._create_supply_request()

        response = self.client.get(
            reverse("member_order_delete", args=[order.pk]),
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(LPGSupplyRequest.objects.filter(pk=order.pk).exists())

    def test_order_delete_requires_csrf_token(self):
        order = self._create_supply_request()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.member)

        response = client.post(reverse("member_order_delete", args=[order.pk]))

        self.assertEqual(response.status_code, 403)
        self.assertTrue(LPGSupplyRequest.objects.filter(pk=order.pk).exists())

    def test_invalid_order_size_and_brand_are_rejected(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        for invalid_selection in (
            {"tank_size": "100"},
            {"lpg_brand": "UNLISTED_SUPPLIER"},
        ):
            with self.subTest(invalid_selection=invalid_selection):
                response = self.client.post(
                    self.request_url,
                    self._supply_request_payload(
                        LPGSupplyRequest.RequestType.REFILL,
                        **invalid_selection,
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
                    lpg_brand="UNLISTED_SUPPLIER",
                )

    def test_database_rejects_invalid_tank_setup_choices(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MemberTank.objects.create(
                    user=self.member,
                    tank_size="100",
                    lpg_brand="UNLISTED_SUPPLIER",
                )

    def test_database_requires_valid_choices_for_completed_tank_setup(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MemberTank.objects.create(
                    user=self.member,
                    setup_complete=True,
                )

    def test_database_rejects_nonpositive_consumption(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ConsumptionRecord.objects.create(
                    user=self.member,
                    amount_kg=Decimal("0.00"),
                )

    def test_database_requires_delivery_time_for_ready_orders(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LPGSupplyRequest.objects.create(
                    user=self.member,
                    request_type=LPGSupplyRequest.RequestType.REFILL,
                    status=LPGSupplyRequest.Status.READY_TO_GO,
                )

    def test_database_requires_actual_delivery_time_for_delivered_orders(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LPGSupplyRequest.objects.create(
                    user=self.member,
                    request_type=LPGSupplyRequest.RequestType.REFILL,
                    status=LPGSupplyRequest.Status.DELIVERED,
                    delivery_at=timezone.now(),
                )

    def test_database_allows_only_one_reserved_active_order_per_member(self):
        self._create_supply_request(active_owner=self.member)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                LPGSupplyRequest.objects.create(
                    user=self.member,
                    active_owner=self.member,
                    request_type=LPGSupplyRequest.RequestType.REFILL,
                )

    def test_preparing_refill_suppresses_low_lpg_alert(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )
        response = self.client.get(self.member_dashboard_url)

        self.assertNotContains(response, 'id="low-lpg-alert"')
        self.assertContains(response, "Preparing")
        self.assertContains(response, "is being prepared")

    def test_member_cannot_choose_a_past_preferred_delivery_time(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        past_time = timezone.localtime(timezone.now() - timedelta(days=1))

        self.client.post(
            self.request_url,
            self._supply_request_payload(
                LPGSupplyRequest.RequestType.REFILL,
                preferred_delivery_at=past_time.strftime("%Y-%m-%dT%H:%M"),
            ),
        )

        self.assertFalse(LPGSupplyRequest.objects.exists())

    def test_member_can_choose_order_size_and_brand(self):
        self._create_tank(remaining="2.00", capacity="14.20")

        self.client.post(
            self.request_url,
            self._supply_request_payload(
                LPGSupplyRequest.RequestType.REFILL,
                tank_size=MemberTank.TankSize.LARGE,
                lpg_brand=MemberTank.LPGBrand.SOLANE,
            ),
        )

        supply_request = LPGSupplyRequest.objects.get()
        self.assertEqual(supply_request.tank_size, MemberTank.TankSize.LARGE)
        self.assertEqual(supply_request.lpg_brand, MemberTank.LPGBrand.SOLANE)
        self.assertEqual(supply_request.estimated_total, Decimal("3900.00"))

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
        self.assertEqual(
            LPGSupplyRequest.objects.get().estimated_total,
            Decimal("1200.00"),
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

    def test_member_cannot_place_another_order_until_current_order_is_delivered(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        self._create_supply_request()

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
            follow=True,
        )

        self.assertContains(
            response,
            "You already have an LPG order in progress.",
        )
        self.assertEqual(LPGSupplyRequest.objects.filter(user=self.member).count(), 1)

    def test_member_can_place_another_order_after_delivery(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        delivered_at = timezone.now() - timedelta(minutes=1)
        self._create_supply_request(
            status=LPGSupplyRequest.Status.DELIVERED,
            delivery_at=delivered_at,
            delivered_at=delivered_at,
        )

        response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(LPGSupplyRequest.objects.filter(user=self.member).count(), 2)
        self.assertEqual(
            LPGSupplyRequest.objects.filter(
                user=self.member,
                status=LPGSupplyRequest.Status.PREPARING,
            ).count(),
            1,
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

        self.client.force_login(self.operator)
        operator_response = self.client.post(
            self.request_url,
            self._supply_request_payload(LPGSupplyRequest.RequestType.REFILL),
        )
        self.assertEqual(operator_response.status_code, 302)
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

    def test_staff_can_update_status_and_confirm_delivery_time(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        order = self._create_supply_request()
        update_url = reverse("order_tracking_update", args=[order.pk])
        confirmed_time = self._future_datetime_input(days=2)
        self.client.force_login(self.operator)

        page_response = self.client.get(self.tracking_url)
        self.assertContains(page_response, "Preferred delivery")
        self.assertContains(page_response, self.member.username)

        response = self.client.post(
            update_url,
            {
                "status": LPGSupplyRequest.Status.READY_TO_GO,
                "delivery_at": confirmed_time,
            },
        )

        self.assertRedirects(
            response,
            self.tracking_url,
            fetch_redirect_response=False,
        )
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.READY_TO_GO)
        self.assertEqual(
            order.delivery_at.strftime("%Y-%m-%dT%H:%M"),
            confirmed_time,
        )

        self.client.force_login(self.member)
        member_response = self.client.get(self.member_dashboard_url)
        self.assertContains(member_response, "Ready to go")
        self.assertContains(member_response, "Confirmed delivery:")

    def test_staff_can_mark_ready_order_as_delivered(self):
        order = self._create_supply_request(active_owner=self.member)
        self.client.force_login(self.operator)
        update_url = reverse("order_tracking_update", args=[order.pk])
        confirmed_time = self._future_datetime_input(days=2)
        self.client.post(
            update_url,
            {
                "status": LPGSupplyRequest.Status.READY_TO_GO,
                "delivery_at": confirmed_time,
                "delivered_at": "",
            },
        )
        delivered_time = timezone.localtime(timezone.now() - timedelta(minutes=1))
        delivered_input = delivered_time.strftime("%Y-%m-%dT%H:%M")

        response = self.client.post(
            update_url,
            {
                "status": LPGSupplyRequest.Status.DELIVERED,
                "delivery_at": confirmed_time,
                "delivered_at": delivered_input,
            },
        )

        self.assertRedirects(
            response,
            self.tracking_url,
            fetch_redirect_response=False,
        )
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.DELIVERED)
        self.assertIsNone(order.active_owner)
        self.assertEqual(
            order.delivered_at.strftime("%Y-%m-%dT%H:%M"),
            delivered_input,
        )

    def test_delivered_status_requires_a_past_actual_delivery_time(self):
        order = self._create_supply_request(
            status=LPGSupplyRequest.Status.READY_TO_GO,
            delivery_at=timezone.now() + timedelta(days=1),
        )
        self.client.force_login(self.operator)
        update_url = reverse("order_tracking_update", args=[order.pk])

        response = self.client.post(
            update_url,
            {
                "status": LPGSupplyRequest.Status.DELIVERED,
                "delivery_at": self._future_datetime_input(days=1),
                "delivered_at": self._future_datetime_input(days=2),
            },
            follow=True,
        )

        self.assertContains(response, "Actual delivery date and time cannot be in the future.")
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.READY_TO_GO)
        self.assertIsNone(order.delivered_at)

    def test_order_status_cannot_move_backward(self):
        order = self._create_supply_request(
            status=LPGSupplyRequest.Status.READY_TO_GO,
            delivery_at=timezone.now() + timedelta(days=1),
        )
        self.client.force_login(self.operator)

        response = self.client.post(
            reverse("order_tracking_update", args=[order.pk]),
            {
                "status": LPGSupplyRequest.Status.PREPARING,
                "delivery_at": self._future_datetime_input(days=1),
                "delivered_at": "",
            },
            follow=True,
        )

        self.assertContains(response, "Orders cannot move backward in the tracking workflow.")
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.READY_TO_GO)

    def test_ready_status_requires_a_confirmed_delivery_time(self):
        order = self._create_supply_request()
        self.client.force_login(self.operator)

        response = self.client.post(
            reverse("order_tracking_update", args=[order.pk]),
            {"status": LPGSupplyRequest.Status.READY_TO_GO, "delivery_at": ""},
        )

        self.assertRedirects(
            response,
            self.tracking_url,
            fetch_redirect_response=False,
        )
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.PREPARING)
        self.assertIsNone(order.delivery_at)

    def test_staff_cannot_confirm_a_past_delivery_time(self):
        order = self._create_supply_request()
        past_time = timezone.localtime(timezone.now() - timedelta(days=1))
        self.client.force_login(self.operator)

        self.client.post(
            reverse("order_tracking_update", args=[order.pk]),
            {
                "status": LPGSupplyRequest.Status.READY_TO_GO,
                "delivery_at": past_time.strftime("%Y-%m-%dT%H:%M"),
            },
        )

        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.PREPARING)
        self.assertIsNone(order.delivery_at)

    def test_only_staff_can_view_or_update_orders(self):
        order = self._create_supply_request()
        update_url = reverse("order_tracking_update", args=[order.pk])

        self.assertEqual(self.client.get(self.tracking_url).status_code, 302)
        self.assertEqual(
            self.client.post(
                update_url,
                {
                    "status": LPGSupplyRequest.Status.READY_TO_GO,
                    "delivery_at": self._future_datetime_input(days=2),
                },
            ).status_code,
            302,
        )
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.PREPARING)

    def test_order_update_endpoint_rejects_get(self):
        order = self._create_supply_request()
        self.client.force_login(self.operator)

        response = self.client.get(
            reverse("order_tracking_update", args=[order.pk])
        )

        self.assertEqual(response.status_code, 405)

    def test_order_update_requires_csrf_token(self):
        order = self._create_supply_request()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.operator)

        response = client.post(
            reverse("order_tracking_update", args=[order.pk]),
            {
                "status": LPGSupplyRequest.Status.READY_TO_GO,
                "delivery_at": self._future_datetime_input(days=2),
            },
        )

        self.assertEqual(response.status_code, 403)
        order.refresh_from_db()
        self.assertEqual(order.status, LPGSupplyRequest.Status.PREPARING)
        self.assertIsNone(order.delivery_at)

    def test_member_dashboard_shows_only_own_supply_requests(self):
        self._create_tank(remaining="2.00", capacity="14.20")
        LPGSupplyRequest.objects.create(
            user=self.member,
            request_type=LPGSupplyRequest.RequestType.REPLACEMENT,
        )
        LPGSupplyRequest.objects.create(
            user=self.other_member,
            request_type=LPGSupplyRequest.RequestType.REFILL,
        )

        response = self.client.get(self.member_dashboard_url)

        self.assertContains(response, "Cylinder replacement")
        self.assertNotContains(response, "Your refill request")
        self.assertEqual(
            list(response.context["lpg_supply_requests"]),
            list(LPGSupplyRequest.objects.filter(user=self.member)),
        )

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
