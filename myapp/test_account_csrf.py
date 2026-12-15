import re

from django.contrib.auth.hashers import make_password
from django.test import Client, TestCase
from django.urls import reverse

from .models import registermodel


class AccountCsrfTests(TestCase):
    def test_stale_forms_after_login_and_logout(self):
        browser = Client(enforce_csrf_checks=True)
        credentials = {"email": "designer@example.org", "password": "Example123"}
        registermodel.objects.create(fullname="Designer", phone=9988776655, Role="designer",
                                     email=credentials["email"], password=make_password(credentials["password"]))

        def token(response):
            self.assertContains(response, "js/account-form.js", status_code=response.status_code)
            return re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', response.content.decode()).group(1)

        login_page = browser.get(reverse("login"))
        registration = browser.get(reverse("registerpage"))
        for page in (login_page, registration):
            self.assertIn("no-store", page["Cache-Control"])
        old_login = token(login_page)
        old_signup = token(registration)
        login_url = reverse("checklogindata")
        signup_url = reverse("fetchregisterdata")
        first_cookie = browser.cookies["csrftoken"].value
        self.assertEqual(browser.post(login_url, {**credentials, "csrfmiddlewaretoken": old_login}).status_code, 302)
        new_cookie = browser.cookies["csrftoken"].value
        self.assertNotEqual(first_cookie, new_cookie)
        self.assertEqual(browser.post(reverse("logout"), {"csrfmiddlewaretoken": new_cookie}).status_code, 302)

        signup = {**credentials, "email": "new@example.org", "fullname": "New client", "phone": "9123456789",
                  "confirmpassword": credentials["password"]}
        for url, data, stale in ((login_url, credentials, old_login), (signup_url, signup, old_signup)):
            rejected = browser.post(url, {**data, "csrfmiddlewaretoken": stale})
            self.assertContains(rejected, "Nothing was saved", status_code=403)
            self.assertNotContains(rejected, credentials["password"], status_code=403)
            self.assertNotIn("log_id", browser.session)
        self.assertFalse(registermodel.objects.filter(email=signup["email"]).exists())
        self.assertEqual(browser.post(signup_url, {**signup, "csrfmiddlewaretoken": token(rejected)}).status_code, 302)
        self.assertTrue(registermodel.objects.filter(email=signup["email"]).exists())
        self.assertEqual(browser.post(login_url, {**credentials, "csrfmiddlewaretoken": new_cookie}).status_code, 302)
        self.assertEqual(browser.session["log_role"], "designer")
