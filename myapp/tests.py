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
        from django.contrib.auth.models import User

        # The chat widget requires the Django identity established at website login.
        self.client.force_login(User.objects.create_user(username=self.customer.email))
        cart_link = f'href="{reverse("package_cart")}"'
        self.assertContains(self.client.get(reverse("index")), cart_link, count=3)
        self.assertNotContains(Client().get(reverse("index")), cart_link)

    @patch("myapp.views.razorpay_client")
    def test_invalid_booking_details_do_not_start_checkout(self, gateway_client):
        for fields, error in (
            ({"date": "2000-01-01T10:00"}, "Choose a booking date and time in the future."),
            ({"propertySize": "0"}, "greater than or equal to 1"),
            ({"services": ["Unlisted service"]}, "Select a valid choice"),
            ({"terms": ""}, "This field is required."),
        ):
            with self.subTest(fields=fields):
                response = self.client.post(reverse("featchbooking"), {**self.details, **fields})
                self.assertContains(response, error)
        gateway_client.assert_not_called()
        self.assertFalse(booking.objects.exists())

    @patch("myapp.views.razorpay_client")
    def test_oversized_checkout_fields_are_rejected(self, gateway_client):
        payment = self.create_order(gateway_client.return_value)
        gateway_client.reset_mock()
        for field in self.payment_details:
            with self.subTest(field=field):
                response = self.client.post(reverse("payment-success"), {
                    **self.payment_details, field: "x" * 101,
                })
                self.assertEqual(response.status_code, 400)
        gateway = gateway_client.return_value
        gateway.utility.verify_payment_signature.assert_not_called()
        gateway.payment.fetch.assert_not_called()
        payment.refresh_from_db()
        self.assertEqual(payment.status, "Pending")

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
    def test_incomplete_checkout_response_does_not_create_records(self, gateway_client):
        for payload in (None, {}, {"id": ""}, {"id": "x" * 101}):
            gateway_client.return_value.order.create.return_value = payload
            response = self.client.post(reverse("featchbooking"), self.details)
            self.assertContains(response, "We could not start checkout")
        self.assertFalse(booking.objects.exists())
        self.assertFalse(Payment.objects.exists())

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


class SiteRegressionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from .models import AIRoomDesign, DesignVersion, Portfoliocategory, portfolio

        cls.customer = registermodel.objects.create(fullname="Client", email="client@example.com", phone=1234567890)
        cls.designer = registermodel.objects.create(
            fullname="Designer", email="designer@example.com", phone=1234567890, Role="designer",
        )
        cls.category = Packagecategory.objects.create(Packcatname="Residential")
        cls.package = packages.objects.create(package_price=100, package_type=cls.category, Designerid=cls.designer)
        cls.style = Portfoliocategory.objects.create(Portcatname="Modern")
        cls.portfolio = portfolio.objects.create(
            Designer_Name="Designer", designstyle=cls.style, Designerid=cls.designer,
        )
        cls.design = AIRoomDesign.objects.create(client=cls.customer, room_size="Large", status="completed")
        cls.version = DesignVersion.objects.create(design=cls.design, version=1, room_size="Small")

    def sign_in(self, user):
        session = self.client.session
        session.update({"log_id": user.pk, "log_role": user.Role, "log_name": user.fullname})
        session.save()

    def assert_shared_layout(self, response):
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, 'id="site-header"', count=1)
        self.assertContains(response, '<footer class="w3l-footer-22">', count=1)
        self.assertContains(response, 'js/theme-change.js', count=1)

    def test_public_pages_render(self):
        urls = (
            "/", "/about/", "/contact", "/login", "/Register", "/forgot-password/", "/ShowReview",
            "/showpackage", "/showportfolio/", "/Commercial", "/Residential",
            f"/singlepackage/{self.package.pk}", f"/categorywisepackage/{self.category.pk}",
            f"/singleportfolio/{self.portfolio.pk}", f"/categorywiseportfolio/{self.style.pk}",
        )
        for url in urls:
            with self.subTest(url=url):
                self.assert_shared_layout(self.client.get(url))
        image_page = self.client.get(reverse("full_image", args=[self.package.pk]))
        self.assert_shared_layout(image_page)
        self.assertContains(
            image_page,
            reverse("categorywisepackage", args=[self.category.pk]),
        )
        self.assertContains(self.client.get(reverse("contact")), "<h1>")
        self.assertRedirects(self.client.get("/chat/chat/"), "/")

    def test_signed_in_pages_render(self):
        self.sign_in(self.customer)
        urls = (
            "package_cart", "managebooking", "payment_history", "review",
            "ai_room_designer", "ai_room_history", "ai_saved_designs",
        )
        for name in urls:
            with self.subTest(name=name):
                self.assert_shared_layout(self.client.get(reverse(name)))
        for name in ("booking", "ai_room_result", "ai_room_edit", "ai_room_versions"):
            with self.subTest(name=name):
                pk = self.package.pk if name == "booking" else self.design.pk
                self.assert_shared_layout(self.client.get(reverse(name, args=[pk])))

        self.sign_in(self.designer)
        for name in ("addpackage", "addportfolio", "managepackage", "manageportfolio", "desmanagebooking"):
            with self.subTest(name=name):
                self.assert_shared_layout(self.client.get(reverse(name)))
        self.assertEqual(self.client.get(reverse("edit_package", args=[self.package.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("editportfolio", args=[self.portfolio.pk])).status_code, 200)

    def test_registration_validation_and_login(self):
        registration_url = reverse("fetchregisterdata")
        data = {"fullname": "New Client", "email": "New@example.com", "phone": "1234567890",
                "password": "Testpass1", "confirmpassword": "Testpass1", "role": "designer"}
        self.assertEqual(self.client.get(registration_url).status_code, 405)
        self.assertNotContains(self.client.get(reverse("registerpage")), 'name="Identy_Card"')
        self.assertContains(self.client.post(registration_url, {**data, "fullname": ""}), "This field is required.")
        self.assertRedirects(self.client.post(registration_url, data), reverse("login"))
        self.assertContains(self.client.post(registration_url, {**data, "email": "NEW@example.com"}),
                            "An account already uses this email address.")

        account = registermodel.objects.get(email="new@example.com")
        self.assertEqual(account.Role, "client")
        self.assertFalse(account.Identy_Card)
        self.assertRedirects(self.client.post(reverse("checklogindata"), {
            "email": "NEW@example.com", "password": "Testpass1",
        }), "/")
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), "/")

    def test_legacy_designer_can_access_designer_pages_after_login(self):
        from django.contrib.auth.hashers import make_password

        self.designer.Role = "Designer"
        self.designer.password = make_password("Testpass1")
        self.designer.save(update_fields=["Role", "password"])

        self.assertRedirects(self.client.post(reverse("checklogindata"), {
            "email": self.designer.email, "password": "Testpass1",
        }), "/")
        self.assertContains(self.client.get(reverse("manageportfolio")), "My Portfolio")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_new_password_requires_the_current_verified_code(self):
        reset_url = reverse("forgot_password")
        self.assertRedirects(self.client.post(reset_url, {"email": self.customer.email}), reverse("verify_otp"))
        self.customer.refresh_from_db()
        self.assertRedirects(self.client.post(reverse("verify_otp"), {"otp": self.customer.reset_otp}),
                             reverse("new_password"))
        self.assertRedirects(self.client.post(reset_url, {"email": self.designer.email}), reverse("verify_otp"))
        self.assertRedirects(self.client.post(reverse("new_password"), {
            "password": "Testpass1", "confirm": "Testpass1",
        }), reset_url)
        self.designer.refresh_from_db()
        self.assertIsNotNone(self.designer.reset_otp)
        self.assertRedirects(self.client.post(reset_url, {"email": self.designer.email}), reverse("verify_otp"))
        self.designer.refresh_from_db()
        self.assertRedirects(self.client.post(reverse("verify_otp"), {"otp": self.designer.reset_otp}),
                             reverse("new_password"))
        password = "A new passphrase!"
        self.assertRedirects(self.client.post(reverse("new_password"), {
            "password": password, "confirm": password,
        }), reverse("login"))
        self.designer.refresh_from_db()
        self.assertIsNone(self.designer.reset_otp)
        self.assertRedirects(self.client.post(reverse("checklogindata"), {
            "email": self.designer.email, "password": password,
        }), reverse("index"))

    def test_form_errors_and_review_name_from_account(self):
        from .models import contact, review

        contact_url = reverse("fetchcontactdata")
        self.assertEqual(self.client.get(contact_url).status_code, 405)
        self.assertContains(self.client.post(contact_url), "This field is required.")
        self.assertRedirects(self.client.post(contact_url, {
            "name": "User", "email": "user@example.com", "subject": "Room",
            "mno": "+91 12345 67890", "message": "Hello!",
        }), reverse("contact"))
        self.assertEqual(contact.objects.get().phone_number, 911234567890)

        self.sign_in(self.customer)
        url = reverse("fetchreviewdata")
        self.assertContains(self.client.post(url, {"star": "6", "review": "Great"}), "less than or equal to 5")
        self.assertRedirects(self.client.post(url, {"star": "5", "review": "Great", "name": "Other"}), reverse("review"))
        self.assertEqual(review.objects.get().name, self.customer.fullname)

    def test_designer_dashboard_and_lists_only_show_owned_work(self):
        from django.utils import timezone
        from .models import portfolio

        other = registermodel.objects.create(
            fullname="Other", email="other@example.com", phone=1234567800, Role="designer",
        )
        other_package = packages.objects.create(Designerid=other, package_price=200)
        portfolio.objects.create(Designerid=other, designstyle=self.style)
        for package, name in [(self.package, "My client"), (other_package, "Other client")]:
            booking.objects.create(
                package_id=package, Client_Name=name, date_time=timezone.now(), propertySize=500,
            )
        self.sign_in(self.designer)
        dashboard = self.client.get(reverse("index"))
        self.assert_shared_layout(dashboard)
        for key in ("portfolio_count", "package_count", "booking_count"):
            self.assertEqual(dashboard.context[key], 1)
        for response in (dashboard, self.client.get(reverse("desmanagebooking"))):
            self.assertContains(response, "My client")
            self.assertNotContains(response, "Other client")
        for page, item in (("manageportfolio", self.portfolio), ("managepackage", self.package)):
            response = self.client.get(reverse(page))
            self.assertEqual(list(response.context["data"]), [item])
        self.sign_in(self.customer)
        self.assertTemplateNotUsed(self.client.get(reverse("index")), "designer.html")

    def test_designer_form_errors_keep_submitted_values(self):
        self.sign_in(self.designer)
        response = self.client.post(reverse("fetchpackagedata"), {
            "Design_style": "Commercial", "category": "Kitchen", "price": "125",
            "services[]": ["Space Planning"],
        })
        self.assertContains(response, "Choose a category for the selected design type.")
        self.assertContains(response, 'value="Commercial" selected')
        self.assertContains(response, 'value="Space Planning" checked')
        self.assertContains(response, 'value="125"')
        response = self.client.post(reverse("fetchportfoliodata"), {
            "about": "Custom interiors", "Design_style": self.style.pk,
        })
        self.assertContains(response, "Custom interiors</textarea>")
        self.assertContains(response, f'value="{self.style.pk}" selected')
        self.assertNotContains(response, "updateCategories()")

    def test_designer_mutations_validate_input_and_ownership(self):
        existing_package = packages.objects.create(package_price=50, package_type=self.category)
        self.sign_in(self.designer)
        for name in ("fetchpackagedata", "fetchportfoliodata"):
            url = reverse(name)
            self.assertEqual(self.client.get(url).status_code, 405)
            self.assertContains(self.client.post(url), "This field is required.")
        delete_url = reverse("deletepackage", args=[existing_package.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 405)
        self.assertEqual(self.client.post(delete_url).status_code, 404)
        self.assertRedirects(self.client.post(reverse("deletepackage", args=[self.package.pk])), reverse("managepackage"))
        self.assertFalse(packages.objects.filter(pk=self.package.pk).exists())

    @patch("myapp.views.generate_room_design")
    def test_room_edit_rejects_blank_and_oversized_prompts(self, generate_design):
        self.sign_in(self.customer)
        url = reverse("ai_room_edit", args=[self.design.pk])
        for prompt, error in (
            ("   ", "Please enter what you want to change."),
            ("x" * 2001, "Enter up to 2,000 characters."),
        ):
            with self.subTest(prompt_length=len(prompt)):
                self.assertContains(self.client.post(url, {"edit_prompt": prompt}, follow=True), error)
        generate_design.assert_not_called()
        self.assertFalse(self.design.__class__.objects.filter(parent_design=self.design).exists())

    def test_restoring_design_preserves_room_size_in_version_history(self):
        self.sign_in(self.customer)
        url = reverse("restore_design_version", args=[self.design.pk, self.version.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertRedirects(self.client.post(url), reverse("ai_room_result", args=[self.design.pk]))
        self.design.refresh_from_db()
        self.assertEqual(self.design.room_size, "Small")
        self.assertEqual(self.design.design_versions.get(version=2).room_size, "Large")

    @patch("myapp.views.generate_room_design")
    def test_room_generation_validates_upload_and_protects_room_files(self, generate_design):
        from base64 import b64encode
        from io import BytesIO
        from tempfile import TemporaryDirectory

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from .models import AIRoomDesign

        self.sign_in(self.customer)
        url = reverse("ai_room_designer")
        fields = {
            "room_type": "Dining Room", "design_style": "Modern", "color_theme": "Warm",
            "lighting": "Natural", "budget": "Budget", "prompt": "Add seating.",
        }
        response = self.client.post(url, {
            **fields, "room_image": SimpleUploadedFile("invalid.png", b"text", content_type="image/png"),
        })
        self.assertContains(response, "Upload a valid image")
        generate_design.assert_not_called()

        png = BytesIO()
        Image.new("RGB", (2, 2)).save(png, format="PNG")
        generate_design.return_value = b64encode(png.getvalue()).decode()
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(url, {
                **fields, "room_image": SimpleUploadedFile("room.png", png.getvalue(), content_type="image/png"),
            })
            design = AIRoomDesign.objects.exclude(pk=self.design.pk).get()
            self.assertRedirects(response, reverse("ai_room_result", args=[design.pk]))
            self.assertEqual(design.status, "completed")
            for image in (design.original_image, design.generated_image):
                owner_response = self.client.get(image.url)
                self.assertEqual(owner_response.status_code, 200)
                self.assertEqual(owner_response["Cache-Control"], "private, no-store")
                self.assertEqual(b"".join(owner_response.streaming_content), png.getvalue())
                self.assertEqual(Client().get(image.url).status_code, 404)
            self.sign_in(self.designer)
            self.assertEqual(self.client.get(design.original_image.url).status_code, 404)

    def test_legacy_identity_card_is_private_and_public_portfolio_images_render(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            photos = Path(media_root) / "photos"
            photos.mkdir()
            (photos / "card.png").write_bytes(b"identity card")
            (photos / "portfolio.png").write_bytes(b"public portfolio")
            registermodel.objects.filter(pk=self.customer.pk).update(Identy_Card="photos/card.png")
            self.assertEqual(self.client.get("/media/photos/card.png").status_code, 404)
            public_response = self.client.get("/media/photos/portfolio.png")
            self.assertEqual(public_response.status_code, 200)
            self.assertEqual(b"".join(public_response.streaming_content), b"public portfolio")

            self.sign_in(self.customer)
            card_response = self.client.get("/media/photos/card.png")
            self.assertEqual(card_response.status_code, 200)
            self.assertEqual(b"".join(card_response.streaming_content), b"identity card")


    def test_admin_forms_keep_password_hash_out_of_pages_and_hash_password_changes(self):
        from django.contrib.auth.hashers import check_password, make_password
        from django.contrib.auth.models import User

        self.customer.password = make_password("Old admin-managed password")
        self.customer.Identy_Card = "identity_cards/existing.png"
        self.customer.save(update_fields=["password", "Identy_Card"])
        staff = User.objects.create_superuser("site-admin", "admin@example.com", "Admin password")
        self.client.force_login(staff)
        self.assertNotContains(
            self.client.get(reverse("admin:myapp_registermodel_changelist")), self.customer.password,
        )
        self.assertEqual(self.client.get(reverse("admin:myapp_packages_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:myapp_portfolio_changelist")).status_code, 200)
        change_url = reverse("admin:myapp_registermodel_change", args=[self.customer.pk])
        self.assertNotContains(self.client.get(change_url), self.customer.password)
        data = {
            "fullname": self.customer.fullname, "email": self.customer.email,
            "phone": self.customer.phone, "Role": self.customer.Role, "password": "",
        }
        old_hash = self.customer.password
        self.assertEqual(self.client.post(change_url, data).status_code, 302)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.password, old_hash)
        self.assertEqual(self.client.post(change_url, {**data, "password": "New admin password"}).status_code, 302)
        self.customer.refresh_from_db()
        self.assertTrue(check_password("New admin password", self.customer.password))


class ProjectAdminTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User

        self.staff = User.objects.create_user("operator", is_staff=True)
        self.url = reverse("admin:index")

    def test_dashboard_is_staff_only_and_obeys_model_permissions(self):
        from django.contrib.auth.models import Permission

        self.assertRedirects(self.client.get(self.url), reverse("admin:login") + "?next=/admin/")
        self.staff.user_permissions.add(Permission.objects.get(codename="view_review"))
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertContains(response, "Reviews")
        self.assertNotContains(response, "Website accounts")
        self.assertNotContains(response, "Completed payments")
        self.assertNotContains(response, reverse("admin:myapp_review_add"))
        self.assertEqual(self.client.get(reverse("admin:myapp_payment_changelist")).status_code, 403)

    def test_account_viewer_cannot_see_password_or_reset_code(self):
        from django.contrib.auth.models import Permission

        account = registermodel.objects.create(
            fullname="Viewer test", email="viewer@example.com", phone=9876543210,
            password="sensitive-hash", reset_otp="832175",
        )
        self.staff.user_permissions.add(Permission.objects.get(codename="view_registermodel"))
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:myapp_registermodel_change", args=[account.pk]))
        self.assertContains(response, "Viewer test")
        self.assertNotContains(response, "sensitive-hash")
        self.assertNotContains(response, "832175")

    def test_all_management_links_and_searches_open(self):
        self.staff.is_superuser = True
        self.staff.save()
        self.client.force_login(self.staff)
        response = self.client.get(self.url)
        self.assertContains(response, "project-admin.css")
        self.assertContains(response, "Design versions")
        self.assertContains(response, "Chat design details")
        for entries in response.context["sections"].values():
            for entry in entries:
                with self.subTest(model=entry["name"]):
                    self.assertEqual(self.client.get(entry["admin_url"], {"q": "sample"}).status_code, 200)
                    if entry["add_url"]:
                        self.assertEqual(self.client.get(entry["add_url"]).status_code, 200)
        for label, value, url in response.context["metrics"]:
            with self.subTest(metric=label):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_dashboard_counts_only_completed_payments_and_keeps_them_read_only(self):
        from django.utils import timezone

        self.staff.is_superuser = True
        self.staff.save()
        self.client.force_login(self.staff)
        order = booking.objects.create(date_time=timezone.now(), propertySize=100, status="Pending")
        paid = Payment.objects.create(booking=order, amount=125, status="Completed", razorpay_signature="private-signature")
        Payment.objects.create(booking=order, amount=90, status="Pending")
        self.assertContains(self.client.get(self.url), "125.00")
        url = reverse("admin:myapp_payment_change", args=[paid.pk])
        self.assertNotContains(self.client.get(url), "private-signature")
        self.assertEqual(self.client.post(url, {"amount": 0}).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:myapp_payment_delete", args=[paid.pk])).status_code, 403)
