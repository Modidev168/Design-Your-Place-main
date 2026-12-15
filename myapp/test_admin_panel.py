from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from chatbot.models import ChatConversation, ChatMessage
from .models import AIRoomDesign, DesignVersion, Payment, booking, registermodel


class PanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_superuser("owner", "owner@example.org", "sample-password")
        cls.customer = registermodel.objects.create(fullname="Riya", email="test@example.org", phone=1234567890)
        cls.order = booking.objects.create(Client_Name="Riya", status="Confirmed", date_time=timezone.now(),
                                           location="Pune", package_type="Studio", propertySize=350, totalamount=500000)
        cls.payment = Payment.objects.create(booking=cls.order, status="Completed", amount=123456.75,
                                             razorpay_signature="do-not-show", razorpay_order_id="order_verified")
        cls.other = Payment.objects.create(booking=cls.order, amount=400, razorpay_order_id="pending_only")
        cls.thread = ChatConversation.objects.create(user=cls.user, title="Kitchen project")
        ChatMessage.objects.create(conversation=cls.thread, role="assistant", content="private reply")
        cls.design = AIRoomDesign.objects.create(client=cls.customer, status="completed", design_style="Minimalist",
                                                 chat_conversation=cls.thread, generated_image="ai_rooms/generated/test.png")
        DesignVersion.objects.create(design=cls.design, version=3)

    def setUp(self):
        self.client.force_login(self.user)

    def restrict(self, *names):
        staff = User.objects.create_user("limited", is_staff=True)
        staff.user_permissions.set(Permission.objects.filter(codename__in=names))
        self.client.force_login(staff)

    def test_analytics_filters_and_links(self):
        response = self.client.get(reverse("admin:index"), {"period": "today"})
        self.assertContains(response, "1,23,456.75")
        self.assertEqual(len(response.context["cards"]), 12)
        self.assertEqual(len(response.context["charts"]), 8)
        for label, value, url in response.context["metrics"]:
            with self.subTest(label=label):
                page = self.client.get(url)
                self.assertEqual(page.status_code, 200)
                if label != "Total revenue":
                    self.assertEqual(page.context["cl"].result_count, value)
        yesterday = timezone.localdate() - timedelta(days=1)
        past = self.client.get(reverse("admin:index"), {"period": "custom", "start": yesterday, "end": yesterday})
        self.assertNotContains(past, "1,23,456.75")
        invalid = self.client.get(reverse("admin:index"), {"period": "custom", "start": "invalid"})
        self.assertTrue(invalid.context["range_error"])

    def test_search_and_workspace(self):
        for name in ("profile", "activity", "settings"):
            self.assertEqual(self.client.get(reverse("admin:" + name)).status_code, 200)
        results = self.client.get(reverse("admin:search"), {"q": "Riya"})
        self.assertContains(results, "Riya")
        self.assertNotContains(results, "do-not-show")

    def test_filtered_exports(self):
        url = reverse("admin:myapp_payment_export")
        result = self.client.get(url, {"status__exact": "Completed"})
        self.assertContains(result, "order_verified")
        self.assertNotContains(result, "pending_only")
        self.assertNotContains(result, "do-not-show")
        self.restrict("view_payment")
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_conversation_and_design_permissions(self):
        url = reverse("admin:chatbot_chatconversation_changelist")
        query = {"_thread": self.thread.pk, "_older": 1}
        page = self.client.get(url, query)
        self.assertContains(page, "private reply")
        self.assertContains(page, "generated/test.png")
        design_url = reverse("admin:myapp_airoomdesign_change", args=[self.design.pk])
        self.assertContains(self.client.get(design_url), "Version 3")
        self.restrict("view_chatconversation")
        page = self.client.get(url, query)
        self.assertNotContains(page, "private reply")
        self.assertNotContains(page, "generated/test.png")
        self.assertEqual(self.client.get(design_url).status_code, 403)

    def test_booking_cancellation_preserves_payment(self):
        url = reverse("admin:myapp_booking_change", args=[self.order.pk])
        self.assertContains(self.client.get(url), "Payment history")
        data = {"cancel": "on", "date_time_0": "2026-05-01", "date_time_1": "10:00",
                "location": "Pune", "status": "Completed"}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.order.refresh_from_db()
        self.payment.refresh_from_db()
        self.assertEqual(self.order.status, "canceled")
        self.assertEqual(self.payment.status, "Completed")
        self.restrict("view_booking")
        self.assertNotContains(self.client.get(url), "Payment history")
        self.assertEqual(self.client.post(url, data).status_code, 403)
