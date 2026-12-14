from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from myapp.models import AIRoomDesign, booking, registermodel

from .models import ChatMessage
from .services import ChatProviderError, search_website_data


class ChatAccessTests(TestCase):
    def setUp(self):
        self.account = registermodel.objects.create(
            fullname="Client", email="client@example.com", phone=1234567890,
        )
        self.user = User.objects.create_user(username=self.account.email)
        self.other = User.objects.create_user(username="other@example.com")
        self.list_url = reverse("conversation-list-create")

    def sign_in(self, user, account=None):
        self.client.force_login(user)
        session = self.client.session
        session["log_id"] = account.pk if account else None
        session.save()

    @patch("chatbot.views.generate_general_response", return_value="Python is a programming language.")
    def test_guest_can_ask_a_general_question_without_saving_chat(self, reply):
        guest = Client(enforce_csrf_checks=True)
        url = reverse("guest-chat-message")
        page = guest.get(reverse("index"))
        self.assertContains(page, f'data-guest-chat-url="{url}"')
        data = {"message": "what is python"}
        self.assertEqual(guest.post(url, data, content_type="application/json").status_code, 403)

        response = guest.post(
            url, data, content_type="application/json",
            headers={"X-CSRFToken": guest.cookies["csrftoken"].value},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"reply": reply.return_value})
        reply.assert_called_once_with("what is python")
        self.assertFalse(ChatMessage.objects.exists())

    @patch("chatbot.views.generate_general_response", return_value="Hello. How can I help?")
    @patch("chatbot.views.detect_chat_intent", return_value="general")
    def test_conversation_lifecycle_and_permissions(self, detect, reply):
        self.assertEqual(self.client.get(self.list_url).status_code, 401)
        self.account.Role = "Designer"
        self.account.save(update_fields=["Role"])
        self.sign_in(self.user, self.account)
        page = self.client.get(reverse("index"))
        self.assertContains(page, f'data-conversations-url="{self.list_url}"')

        invalid = self.client.post(self.list_url, {"title": "x" * 201}, content_type="application/json")
        self.assertEqual(invalid.status_code, 400)
        created = self.client.post(self.list_url, {}, content_type="application/json")
        self.assertEqual(created.status_code, 201)
        pk = created.json()["id"]
        send_url = reverse("send-message", args=[pk])
        messages_url = reverse("conversation-messages", args=[pk])

        invalid = self.client.post(send_url, {"message": "x" * 2001}, content_type="application/json")
        self.assertEqual(invalid.status_code, 400)
        sent = self.client.post(send_url, {"message": "Hello"}, content_type="application/json")
        self.assertEqual(sent.status_code, 200)
        self.assertEqual(sent.json()["assistant_message"]["content"], reply.return_value)
        self.assertEqual([message["role"] for message in self.client.get(messages_url).json()], ["user", "assistant"])
        self.assertEqual(ChatMessage.objects.count(), 2)

        other_account = registermodel.objects.create(
            fullname="Other", email=self.other.username, phone=1234567890,
        )
        self.sign_in(self.other, other_account)
        self.assertEqual(self.client.get(self.list_url).json(), [])
        self.assertEqual(self.client.get(messages_url).status_code, 404)
        self.assertEqual(
            self.client.post(send_url, {"message": "Hello"}, content_type="application/json").status_code,
            404,
        )

    @patch("chatbot.views.generate_general_response", side_effect=ChatProviderError("ConnectionError"))
    @patch("chatbot.views.detect_chat_intent", return_value="general")
    def test_provider_failure_keeps_message_retryable(self, detect, reply):
        self.sign_in(self.user, self.account)
        conversation = self.client.post(self.list_url, {}, content_type="application/json").json()
        send_url = reverse("send-message", args=[conversation["id"]])

        response = self.client.post(send_url, {"message": "Hello"}, content_type="application/json")

        self.assertEqual(response.status_code, 503)
        self.assertIn("temporarily unavailable", response.json()["error"])
        self.assertFalse(ChatMessage.objects.exists())

    def test_website_search_limits_private_context_to_the_account(self):
        designer = registermodel.objects.create(
            fullname="Named Designer", email="designer@example.com", phone=1234567890, Role="designer",
        )
        other_account = registermodel.objects.create(
            fullname="Other Client", email=self.other.username, phone=1234567890,
        )
        booking.objects.create(
            client_id=other_account, Designerid=designer, date_time=timezone.now(),
            propertySize=800, requirement="Private requirement", location="Private location",
        )
        booking.objects.create(
            client_id=self.account, date_time=timezone.now(),
            propertySize=600, requirement="My requirement",
        )
        AIRoomDesign.objects.create(client=other_account, room_type="Private room")
        AIRoomDesign.objects.create(client=self.account, room_type="My bedroom")

        result, found = search_website_data("Booking from Named Designer and Other Client's previous design", self.account)
        self.assertTrue(found)
        self.assertIn("My requirement", result)
        self.assertIn("My bedroom", result)
        self.assertNotIn("Private", result)
        self.assertEqual(search_website_data("Other Client's previous design"), ("", False))
