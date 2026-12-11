from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from razorpay.errors import GatewayError, SignatureVerificationError

from .models import Packagecategory, Payment, booking, packages, registermodel


@override_settings(RAZORPAY_KEY_ID="test-key", RAZORPAY_KEY_SECRET="test-secret")
class BookingPaymentTests(TestCase):
    def setUp(self):
        self.customer = registermodel.objects.create(
            fullname="Client", email="client@example.com", phone=1234567890,
        )
        self.package = packages.objects.create(package_price=2000.01)
        self.client = self.signed_in_client(self.customer)
        self.details = {
            "package_id": self.package.pk,
            "date": "2035-01-01T10:00",
            "location": "Ahmedabad",
            "bhkType": "2 BHK",
            "propertySize": "900",
            "services": ["Color Combination", "Color Combination"],
            "terms": "on",
            "total_price": "1",
        }
        self.payment_details = {
            "razorpay_order_id": "order_test",
            "razorpay_payment_id": "pay_test",
            "razorpay_signature": "signed",
        }

    def signed_in_client(self, customer):
        client = Client()
        session = client.session
        session.update({"log_id": customer.pk, "log_role": "client"})
        session.save()
        return client

    def create_order(self, gateway):
        gateway.order.create.return_value = {"id": "order_test"}
        response = self.client.post(reverse("featchbooking"), self.details)
        checkout_url = reverse("payment_page", args=["order_test"])
        self.assertRedirects(response, checkout_url)
        return Payment.objects.get()

    @patch("myapp.views.razorpay_client")
    def test_booking_prices_deposit_from_package_and_services(self, gateway_client):
        gateway = gateway_client.return_value
        self.client.post(reverse("add_package_to_cart", args=[self.package.pk]))
        payment = self.create_order(gateway)
        order = gateway.order.create.call_args.args[0]
        self.assertEqual(order["amount"], 125001)
        self.assertEqual(payment.booking.totalamount, 2500.01)
        self.assertEqual(payment.amount, 1250.01)
        self.assertEqual(payment.booking.status, "Pending")
        self.assertContains(self.client.get(reverse("managebooking")), "Resume Payment")
        self.assertContains(self.client.get(reverse("package_cart")), "Your cart is empty.")

    def test_cart_adds_once_and_removes_by_post(self):
        cart_url = reverse("package_cart")
        add_url = reverse("add_package_to_cart", args=[self.package.pk])
        remove_url = reverse("remove_package_from_cart", args=[self.package.pk])

        self.assertEqual(self.client.get(add_url).status_code, 405)
        for _ in range(2):
            self.assertRedirects(self.client.post(add_url), cart_url)
        self.assertContains(self.client.get(cart_url), reverse("booking", args=[self.package.pk]), count=1)
        self.assertEqual(self.client.get(remove_url).status_code, 405)
        self.assertRedirects(self.client.post(remove_url), cart_url)
        self.assertContains(self.client.get(cart_url), "Your cart is empty.")

    def test_package_pages_offer_cart_to_clients(self):
        category = Packagecategory.objects.create(Packcatname="Residential")
        self.package.package_type = category
        self.package.save(update_fields=["package_type"])
        add_url = reverse("add_package_to_cart", args=[self.package.pk])
        for url in ("/showpackage", f"/singlepackage/{self.package.pk}", f"/categorywisepackage/{category.pk}"):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), f'action="{add_url}"')
                self.assertNotContains(Client().get(url), f'action="{add_url}"')

    def test_home_chat_links_to_cart_for_clients(self):
        cart_link = f'href="{reverse("package_cart")}"'
        self.assertContains(self.client.get(reverse("index")), cart_link, count=3)
        self.assertNotContains(Client().get(reverse("index")), cart_link)

    @patch("myapp.views.razorpay_client")
    def test_gateway_failure_keeps_form_without_creating_booking(self, gateway_client):
        gateway_client.return_value.order.create.side_effect = GatewayError("Unavailable")
        response = self.client.post(reverse("featchbooking"), self.details)
        self.assertContains(response, "We could not start checkout.")
        self.assertContains(response, "Ahmedabad")
        self.assertFalse(booking.objects.exists())

    @override_settings(RAZORPAY_KEY_ID="", RAZORPAY_KEY_SECRET="")
    def test_missing_keys_shows_readable_checkout_error(self):
        response = self.client.post(reverse("featchbooking"), self.details)
        self.assertContains(response, "Online payments are currently unavailable.")
        self.assertNotContains(response, "__all__")
        self.assertFalse(booking.objects.exists())

    @patch("myapp.views.razorpay_client")
    def test_only_owner_can_verify_and_signature_and_capture_are_required(self, gateway_client):
        gateway = gateway_client.return_value
        payment = self.create_order(gateway)
        other_customer = registermodel.objects.create(
            fullname="Other client", email="other@example.com", phone=1234567890,
        )
        other_client = self.signed_in_client(other_customer)
        verify_url = reverse("payment-success")
        self.assertEqual(other_client.post(verify_url, self.payment_details).status_code, 404)
        self.assertEqual(other_client.get(reverse("payment_page", args=["order_test"])).status_code, 404)

        gateway.utility.verify_payment_signature.side_effect = SignatureVerificationError("Invalid")
        self.assertEqual(self.client.post(verify_url, self.payment_details).status_code, 400)
        gateway.payment.fetch.assert_not_called()
        gateway.utility.verify_payment_signature.side_effect = None
        provider_payment = {
            "id": "pay_test", "order_id": "order_test", "currency": "INR",
            "amount": 125001, "status": "authorized",
        }
        gateway.payment.fetch.return_value = provider_payment
        self.assertEqual(self.client.post(verify_url, self.payment_details).status_code, 409)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "Pending")

        provider_payment["status"] = "captured"
        for _ in range(2):
            response = self.client.post(verify_url, self.payment_details)
            self.assertEqual(response.json()["redirect"], reverse("managebooking"))
        payment.refresh_from_db()
        self.assertEqual(payment.status, "Completed")
        self.assertEqual(payment.razorpay_payment_id, "pay_test")
        self.assertEqual(payment.booking.status, "Confirmed")
        self.assertEqual(gateway.payment.fetch.call_count, 2)

    @patch("myapp.views.razorpay_client")
    def test_status_check_recovers_payment_after_checkout_is_closed(self, gateway_client):
        gateway = gateway_client.return_value
        payment = self.create_order(gateway)
        gateway.order.payments.return_value = {"items": [{
            "id": "pay_test", "order_id": "order_test", "currency": "INR",
            "amount": 125001, "status": "captured",
        }]}
        response = self.client.post(reverse("payment-success"), {
            "razorpay_order_id": "order_test", "action": "check",
        })
        self.assertEqual(response.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "Completed")
        self.assertEqual(payment.booking.status, "Confirmed")
