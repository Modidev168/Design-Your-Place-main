"""Regression coverage for the admin audit. Never use live credentials or media."""
from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import Group, Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from requests.exceptions import Timeout

from chatbot.models import ChatConversation, ChatMessage, DesignContext
from .ai_service import generate_room_design
from .models import (AIRoomDesign, DesignVersion, Packagecategory, Payment, Portfoliocategory,
                     booking, category, contact, packages, portfolio, registermodel, review)


def url(model, action, record=None):
    return reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_{action}",
                   args=[record.pk] if record else [])


def picture():
    stream = BytesIO()
    Image.new("RGB", (4, 4)).save(stream, format="PNG")
    return SimpleUploadedFile("sample.png", stream.getvalue(), content_type="image/png")


class AdminAuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser("owner", "owner@example.org", "Testing-person-779")
        cls.designer = registermodel.objects.create(fullname="Studio", email="studio@example.org",
                                                    phone=9123456789, Role="designer")
        cls.kind = Packagecategory.objects.create(Packcatname="Studio")
        cls.style = Portfoliocategory.objects.create(Portcatname="Modern")
        cls.chat = ChatConversation.objects.create(user=cls.owner, title="Living room")

    def setUp(self):
        self.client.force_login(self.owner)
        self.enterContext(override_settings(MEDIA_ROOT=self.enterContext(TemporaryDirectory())))

    def cycle(self, model, fields, key, updated):
        response = self.client.post(url(model, "add"), fields)
        self.assertEqual(response.status_code, 302, getattr(response, "context_data", {}).get("errors"))
        obj = model.objects.latest("pk")
        self.assertEqual(self.client.get(url(model, "change", obj)).status_code, 200)
        data = {k: v for k, v in fields.items() if not hasattr(v, "read")}
        data[key] = updated
        if model == registermodel:
            data["password"] = ""
        response = self.client.post(url(model, "change", obj), data)
        self.assertEqual(response.status_code, 302, getattr(response, "context_data", {}).get("errors"))
        obj.refresh_from_db()
        self.assertEqual(getattr(obj, key), updated)
        self.assertEqual(self.client.get(url(model, "history", obj)).status_code, 200)
        self.assertEqual(self.client.get(url(model, "delete", obj)).status_code, 200)
        self.assertEqual(self.client.post(url(model, "delete", obj), {"post": "yes"}).status_code, 302)
        self.assertFalse(model.objects.filter(pk=obj.pk).exists())

    def test_catalog_crud(self):
        self.cycle(category, {"catname": "Office"}, "catname", "Bedroom")
        self.cycle(Packagecategory, {"Packcatname": "New type"}, "Packcatname", "Premium")
        self.cycle(Portfoliocategory, {"Portcatname": "Simple"}, "Portcatname", "Classic")
        self.cycle(packages, dict(Designerid=self.designer.pk, Designer_Name="Designer",
            package_category="Kitchen", package_type=self.kind.pk, package_design_style="Residential",
            BhkType="2 BHK", package_desc="Home", package_img=picture(), time_duration="2 weeks",
            package_price="1800.75", ExtraServices=["Lighting Design"]), "package_desc", "New kitchen")
        self.cycle(portfolio, dict(Designerid=self.designer.pk, Designer_Name="Designer", sampleimage=picture(),
            designstyle=self.style.pk, aboutyourself="Studio", designerskill="Planning", experience="3 years"),
            "experience", "4 years")

    def test_contact_review_and_conversation_crud(self):
        self.cycle(contact, dict(name="Visitor", email="visit@example.org", phone_number="9123456789",
            subject="Pricing", message="Please call"), "subject", "Consultation")
        self.cycle(review, {"name":"Riya", "star":"5", "review":"Helpful"}, "review", "Very helpful")
        self.cycle(ChatConversation, dict(user=self.owner.pk, title="Study"), "title", "Study room")
        self.cycle(ChatMessage, dict(conversation=self.chat.pk, role="assistant", content="Hello"),
                   "content", "Good morning")
        self.cycle(DesignContext, dict(conversation=self.chat.pk, design_style="Simple"), "design_style", "Modern")

    def test_accounts_groups_and_staff_lifecycle(self):
        self.cycle(registermodel, dict(fullname="Example", email="sample@example.org", phone="9876543210",
                   password="Sample-user-902", Role="client"), "fullname", "Updated client")
        self.cycle(Group, {"name": "Operations"}, "name", "Support")
        self.assertEqual(self.client.post(url(User, "add"), dict(username="helper", usable_password="true",
            password1="Staff-testing-543", password2="Staff-testing-543")).status_code, 302)
        staff = User.objects.get(username="helper")
        fields = dict(username="helper", date_joined_0="2025-01-01", date_joined_1="12:00", is_staff="on")
        for enabled in (False, True):
            data = {**fields, **({"is_active": "on"} if enabled else {})}
            self.assertEqual(self.client.post(url(User, "change", staff), data).status_code, 302)
            staff.refresh_from_db()
            self.assertEqual(staff.is_active, enabled)
        self.assertEqual(self.client.post(url(User, "delete", staff), {"post": "yes"}).status_code, 302)
        self.assertFalse(User.objects.filter(pk=staff.pk).exists())

    def test_validation_does_not_store_invalid_values(self):
        bad = dict(fullname="a"*21, phone="-1", password="12345678", email="broken", Role="client")
        response = self.client.post(url(registermodel, "add"), bad)
        for key in ("password", "phone", "email", "fullname"):
            self.assertIn(key, response.context["adminform"].form.errors)
        self.assertContains(self.client.post(url(Packagecategory, "add"), {"Packcatname":"studio"}),
                            "already in use")
        invalid = dict(package_price="-1", package_img=SimpleUploadedFile("test.png", b"invalid"))
        errors = self.client.post(url(packages, "add"), invalid).context["adminform"].form.errors
        self.assertIn("package_img", errors)
        self.assertIn("package_price", errors)
        upload = SimpleUploadedFile("big.png", picture().read() + bytes(10 * 1024 * 1024), content_type="image/png")
        self.assertContains(self.client.post(url(portfolio,"add"), {"sampleimage":upload}), "10 MB")
        self.assertFalse(packages.objects.exists())

    def test_read_only_records_and_no_access_to_unassigned_modules(self):
        room = AIRoomDesign.objects.create(client=self.designer)
        version = DesignVersion.objects.create(design=room, version=2)
        order = booking.objects.create(date_time=timezone.now(), propertySize=350)
        payment = Payment.objects.create(booking=order, amount=500)
        for model, record in ((DesignVersion,version),(Payment,payment)):
            for action in ("change","delete"):
                self.assertEqual(self.client.post(url(model,action,record), {"post":"yes"}).status_code, 403)
            self.assertTrue(model.objects.filter(pk=record.pk).exists())
        staff = User.objects.create_user("limited",is_staff=True)
        self.client.force_login(staff)
        for model in admin.site._registry:
            with self.subTest(model=model.__name__):
                self.assertEqual(self.client.get(url(model, "changelist")).status_code,403)
                self.assertEqual(self.client.post(url(model, "add"),{}).status_code,403)

    def test_bulk_action_and_safe_long_text(self):
        records = [review.objects.create(name="Person",star=4,review="A & B <sample>" * 350) for _ in range(2)]
        page = url(review, "changelist")
        self.assertContains(self.client.get(page), "A &amp; B &lt;sample&gt;")
        data = {"action":"delete_selected", "_selected_action":[record.pk for record in records]}
        self.assertEqual(self.client.post(page,data).status_code,200)
        self.assertEqual(review.objects.count(),2)
        self.assertEqual(self.client.post(page,{**data,"post":"yes"}).status_code,302)
        self.assertFalse(review.objects.exists())

    def test_dashboard_ranges_sorting_pagination_and_large_data(self):
        today = timezone.localdate()
        index = reverse("admin:index")
        self.assertContains(self.client.get(index), "No matching bookings")
        booking.objects.bulk_create([booking(date_time=timezone.now()-timedelta(days=i%30),
             Client_Name="Client" + str(i), status="Pending", propertySize=400, totalamount=i) for i in range(1000)])
        for period in ("today","week","month","mtd","year","all"):
            page = self.client.get(index,{"period":period,"sort":"-totalamount"})
            start = page.context["start"]
            records = booking.objects.all()
            if start:
                records = records.filter(date_time__date__range=(start,today))
            self.assertEqual(page.context["orders"].paginator.count,records.count())
            self.assertEqual(page.context["orders"][0].totalamount,records.order_by("-totalamount").first().totalamount)
        self.assertEqual(self.client.get(index,{"page":"9999"}).context["orders"].number,125)
        self.assertEqual(self.client.get(index,{"q":"Client999"}).context["orders"].paginator.count,1)
        self.assertContains(self.client.get(index,{"status":"Confirmed"}),"No matching bookings")

    def test_nullable_related_lists_have_bounded_queries(self):
        def measure():
            with CaptureQueriesContext(connection) as captured:
                self.client.get(url(packages,"changelist"))
            return len(captured)
        packages.objects.create(package_price=999,package_type=self.kind)
        before = measure()
        packages.objects.bulk_create([packages(package_price=999,package_type=self.kind) for _ in range(23)])
        self.assertLessEqual(measure(), before + 1)

    def test_admin_csrf_session_and_invalid_route(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.owner)
        self.assertEqual(browser.post(url(category,"add"),{"catname":"Test"}).status_code,403)
        self.assertFalse(category.objects.exists())
        self.assertEqual(browser.get("/admin/unknown-module/").status_code,404)
        browser.logout()
        self.assertEqual(browser.get(reverse("admin:index")).status_code,302)

    def test_admin_password_change_and_new_login(self):
        response = self.client.post(reverse("admin:password_change"), {
            "old_password": "Testing-person-779",
            "new_password1": "Test-suite-example-2281",
            "new_password2": "Test-suite-example-2281",
        })
        self.assertRedirects(response, reverse("admin:password_change_done"))
        self.client.logout()
        self.assertTrue(self.client.login(username="owner", password="Test-suite-example-2281"))

    def test_room_design_changes_preserve_owner_and_status(self):
        room = AIRoomDesign.objects.create(client=self.designer, status="failed")
        fields = dict(room_type="Office", design_style="Modern", prompt="Quiet office",
                      color_theme="Warm", lighting="Natural", budget="Medium",
                      status="completed", client="9999", is_saved="on")
        response = self.client.post(url(AIRoomDesign, "change", room), fields)
        self.assertEqual(response.status_code, 302)
        room.refresh_from_db()
        self.assertEqual((room.status,room.client,room.prompt), ("failed", self.designer, "Quiet office"))
        self.assertEqual(self.client.post(url(AIRoomDesign,"delete",room),{"post":"yes"}).status_code,302)
        self.assertFalse(AIRoomDesign.objects.filter(pk=room.pk).exists())

    def test_limited_account_operator_cannot_assign_admin_role(self):
        operator = User.objects.create_user("operator", is_staff=True)
        operator.user_permissions.add(Permission.objects.get(codename="change_registermodel"))
        self.client.force_login(operator)
        response = self.client.post(url(registermodel,"change", self.designer), {
            "fullname":"Studio","email":self.designer.email,"phone":"9123456789","Role":"admin","password":"",
        })
        self.assertEqual(response.status_code,200)
        self.designer.refresh_from_db()
        self.assertEqual(self.designer.Role,"designer")

    def test_analytics_months_and_previous_period(self):
        order = booking.objects.create(date_time=timezone.now(), propertySize=500, status="Confirmed")
        old = Payment.objects.create(booking=order, status="Completed", amount=100)
        Payment.objects.filter(pk=old.pk).update(created_at=timezone.now()-timedelta(days=1))
        Payment.objects.create(booking=order, status="Completed", amount=250)
        Payment.objects.create(booking=order, status="Pending", amount=125)
        context = self.client.get(reverse("admin:index"),{"period":"today"}).context
        totals = {item["label"]:item for item in context["cards"]}
        self.assertEqual(totals["Total revenue"]["change"], 150)
        series = {c["title"]:c["series"][0]["data"] for c in context["charts"]}
        self.assertEqual(series["Monthly revenue"],[250])
        self.assertEqual(series["Monthly bookings"],[1])
        self.assertEqual(sum(series["Payment status"]),2)

    @patch("myapp.views.generate_room_design", side_effect=Timeout())
    def test_failed_generation_is_recoverable(self, generate):
        session = self.client.session
        session.update({"log_role":"client","log_id":self.designer.pk})
        session.save()
        with self.assertLogs("myapp.views",level="ERROR"):
            result = self.client.post(reverse("ai_room_designer"), {
                "room_type":"Office", "design_style":"Modern", "prompt":"Warm light",
                "color_theme":"Warm", "lighting":"Natural", "budget":"Medium", "room_image":picture(),
            })
        self.assertRedirects(result, reverse("ai_room_designer"))
        self.assertEqual(AIRoomDesign.objects.get().status, "failed")
        generate.assert_called_once()

    @patch("myapp.ai_service.requests.post")
    def test_image_provider_missing_key_timeout_and_error(self, post):
        room = AIRoomDesign(client=self.designer)
        with self.settings(CLOUDFLARE_API_TOKEN=""):
            with self.assertRaises(RuntimeError):
                generate_room_design(room)
        post.assert_not_called()
        with self.settings(CLOUDFLARE_API_TOKEN="mock",CLOUDFLARE_ACCOUNT_ID="mock"):
            post.side_effect = Timeout()
            with self.assertRaises(Timeout):
                generate_room_design(room)
            post.side_effect = None
            post.return_value.status_code = 503
            with self.assertRaises(RuntimeError):
                generate_room_design(room)

    @override_settings(RAZORPAY_KEY_ID="mock", RAZORPAY_KEY_SECRET="mock")
    @patch("myapp.views.razorpay_client")
    def test_incomplete_gateway_response_keeps_order_pending(self, gateway):
        session = self.client.session
        session.update({"log_id":self.designer.pk,"log_role":"client"})
        session.save()
        order = booking.objects.create(client_id=self.designer, date_time=timezone.now(), propertySize=400,status="Pending")
        payment = Payment.objects.create(booking=order,amount=35,razorpay_order_id="test_order")
        for payload in (None,{},{"items":[{}]}):
            gateway.return_value.order.payments.return_value = payload
            response = self.client.post(reverse("payment-success"),{"action":"check","razorpay_order_id":"test_order"})
            self.assertEqual(response.status_code,503)
        payment.refresh_from_db()
        self.assertEqual(payment.status,"Pending")
