from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser, Supplier
from dashboard.features.member_dashboard.models import LPGProduct, MemberTank


class ProfileFeatureTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="member",
            password="TankWatch-Test-2026!",
        )
        supplier = Supplier.objects.get(supplier_name="Solane")
        self.product = LPGProduct.objects.get(
            supplier=supplier,
            product_name="Solane",
            tank_size=MemberTank.TankSize.MEDIUM,
        )
        self.client.force_login(self.user)

    def test_profile_page_renders_and_updates_current_user(self):
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse("profile"),
            {
                "first_name": "Updated",
                "last_name": "Member",
                "email": "updated@example.com",
                "contact_number": "123456789",
                "product": self.product.pk,
            },
        )

        self.assertRedirects(response, reverse("member_dashboard"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")
        self.assertEqual(self.user.email, "updated@example.com")

    def test_member_can_save_lpg_tank_setup_and_change_it(self):
        response = self.client.post(
            reverse("profile"),
            {
                "first_name": "Test",
                "last_name": "Member",
                "email": "member@example.com",
                "contact_number": "",
                "product": self.product.pk,
            },
        )

        self.assertRedirects(response, reverse("member_dashboard"))
        tank = MemberTank.objects.get(user=self.user)
        self.assertTrue(tank.setup_complete)
        self.assertEqual(tank.tank_size, MemberTank.TankSize.MEDIUM)
        self.assertEqual(tank.lpg_brand, "Solane")
        self.assertEqual(tank.product, self.product)
        self.assertEqual(tank.capacity_kg, 22)
