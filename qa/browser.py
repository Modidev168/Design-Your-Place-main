"""Start a loopback-only admin instance with disposable fixtures for Playwright."""
import os
import secrets
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["DJANGO_SETTINGS_MODULE"] = "myproject.settings"
import django
from django.conf import settings


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def run(tmp):
    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": tmp / "qa.sqlite3"}}
    settings.ALLOWED_HOSTS = ["127.0.0.1"]
    settings.MEDIA_ROOT = tmp / "media"
    settings.DEBUG = True
    settings.SECRET_KEY = secrets.token_urlsafe(40)
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    for name in ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "CLOUDFLARE_API_TOKEN", "GROQ_API_KEY", "CEREBRAS_API_KEY"):
        setattr(settings, name, "")
    django.setup()
    from django.core.management import call_command
    from django.db import connections
    from django.core.wsgi import get_wsgi_application
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.contrib.auth.models import Group
    from django.contrib import admin
    from django.urls import reverse
    from PIL import Image
    from myapp.test_admin_panel import PanelTests as fixture
    from myapp.models import (Packagecategory, Portfoliocategory, packages, portfolio,
                              category, review, contact, booking, AIRoomDesign)
    from chatbot.models import DesignContext
    import json

    call_command("migrate", verbosity=0)
    fixture.setUpTestData()
    password = secrets.token_urlsafe(28)
    fixture.user.set_password(password)
    fixture.user.save()
    Group.objects.create(name="Studio team")
    customer = fixture.customer
    customer.Role = "designer"
    customer.save()
    cat = category.objects.create(catname="Home")
    style = Portfoliocategory.objects.create(Portcatname="Modern")
    kind = Packagecategory.objects.create(Packcatname="Apartment")
    for source, target in (("bedroom2.jpg", "ai_rooms/original/room.jpg"),
                           ("living room4.jpeg", "ai_rooms/generated/test.png"),
                           ("kitchen2.jpg", "photos/sample.jpg")):
        path = settings.MEDIA_ROOT / target
        path.parent.mkdir(exist_ok=True, parents=True)
        with Image.open(ROOT / "myapp/static/images" / source) as picture:
            picture.thumbnail((640, 480))
            picture.convert("RGB").save(path)
    fixture.design.original_image = "ai_rooms/original/room.jpg"
    fixture.design.prompt = "Warm oak and linen, natural light."
    fixture.design.save()
    AIRoomDesign.objects.create(client=customer, status="failed", design_style="Modern", room_type="Office")
    item = packages.objects.create(Designerid=customer, Designer_Name="Riya", package_type=kind,
        package_category="Kitchen", package_design_style="Residential", package_price=56000,
        package_img="photos/sample.jpg", time_duration="4 weeks", BhkType="2 BHK", package_desc="Custom kitchen")
    portfolio.objects.create(Designerid=customer, catid=cat, designstyle=style, Designer_Name="Riya",
        designerskill="Planning", sampleimage="photos/sample.jpg", experience="5 years", aboutyourself="Studio founder")
    contact.objects.create(name="Asha", email="asha@example.org", subject="Consultation",
                           message="Please share your availability.", phone_number=9876543210)
    review.objects.create(name="Arun", star=5, review="Great service.")
    DesignContext.objects.create(conversation=fixture.thread, room_type="Kitchen", design_style="Modern")
    fixture.order.package_id = item
    fixture.order.save()
    booking.objects.bulk_create([booking(Client_Name="Customer " + str(i), status="Pending",
        date_time=fixture.order.date_time, package_type="Apartment", propertySize=650, totalamount=56000,
        package_id=item) for i in range(26)])
    pages = {name: reverse("admin:" + name) for name in
             ("index", "settings", "activity", "profile", "password_change", "search", "password_change_done")}
    for model, manager in admin.site._registry.items():
        prefix = model._meta.label_lower.replace(".", "_")
        pages[prefix] = reverse("admin:" + prefix + "_changelist")
        obj = model.objects.first()
        if obj:
            for action in ("change", "history", "delete"):
                pages[prefix + "_" + action] = reverse("admin:" + prefix + "_" + action, args=[obj.pk])
        pages[prefix + "_add"] = reverse("admin:" + prefix + "_add")
    with make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application()), Server, Quiet) as http:
        connections.close_all()
        threading.Thread(target=http.serve_forever, daemon=True).start()
        env = {"QA_BASE": f"http://127.0.0.1:{http.server_port}", "QA_PASS": password, "QA_PAGES": json.dumps(pages)}
        subprocess.run(["node", "qa/browser.cjs", *sys.argv[1:]], cwd=ROOT, env={**os.environ, **env}, check=True)
        http.shutdown()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
