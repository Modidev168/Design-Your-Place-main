from django.contrib import messages
import razorpay
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from django import forms
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.cache import never_cache
from django.views.csrf import csrf_failure as default_csrf_failure
from requests.exceptions import RequestException
from django.conf import settings
from calendar import month
from os import remove
from django.http import request
from django.shortcuts import render, redirect, get_object_or_404
from .models import *
from django.contrib.auth.hashers import check_password
from django.core.mail import send_mail
from smtplib import SMTPException
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode
from django.contrib.auth.hashers import make_password
from django.utils import timezone
from datetime import timedelta
import secrets
import re
import logging
import base64
from django.db.models import Max
from django.core.files.base import ContentFile
from .ai_service import generate_room_design
from django.db.models import Q
from django.contrib.auth.models import User
from functools import wraps
from django.contrib.auth import login, logout as django_logout
from django.http import Http404, JsonResponse
from django.views.static import serve as serve_media_file


logger = logging.getLogger(__name__)


def login_required_custom(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if not request.session.get("log_id"):
            messages.error(request, "Please login first.")
            return redirect("login")

        return view_func(request, *args, **kwargs)

    return wrapper

def role_required(*allowed_roles):
    def decorator(view_func):

        @wraps(view_func)
        def wrapper(request, *args, **kwargs):

            if not request.session.get("log_id"):
                messages.error(request, "Please login first.")
                return redirect("login")

            user_role = request.session.get("log_role")

            if user_role not in allowed_roles:
                messages.error(
                    request,
                    "You do not have permission to access this page."
                )
                return redirect("index")

            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator

PACKAGE_CATEGORIES = {
    "Residential": {
        "Full Residence": "Full Residence", "LivingRoom": "Living Room", "BedRoom": "Bed Room",
        "Kitchen": "Kitchen", "StoreRoom": "Store Room", "ChildRoom": "Child Room",
        "StudyRoom": "Study Room", "BathRoom": "Bath Room",
    },
    "Commercial": {"Office": "Office"},
}


def base():
    packages = Packagecategory.objects.all()
    portfolio = Portfoliocategory.objects.all()
    context = {
        "package": packages,
        "portfolio": portfolio,
        "categories_by_style": PACKAGE_CATEGORIES,
    }
    return context


@never_cache
def csrf_failure(request, reason=""):
    templates = {"checklogindata": "login.html", "fetchregisterdata": "Register.html"}
    route = getattr(request.resolver_match, "url_name", None)
    if request.method != "POST" or route not in templates:
        return default_csrf_failure(request, reason=reason)
    # Reject the original submission. Never replay credentials or echo untrusted POST data.
    return render(request, templates[route], {**base(), "expired_form": True}, status=403)


@never_cache
def registerpage(request):
    if request.session.get("log_id"):
        return redirect("index")

    context = base()
    return render(request, "Register.html", context)


@never_cache
def loginpage(request):
    if request.session.get("log_id"):
        return redirect("index")

    context = base()
    return render(request, "login.html", context)

ACCOUNT_PASSWORD_MIN_LENGTH = 8
ACCOUNT_PASSWORD_MAX_LENGTH = 128


class RegistrationForm(forms.Form):
    fullname = forms.CharField(max_length=20)
    email = forms.EmailField(max_length=150)
    phone = forms.RegexField(r"^[0-9]{10}$", error_messages={"invalid": "Enter a 10-digit phone number."})
    password = forms.CharField(
        min_length=ACCOUNT_PASSWORD_MIN_LENGTH, max_length=ACCOUNT_PASSWORD_MAX_LENGTH, strip=False,
    )
    confirmpassword = forms.CharField(max_length=ACCOUNT_PASSWORD_MAX_LENGTH, strip=False)
    def clean(self):
        data = super().clean()
        if "password" in data and "confirmpassword" in data and data["confirmpassword"] != data["password"]:
            self.add_error("confirmpassword", "Passwords do not match.")
        return data


@never_cache
@require_POST
def fetchregisterdata(request):
    if request.session.get("log_id"):
        return redirect("index")
    form = RegistrationForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        email = data["email"]
        try:
            with transaction.atomic():
                if registermodel.objects.filter(email__iexact=email).exists():
                    form.add_error("email", "An account already uses this email address.")
                else:
                    registermodel.objects.create(
                        fullname=data["fullname"],
                        email=email.lower(),
                        password=make_password(data["password"]),
                        phone=data["phone"],
                    )
        except IntegrityError:
            if not registermodel.objects.filter(email__iexact=email).exists():
                raise
            form.add_error("email", "An account already uses this email address.")
        if not form.errors:
            messages.success(request, "Registration successful. Please log in.")
            return redirect("login")
    return render(request, "Register.html", {**base(), "registration_form": form})


def account_for_email(email):
    try:
        email = forms.EmailField(max_length=150).clean(email)
    except forms.ValidationError:
        return None
    accounts = registermodel.objects.filter(email__iexact=email)
    exact = accounts.filter(email=email).first()
    if exact:
        return exact
    matches = list(accounts[:2])
    if len(matches) == 1:
        return matches[0]
    return None


@never_cache
@require_POST
def checklogindata(request):
    userdata = account_for_email(request.POST.get("email", "").strip())
    password = request.POST.get("password", "")
    if not userdata or not password or len(password) > 4096 or not check_password(password, userdata.password):
        messages.error(request, "Invalid email or password.")
        return render(request, "login.html", base())

    django_user, _ = User.objects.get_or_create(
        username=userdata.email,
        defaults={"email": userdata.email, "first_name": userdata.fullname},
    )
    if django_user.is_staff or django_user.is_superuser or not django_user.is_active:
        messages.error(request, "This account cannot sign in here.")
        return render(request, "login.html", base())
    login(request, django_user)
    request.session.update({
        "log_id": userdata.id,
        "log_name": userdata.fullname,
        "log_email": userdata.email,
        "log_role": userdata.account_role,
    })
    return redirect("index")


@require_POST
def logout(request):
    django_logout(request)
    return redirect("index")


def indexpage(request):
    if request.session.get("log_role") == "designer" and request.session.get("log_id"):
        owner = request.session["log_id"]
        reservations = booking.objects.filter(package_id__Designerid=owner).order_by("-pk")
        return render(request, "designer.html", {
            **base(), "section": "dashboard", "title": "Designer dashboard",
            "portfolio_count": portfolio.objects.filter(Designerid=owner).count(),
            "package_count": packages.objects.filter(Designerid=owner).count(),
            "booking_count": reservations.count(), "data": reservations[:3],
        })
    context = base()
    return render(request, "index.html", context)


def aboutpage(request):
    context = base()
    return render(request, "about.html", context)


def Residentialpage(request):
    context = base()
    return render(request, "Residential.html", context)


def Commercialpage(request):
    context = base()
    return render(request, "Commercial.html", context)


@role_required("designer", "admin")
def addportfoliopage(request):
    context = base()
    return render(request, "addportfolio.html", context)


@role_required("designer", "admin")
@require_POST
def fetchportfoliodata(request):
    form = PortfolioForm(request.POST, request.FILES)
    if form.is_valid():
        entry = form.save(commit=False)
        entry.Designerid_id = request.session["log_id"]
        entry.save()
        messages.success(request, "Portfolio added successfully.")
        return redirect("manageportfolio" if request.session["log_role"] == "designer" else "addportfolio")
    return render(request, "addportfolio.html", {**base(), "entry_form": form})


def validate_listing_image(image):
    if image and image.size > 10 * 1024 * 1024:
        raise forms.ValidationError("Upload an image up to 10 MB.")


class PortfolioForm(forms.ModelForm):
    def __init__(self, data, files, **kwargs):
        data = data.copy()
        files = files.copy()
        for source, target in (
            ("about", "aboutyourself"), ("Design_style", "designstyle"), ("skills", "designerskill")
        ):
            data[target] = data.get(source, "")
        if "work-upload" in files:
            files["sampleimage"] = files["work-upload"]
        super().__init__(data, files, **kwargs)
        self.fields["Designer_Name"].required = True
        self.fields["designstyle"].required = True

    def clean_sampleimage(self):
        image = self.cleaned_data["sampleimage"]
        if self.files.get("sampleimage"):
            validate_listing_image(image)
        return image

    class Meta:
        model = portfolio
        fields = ("Designer_Name", "aboutyourself", "designstyle", "designerskill", "experience", "sampleimage")


@role_required("designer", "admin")
def edit_portfolio(request, portfolio_id):

    if request.session.get("log_role") == "admin":
        edit_portfolio = get_object_or_404(
            portfolio,
            id=portfolio_id
        )
    else:
        edit_portfolio = get_object_or_404(
            portfolio,
            id=portfolio_id,
            Designerid=request.session["log_id"]
        )

    design_styles = Portfoliocategory.objects.all()

    return render(
        request,
        "editportfolio.html",
        {
            **base(),
            "edit_portfolio": edit_portfolio,
            "design_styles": design_styles,
        }
    )

@role_required("designer", "admin")
@require_POST
def update_portfolio(request, portfolio_id):

    if request.session.get("log_role") == "admin":

        edit_portfolio = get_object_or_404(
            portfolio,
            id=portfolio_id
        )

    else:

        edit_portfolio = get_object_or_404(
            portfolio,
            id=portfolio_id,
            Designerid=request.session["log_id"]
        )

    form = PortfolioForm(request.POST, request.FILES, instance=edit_portfolio)
    if form.is_valid():
        form.save()
        messages.success(request, "Portfolio updated successfully!")
        return redirect("manageportfolio")

    return render(
        request, "editportfolio.html",
        {**base(), "edit_portfolio": edit_portfolio, "design_styles": Portfoliocategory.objects.all(), "entry_form": form},
    )


def showportfoliopage(request):
    # fetch portfolio data
    fetchportfolio = portfolio.objects.all()
    context = base()
    context.update({
        "Portfolio": fetchportfolio,
    })
    return render(request, "showportfolio.html", context)


def singleportfoliopage(request, id):
    # query to fetch single product data

    singledata = get_object_or_404(portfolio, pk=id)
    fetchdata = category.objects.all()
    context = base()
    context.update({
        "data": singledata,
        "category": fetchdata,
    })
    return render(request, "singleportfolio.html", context)


def categorywiseportfolio(request, id):
    fetchdata = portfolio.objects.filter(designstyle=id)
    fetchcatdata = category.objects.all()
    context = base()
    context.update({
        "data": fetchdata,
        "category": fetchcatdata,
    })
    return render(request, "categorywiseprotfolio.html", context)


@role_required("designer", "admin")
def manageportfoliopage(request):

    if request.session.get("log_role") == "admin":
        fetchdata = portfolio.objects.all()

    else:
        fetchdata = portfolio.objects.filter(
            Designerid=request.session["log_id"]
        )

    context = {"data": fetchdata,}

    if request.session["log_role"] == "designer":
        return render(request, "designer.html", {
            **base(), "section": "portfolio", "title": "My Portfolio",
            "data": fetchdata.select_related("designstyle").order_by("-pk"),
        })
    return render(request, "manageportfolio.html", context)

@role_required("designer", "admin")
@require_POST
def deleteportfolio(request, id):

    if request.session.get("log_role") == "admin":

        portfolio_data = get_object_or_404(
            portfolio,
            id=id
        )

    else:

        portfolio_data = get_object_or_404(
            portfolio,
            id=id,
            Designerid=request.session["log_id"]
        )

    portfolio_data.delete()

    messages.success(
        request,
        "Portfolio deleted successfully."
    )

    return redirect("manageportfolio")

@role_required("designer", "admin")
def addpackagepage(request):
    context = base()
    return render(request, "addpackage.html", context)

@role_required("designer", "admin")
@require_POST
def fetchpackagedata(request):
    form = PackageForm(request.POST, request.FILES)
    if form.is_valid():
        entry = form.save(commit=False)
        entry.Designerid_id = request.session["log_id"]
        entry.save()
        messages.success(request, "Package added successfully.")
        return redirect("managepackage" if request.session["log_role"] == "designer" else "addpackage")
    return render(request, "addpackage.html", {**base(), "entry_form": form})


class PackageForm(forms.ModelForm):
    package_price = forms.DecimalField(min_value=Decimal("1"), max_digits=10, decimal_places=2)
    ExtraServices = forms.MultipleChoiceField(choices=packages.SERVICE_CHOICES, required=False)

    def __init__(self, data, files, **kwargs):
        data = data.copy()
        files = files.copy()
        for source, target in (
            ("Package-type", "package_type"), ("Design_style", "package_design_style"),
            ("category", "package_category"), ("bhkType", "BhkType"),
            ("price", "package_price"), ("duration", "time_duration"), ("Package-desc", "package_desc"),
        ):
            data[target] = data.get(source, "")
        data.setlist("ExtraServices", data.getlist("services[]") or data.getlist("services"))
        if "Package-Images" in files:
            files["package_img"] = files["Package-Images"]
        super().__init__(data, files, **kwargs)
        self.fields["package_type"].required = True
        self.fields["package_img"].required = not self.instance.pk or not self.instance.package_img

    def clean(self):
        data = super().clean()
        style = data.get("package_design_style")
        category = data.get("package_category")
        if style and category and category not in PACKAGE_CATEGORIES.get(style, {}):
            self.add_error("package_category", "Choose a category for the selected design type.")
        return data

    def clean_package_img(self):
        image = self.cleaned_data["package_img"]
        if self.files.get("package_img"):
            validate_listing_image(image)
        return image

    class Meta:
        model = packages
        fields = (
            "Designer_Name", "package_type", "package_design_style", "package_category", "BhkType",
            "package_price", "time_duration", "package_desc", "package_img", "ExtraServices",
        )


@role_required("designer", "admin")
def mypackages(request):
    uid = request.session["log_id"]
    # fetch package data
    context = base()
    fetchpackages = packages.objects.filter(Designerid=uid)  # package is a model name

    context.update({
        "packages": fetchpackages,
        # "category": fetchcategory,
    })

    return render(request, "showpackage.html", context)

@role_required("designer", "admin")
def myportfolios(request):
    uid = request.session["log_id"]
    # fetch package data
    context = base()
    fetchpackages = portfolio.objects.filter(Designerid=uid)  # package is a model name

    context.update({
        "Portfolio": fetchpackages,
    })

    return render(request, "showportfolio.html", context)

def showpackage(request):
    # fetch package data
    context = base()
    fetchpackages = packages.objects.all()  # package is a model name
    # fetchcategory = category.objects.all()
    context.update({
        "packages": fetchpackages,
        # "category": fetchcategory,
    })

    return render(request, "showpackage.html", context)






def singlepackagepage(request, id):
    context = base()
    singledata = get_object_or_404(packages, pk=id)
    fetchdata = category.objects.all()
    context.update({
        "data": singledata,
        "category": fetchdata,
    })
    return render(request, "singlepackage.html", context)


def categorywisepackagepage(request, id):
    # Quary to fetch products according to category
    fetchdata = packages.objects.filter(package_type=id)
    fetchcatdata = Packagecategory.objects.all()
    context = base()
    context.update({
        "data": fetchdata,
        "category": fetchcatdata,
    })
    return render(request, "categorywisepackage.html", context)


@role_required("designer", "admin")
def managepackagepage(request):

    if request.session.get("log_role") == "admin":

        fetchdata = packages.objects.all()

    else:

        fetchdata = packages.objects.filter(
            Designerid=request.session["log_id"]
        )

    context = {
        "data": fetchdata,
    }

    if request.session["log_role"] == "designer":
        return render(request, "designer.html", {
            **base(), "section": "package", "title": "My Packages",
            "data": fetchdata.select_related("package_type").order_by("-pk"),
        })
    return render(request, "managepackage.html", context)

@role_required("designer", "admin")
@require_POST
def deletepackage(request, id):
    entries = packages.objects.all()
    if request.session["log_role"] == "designer":
        entries = entries.filter(Designerid=request.session["log_id"])
    with transaction.atomic():
        entry = get_object_or_404(entries.select_for_update(), pk=id)
        if booking.objects.filter(package_id=entry).exists():
            messages.error(request, "This package has bookings and cannot be removed.")
        else:
            entry.delete()
            messages.success(request, "Package deleted successfully.")
    return redirect("managepackage")


@role_required("designer", "admin")
@require_http_methods(["GET", "POST"])
def edit_package(request, package_id):
    entries = packages.objects.all()
    if request.session["log_role"] == "designer":
        entries = entries.filter(Designerid=request.session["log_id"])
    package = get_object_or_404(entries, pk=package_id)
    form = None
    if request.method == "POST":
        form = PackageForm(request.POST, request.FILES, instance=package)
        if form.is_valid():
            form.save()
            messages.success(request, "Package updated successfully.")
            return redirect("managepackage")

    return render(
        request, "editpackage.html",
        {**base(), "package_categories": Packagecategory.objects.all(), "editpackage": package, "entry_form": form},
    )


SERVICE_PRICES = dict(zip(
    (value for value, label in booking.SERVICE_CHOICES),
    (500, 700, 1000, 1500, 800, 1200),
    strict=True,
))
GATEWAY_ERRORS = (
    razorpay.errors.BadRequestError, razorpay.errors.GatewayError,
    razorpay.errors.ServerError, RequestException,
)


class BookingForm(forms.Form):
    date = forms.DateTimeField(label="Preferred date and time", widget=forms.DateTimeInput(
        format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"},
    ))
    location = forms.CharField()
    bhkType = forms.ChoiceField(label="BHK type", choices=[
        ("", "Select BHK type"), ("1 BHK", "1 BHK"), ("2 BHK", "2 BHK"),
        ("3 BHK", "3 BHK"), ("4 BHK or more", "4 BHK or more"),
    ])
    propertySize = forms.DecimalField(
        label="Property size (sq. ft.)", min_value=1, max_digits=12, decimal_places=2,
    )
    requirement = forms.CharField(
        label="Additional requirements", required=False, widget=forms.Textarea(attrs={"rows": 3}),
    )
    services = forms.MultipleChoiceField(choices=booking.SERVICE_CHOICES, required=False)
    terms = forms.BooleanField(label="I agree to the terms and conditions")

    def clean_date(self):
        date = self.cleaned_data["date"]
        if date <= timezone.now():
            raise forms.ValidationError("Choose a booking date and time in the future.")
        return date


def razorpay_client():
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def rupees_to_paise(amount):
    return int((Decimal(str(amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def render_booking(request, package, form):
    selected = form["services"].value() or []
    return render(request, "booking.html", {
        **base(),
        "data": package,
        "form": form,
        "services": [
            (value, label, SERVICE_PRICES[value], value in selected)
            for value, label in booking.SERVICE_CHOICES
        ],
    })


@role_required("client")
def bookingpage(request, pack_id):
    package = get_object_or_404(packages, pk=pack_id)
    return render_booking(request, package, BookingForm())


@role_required("client")
def package_cart(request):
    items = packages.objects.filter(pk__in=request.session.get("package_cart", [])).order_by("pk")
    return render(request, "package_cart.html", {**base(), "cart_items": items})


@role_required("client")
@require_POST
def add_package_to_cart(request, pack_id):
    package = get_object_or_404(packages, pk=pack_id)
    cart = request.session.get("package_cart", [])
    if package.pk not in cart:
        request.session["package_cart"] = [*cart, package.pk]
        messages.success(request, "Package added to your cart.")
    return redirect("package_cart")


@role_required("client")
@require_POST
def remove_package_from_cart(request, pack_id):
    request.session["package_cart"] = [
        package_id for package_id in request.session.get("package_cart", [])
        if package_id != pack_id
    ]
    return redirect("package_cart")


@role_required("client")
def featchbooking(request):
    if request.method != "POST":
        return redirect("managebooking")

    package_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    try:
        package_id = package_id.clean(request.POST.get("package_id"))
    except forms.ValidationError:
        return redirect("managebooking")
    package = get_object_or_404(packages, pk=package_id)
    form = BookingForm(request.POST)
    if not form.is_valid():
        return render_booking(request, package, form)

    details = form.cleaned_data
    client = get_object_or_404(registermodel, pk=request.session["log_id"])
    services = list(dict.fromkeys(details["services"]))
    base_price = Decimal(str(package.package_price))
    if not base_price.is_finite() or base_price <= 0:
        form.add_error(None, "This package does not have a valid price.")
        return render_booking(request, package, form)

    total_paise = rupees_to_paise(base_price + sum(SERVICE_PRICES[service] for service in services))
    amount_paise = (total_paise + 1) // 2
    if amount_paise < 100:
        form.add_error(None, "The booking deposit must be at least INR 1.")
        return render_booking(request, package, form)

    if not (settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET):
        form.add_error(None, "Online payments are currently unavailable.")
        return render_booking(request, package, form)

    try:
        order = razorpay_client().order.create({
            "amount": amount_paise, "currency": "INR", "receipt": uuid4().hex,
        }, timeout=10)
    except GATEWAY_ERRORS as exc:
        logger.warning("Razorpay order creation failed (%s)", type(exc).__name__)
        form.add_error(None, "We could not start checkout. Please try again.")
        return render_booking(request, package, form)

    order_id = order.get("id") if isinstance(order, dict) else None
    if (not isinstance(order_id, str) or not order_id.strip()
            or len(order_id) > Payment._meta.get_field("razorpay_order_id").max_length):
        form.add_error(None, "We could not start checkout. Please try again.")
        return render_booking(request, package, form)

    with transaction.atomic():
        reservation = booking.objects.create(
            client_id=client,
            Designerid=package.Designerid,
            Client_Name=client.fullname,
            package_type=str(package.package_type or ""),
            design_style=package.package_design_style,
            totalamount=total_paise / 100,
            package_category=package.package_category,
            date_time=details["date"],
            location=details["location"],
            BHKType=details["bhkType"],
            propertySize=details["propertySize"],
            Time_duration=package.time_duration,
            status="Pending",
            requirement=details["requirement"],
            services=services,
            package_id=package,
        )
        Payment.objects.create(
            booking=reservation, razorpay_order_id=order_id, amount=amount_paise / 100,
        )

    if package.pk in request.session.get("package_cart", []):
        request.session["package_cart"] = [
            package_id for package_id in request.session["package_cart"] if package_id != package.pk
        ]

    return redirect("payment_page", order_id=order["id"])


@role_required("client", "admin")
def payment_history(request):

    context = base()

    if request.session.get("log_role") == "admin":

        payments = Payment.objects.all()

    else:

        payments = Payment.objects.filter(
            booking__client_id=request.session["log_id"]
        )

    context.update({
        "payments": payments.select_related("booking").order_by("-created_at")
    })

    return render(
        request,
        "paymenthistory.html",
        context
    )

@role_required("client")
def managebookingpage(request):

    context = base()

    fetchdata = booking.objects.filter(client_id=request.session["log_id"]).select_related(
        "package_id__Designerid",
    ).prefetch_related("payment_set").order_by("-pk")

    context.update({
        "data": fetchdata,
    })

    return render(
        request,
        "managebooking.html",
        context
    )

@role_required("designer", "admin")
def desmanagebookingpage(request):
    reservations = booking.objects.select_related("package_id__Designerid").order_by("-pk")
    if request.session["log_role"] == "designer":
        reservations = reservations.filter(package_id__Designerid=request.session["log_id"])
        return render(request, "designer.html", {
            **base(), "section": "bookings", "title": "Client bookings", "data": reservations,
        })
    return render(request, "managebooking.html", {**base(), "data": reservations})


@role_required("designer", "admin")
def showbooking(request):
    client_id = request.session["log_id"]
    fetchdata = booking.objects.filter(client_id=client_id)
    context = {
        "data": fetchdata,
    }

    return render(request, "booking.html", context)


@role_required("client", "admin")
@require_POST
def cancelbooking(request, id):

    if request.session.get("log_role") == "admin":

        bookingdata = get_object_or_404(
            booking,
            id=id
        )

    else:

        bookingdata = get_object_or_404(
            booking,
            id=id,
            client_id=request.session["log_id"]
        )

    bookingdata.status = "canceled"
    bookingdata.save(update_fields=["status"])

    messages.success(
        request,
        "Booking canceled successfully."
    )

    return redirect("managebooking" if request.session["log_role"] == "client" else "desmanagebooking")

def contactpage(request):
    context = base()
    return render(request, "contact.html", context)


@require_POST
def fetchcontactdata(request):
    form = ContactForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "Your message was sent.")
        return redirect("contact")
    return render(request, "contact.html", {**base(), "contact_form": form})


class ContactForm(forms.ModelForm):
    phone_number = forms.CharField(label="Phone number", max_length=32)

    def __init__(self, data):
        data = data.copy()
        data["phone_number"] = data.get("mno", "")
        super().__init__(data)

    def clean_phone_number(self):
        value = self.cleaned_data["phone_number"]
        digits = re.sub(r"[^0-9]", "", value)
        if not re.fullmatch(r"\+?[0-9 ()-]+", value) or not 7 <= len(digits) <= 15:
            raise forms.ValidationError("Enter a phone number with 7 to 15 digits.")
        return int(digits)

    class Meta:
        model = contact
        fields = ("name", "email", "subject", "phone_number", "message")


def user_media(request, path):
    if any(part in {"", ".", ".."} for part in path.split("/")) or "\\" in path:
        raise Http404
    account_id = request.session.get("log_id")
    private = path.startswith("ai_rooms/")
    model = AIRoomDesign._meta.model_name if private else registermodel._meta.model_name
    if path.startswith("ai_rooms/versions/"):
        model = "designversion"
    staff = (account_id and request.session.get("log_role") == "admin") or (
        request.user.is_staff and (
            request.user.has_perm(f"myapp.view_{model}") or request.user.has_perm(f"myapp.change_{model}")
        )
    )

    if private and not staff:
        if not account_id:
            raise Http404
        owns_design = AIRoomDesign.objects.filter(client_id=account_id).filter(
            Q(original_image=path) | Q(generated_image=path) | Q(design_versions__generated_image=path)
        ).exists()
        if not owns_design:
            raise Http404
    elif path.startswith(("photos/", "identity_cards/")):
        owners = registermodel.objects.filter(Identy_Card=path)
        private = path.startswith("identity_cards/") or owners.exists()
        if private and not staff and not owners.filter(pk=account_id).exists():
            raise Http404

    response = serve_media_file(request, path, document_root=settings.MEDIA_ROOT)
    if private:
        response["Cache-Control"] = "private, no-store"
    return response


def full_image_view(request, package_id):
    package = get_object_or_404(packages, id=package_id)
    return render(request, "full_image.html", {**base(), "image_package": package})


@role_required("client")
def reviewpage(request):
    return render(request, "Review.html", base())


@role_required("client")
@require_POST
def fetchreviewdata(request):
    form = ReviewForm(request.POST)
    if form.is_valid():
        submitted_review = form.save(commit=False)
        submitted_review.client_id = get_object_or_404(registermodel, pk=request.session["log_id"])
        submitted_review.name = submitted_review.client_id.fullname
        submitted_review.save()
        messages.success(request, "Review submitted successfully!")
        return redirect("review")
    return render(request, "Review.html", {**base(), "review_form": form})


class ReviewForm(forms.ModelForm):
    star = forms.IntegerField(min_value=1, max_value=5)

    class Meta:
        model = review
        fields = ("star", "review")


@role_required("client")
def managereviewpage(request):
    client_id_loggedin = request.session["log_id"]
    fetchdata = review.objects.filter(client_id=client_id_loggedin)
    context = {
        "data": fetchdata,
    }

    return render(request, "managereview.html", context)

def thankyoupage(request):
    context = base()
    return render(request, "thankyoupage.html", base())

@role_required("client")
@require_POST
def payment_success(request):
    order_id = request.POST.get("razorpay_order_id")
    if not order_id:
        return JsonResponse({"error": "The checkout order is missing."}, status=400)
    if len(order_id) > Payment._meta.get_field("razorpay_order_id").max_length:
        return JsonResponse({"error": "The checkout order is invalid."}, status=400)

    payment = get_object_or_404(
        Payment, razorpay_order_id=order_id, booking__client_id=request.session["log_id"],
    )
    if payment.status == "Completed" and payment.razorpay_payment_id:
        return JsonResponse({"redirect": reverse("managebooking")})

    if not (settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET):
        return JsonResponse({"error": "Online payments are currently unavailable."}, status=503)

    gateway = razorpay_client()
    payment_id = request.POST.get("razorpay_payment_id")
    signature = request.POST.get("razorpay_signature")
    check_status = request.POST.get("action") == "check"
    try:
        if check_status:
            response = gateway.order.payments(payment.razorpay_order_id, timeout=10)
            candidates = response.get("items") if isinstance(response, dict) else None
        else:
            if (
                not payment_id
                or len(payment_id) > Payment._meta.get_field("razorpay_payment_id").max_length
                or not signature
                or len(signature) > Payment._meta.get_field("razorpay_signature").max_length
            ):
                return JsonResponse({"error": "The payment details are incomplete."}, status=400)
            gateway.utility.verify_payment_signature({
                "razorpay_order_id": payment.razorpay_order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature,
            })
            candidates = [gateway.payment.fetch(payment_id, timeout=10)]
    except razorpay.errors.SignatureVerificationError:
        return JsonResponse({"error": "The payment signature is invalid."}, status=400)
    except GATEWAY_ERRORS:
        return JsonResponse({"error": "Razorpay could not verify the payment. Please check again."}, status=503)

    if not isinstance(candidates, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]
        or len(item["id"]) > Payment._meta.get_field("razorpay_payment_id").max_length
        or not {"status", "order_id", "currency", "amount"}.issubset(item)
        for item in candidates
    ):
        return JsonResponse({"error": "Payment details unavailable. Please check again."}, status=503)

    captured = next((item for item in candidates if (
        item["status"] == "captured"
        and (check_status or item["id"] == payment_id)
        and item["order_id"] == payment.razorpay_order_id
        and item["currency"] == "INR"
        and item["amount"] == rupees_to_paise(payment.amount)
    )), None)
    if captured is None:
        return JsonResponse({"error": "No captured deposit was found. Check again if you already paid."}, status=409)

    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status != "Completed" or not payment.razorpay_payment_id:
            payment.status = "Completed"
            payment.razorpay_payment_id = captured["id"]
            payment.razorpay_signature = None if check_status else signature
            payment.save(update_fields=["status", "razorpay_payment_id", "razorpay_signature"])
            confirmed = booking.objects.filter(pk=payment.booking_id, status="Pending").update(status="Confirmed")
            if confirmed:
                messages.success(request, "Deposit received. Your booking is confirmed.")
            else:
                messages.success(request, "Deposit verified. See Payment History for the receipt.")

    return JsonResponse({"redirect": reverse("managebooking")})


@role_required("client")
def payment_page(request, order_id):
    payment = get_object_or_404(
        Payment.objects.select_related("booking"),
        razorpay_order_id=order_id, booking__client_id=request.session["log_id"],
    )
    if payment.status == "Completed" and payment.razorpay_payment_id:
        return redirect("payment_history")

    configured = bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET)
    return render(request, "payment_page.html", {
        **base(),
        "payment": payment,
        "configured": configured,
        "can_pay": configured and payment.booking.status == "Pending" and payment.status == "Pending",
        "checkout": {
            "key": settings.RAZORPAY_KEY_ID,
            "order_id": payment.razorpay_order_id,
            "amount": rupees_to_paise(payment.amount),
            "currency": "INR",
            "name": "Interior Home Decor",
            "description": "50% booking deposit",
        },
    })


def reset_account(request, *, lock=False):
    account_id = request.session.get("reset_account_id")
    if not account_id:
        return None
    accounts = registermodel.objects.all()
    if lock:
        accounts = accounts.select_for_update()
    account = accounts.filter(pk=account_id).first()
    if (
        account and account.reset_otp and account.otp_created_at
        and account.otp_created_at.isoformat() == request.session.get("reset_issued_at")
        and timezone.now() < account.otp_created_at + timedelta(minutes=5)
    ):
        return account
    return None


def clear_password_reset(request):
    for key in ("reset_account_id", "reset_issued_at", "otp_verified", "otp_attempts"):
        request.session.pop(key, None)


@require_http_methods(["GET", "POST"])
def forgot_password(request):
    if request.method == "POST":
        clear_password_reset(request)
        account = account_for_email(request.POST.get("email", "").strip())
        if not account:
            messages.error(request, "Email not registered.")
            return redirect("forgot_password")

        otp = str(secrets.randbelow(900000) + 100000)
        issued_at = timezone.now()
        try:
            send_mail(
                "Password Reset OTP",
                f"Your OTP is: {otp}\n\nThis OTP is valid for 5 minutes.",
                settings.DEFAULT_FROM_EMAIL,
                [account.email],
            )
        except (OSError, SMTPException):
            messages.error(request, "We could not send the code. Please try again.")
            return redirect("forgot_password")

        account.reset_otp = otp
        account.otp_created_at = issued_at
        account.save(update_fields=["reset_otp", "otp_created_at"])
        request.session["reset_account_id"] = account.pk
        request.session["reset_issued_at"] = issued_at.isoformat()
        messages.success(request, "OTP sent successfully.")
        return redirect("verify_otp")

    return render(request, "forgotpassword.html", base())


@require_http_methods(["GET", "POST"])
def verify_otp(request):
    account = reset_account(request)
    if not account:
        clear_password_reset(request)
        return redirect("forgot_password")

    if request.method == "POST":
        otp = request.POST.get("otp", "")
        if not re.fullmatch(r"[0-9]{6}", otp) or not secrets.compare_digest(account.reset_otp, otp):
            attempts = request.session.get("otp_attempts", 0) + 1
            if attempts >= 5:
                clear_password_reset(request)
                messages.error(request, "Too many attempts. Request a new code.")
                return redirect("forgot_password")
            request.session["otp_attempts"] = attempts
            messages.error(request, "Invalid OTP.")
            return redirect("verify_otp")

        request.session.cycle_key()
        request.session["otp_verified"] = True
        return redirect("new_password")

    return render(request, "verifyotp.html", base())


@require_http_methods(["GET", "POST"])
def new_password(request):
    if not request.session.get("otp_verified") or not reset_account(request):
        clear_password_reset(request)
        return redirect("forgot_password")

    if request.method == "POST":
        password = request.POST.get("password", "")
        confirm = request.POST.get("confirm", "")
        if not ACCOUNT_PASSWORD_MIN_LENGTH <= len(password) <= ACCOUNT_PASSWORD_MAX_LENGTH:
            messages.error(request, "Enter a password between 8 and 128 characters.")
            return redirect("new_password")
        if password != confirm:
            messages.error(request, "Passwords do not match.")
            return redirect("new_password")

        with transaction.atomic():
            account = reset_account(request, lock=True)
            if not account:
                clear_password_reset(request)
                return redirect("forgot_password")
            account.password = make_password(password)
            account.reset_otp = None
            account.otp_created_at = None
            account.save(update_fields=["password", "reset_otp", "otp_created_at"])

        clear_password_reset(request)
        messages.success(request, "Password changed successfully.")
        return redirect("login")

    return render(request, "resetpassword.html", base())


@require_http_methods(["GET", "POST"])
def reset_password(request, uidb64, token):

    try:

        uid = urlsafe_base64_decode(
            uidb64
        ).decode()


        user = registermodel.objects.get(
            id=uid
        )


    except:

        user = None



    if user and default_token_generator.check_token(
        user,
        token
    ):


        if request.method == "POST":

            password = request.POST.get(
                "password"
            )


            user.password = make_password(
                password
            )


            user.save()


            messages.success(
                request,
                "Password changed successfully"
            )


            return redirect("login")



        return render(
            request,
            "resetpassword.html"
        )



    messages.error(
        request,
        "Invalid link"
    )

    return redirect(
        "forgot_password"
    )

def showreview(request):
    context = base()

    # Only prefetch client_id, not package (since it's not in your model)
    fetchreview = review.objects.select_related('client_id').all()

    # Optional: add a range for star rating display (like ⭐⭐⭐⭐)
    for r in fetchreview:
        r.star_range = range(r.star)

    context.update({
        "reviews": fetchreview,
    })

    return render(request, "ShowReview.html", context)

ROOM_PROMPT_MAX_LENGTH = 2000


class RoomDesignForm(forms.ModelForm):
    prompt = forms.CharField(max_length=ROOM_PROMPT_MAX_LENGTH)

    def __init__(self, data=None, files=None):
        if files is not None:
            files = files.copy()
            if "room_image" in files:
                files["original_image"] = files["room_image"]
        super().__init__(data, files)

    def clean_original_image(self):
        image = self.cleaned_data["original_image"]
        if image.image.format not in {"JPEG", "PNG"} or image.size > 10 * 1024 * 1024:
            raise forms.ValidationError("Upload a JPG or PNG image up to 10 MB.")
        if image.image.width * image.image.height > 25_000_000:
            raise forms.ValidationError("Choose an image smaller than 25 megapixels.")
        return image

    class Meta:
        model = AIRoomDesign
        fields = ("original_image", "room_type", "design_style", "color_theme", "lighting", "budget", "prompt")


@role_required("client", "admin")
@require_http_methods(["GET", "POST"])
def ai_room_designer(request):
    form = RoomDesignForm()
    if request.method == "POST":
        form = RoomDesignForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, "ai_room_designer.html", {**base(), "room_form": form})

        design = None

        try:

            client = registermodel.objects.get(
                id=request.session["log_id"]
            )

            design = form.save(commit=False)
            design.client = client
            design.status = "processing"
            design.save()

            # Generate image
            generated_image = generate_room_design(design)

            # Convert base64 → bytes
            image_bytes = base64.b64decode(
                generated_image
            )

            # Save generated image
            design.generated_image.save(
                f"room_design_{design.id}.png",
                ContentFile(image_bytes),
                save=False
            )

            design.status = "completed"

            design.save()

            messages.success(
                request,
                "Your room design has been generated successfully!"
            )

            return redirect(
                "ai_room_result",
                design_id=design.id
            )

        except Exception as error:
            logger.error("Room design generation failed (%s)", type(error).__name__)
            if design:

                design.status = "failed"

                design.save(
                    update_fields=["status"]
                )

            messages.error(
                request,
                "AI generation failed. Please try again."
            )

            return redirect("ai_room_designer")

    return render(request, "ai_room_designer.html", {**base(), "room_form": form})


# def ai_room_result(request, design_id):

#     if 'log_id' not in request.session:
#         return redirect("login")

#     print("RESULT DESIGN ID:", design_id)
#     print("SESSION LOG ID:", request.session.get("log_id"))

#     design = AIRoomDesign.objects.get(
#         id=design_id,
#         client_id=request.session["log_id"]
#     )

#     versions = design.design_versions.all()

#     return render(
#         request,
#         "ai_room_result.html",
#         {
#             "design": design,
#             "versions": versions,
#         }
#     )

@role_required("client", "admin")
def ai_room_result(request, design_id):

    # Get the requested design with ownership protection
    if request.session.get("log_role") == "admin":
        design = get_object_or_404(
            AIRoomDesign,
            id=design_id
        )
    else:
        design = get_object_or_404(
            AIRoomDesign,
            id=design_id,
            client_id=request.session["log_id"]
        )

    # Find the root/original design
    root_design = design

    while root_design.parent_design:
        root_design = root_design.parent_design

    # Get all versions belonging to this design
    versions = AIRoomDesign.objects.filter(
        Q(id=root_design.id) |
        Q(parent_design=root_design)
    ).order_by("version")

    return render(request, "ai_room_result.html", {
        "design": design,
        "versions": versions,
        "root_design": root_design,
    })

@role_required("client", "admin")
def ai_room_history(request):

    if 'log_id' not in request.session:
        return redirect("login")
    
    designs = AIRoomDesign.objects.filter(
        client_id=request.session["log_id"]
    ).order_by("-created_at")

    return render(
        request,
        "ai_room_history.html",
        {
            "designs": designs
        }
    )

@role_required("client", "admin")
@require_http_methods(["GET", "POST"])
def ai_room_edit(request, design_id):

    if request.session.get("log_role") == "admin":
        old_design = get_object_or_404(
            AIRoomDesign,
            id=design_id
        )
    else:
        old_design = get_object_or_404(
            AIRoomDesign,
            id=design_id,
            client_id=request.session["log_id"]
        )

    if request.method == "POST":

        edit_prompt = request.POST.get(
            "edit_prompt",
            ""
        ).strip()

        if not edit_prompt:
            messages.error(request, "Please enter what you want to change.")
            return redirect("ai_room_edit", design_id=design_id)
        if len(edit_prompt) > ROOM_PROMPT_MAX_LENGTH:
            messages.error(request, "Enter up to 2,000 characters.")
            return redirect("ai_room_edit", design_id=design_id)

        # -----------------------------------------
        # FIND ROOT DESIGN
        # -----------------------------------------

        root_design = old_design

        while root_design.parent_design:
            root_design = root_design.parent_design

        # -----------------------------------------
        # FIND NEXT VERSION
        # -----------------------------------------

        last_version = AIRoomDesign.objects.filter(
            parent_design=root_design
        ).order_by("-version").first()

        if last_version:
            next_version = last_version.version + 1
        else:
            next_version = old_design.version + 1

        # -----------------------------------------
        # CREATE NEW DESIGN VERSION
        # -----------------------------------------

        new_design = AIRoomDesign.objects.create(
            client=old_design.client,
            original_image=old_design.original_image,
            room_type=old_design.room_type,
            room_size=old_design.room_size,
            design_style=old_design.design_style,
            color_theme=old_design.color_theme,
            lighting=old_design.lighting,
            budget=old_design.budget,
            prompt=edit_prompt,
            status="processing",
            parent_design=root_design,
            version=next_version
        )

        try:

            # -----------------------------------------
            # GENERATE NEW IMAGE
            # -----------------------------------------

            image_base64 = generate_room_design(new_design)

            # -----------------------------------------
            # SAVE GENERATED IMAGE
            # -----------------------------------------

            image_data = base64.b64decode(image_base64)

            new_design.generated_image.save(
                f"room_design_{new_design.id}.png",
                ContentFile(image_data),
                save=False
            )

            # -----------------------------------------
            # MARK AS COMPLETED
            # -----------------------------------------

            new_design.status = "completed"

            new_design.save()

            messages.success(
                request,
                "Your room design has been updated successfully."
            )

            return redirect(
                "ai_room_result",
                design_id=new_design.id
            )

        except Exception as error:
            logger.error("Room design update failed (%s)", type(error).__name__)

            new_design.status = "failed"
            new_design.save(update_fields=["status"])

            messages.error(
                request,
                "Unable to generate the updated room design."
            )

            return redirect(
                "ai_room_edit",
                design_id=design_id
            )

    return render(request, "ai_room_edit.html", {
        "design": old_design
    })

# def ai_room_edit(request, design_id):

#     if 'log_id' not in request.session:
#         return redirect("login")

#     # ==========================================
#     # GET CURRENT DESIGN
#     # ==========================================

#     old_design = get_object_or_404(
#         AIRoomDesign,
#         id=design_id,
#         client_id=request.session["log_id"]
#     )

#     # ==========================================
#     # POST
#     # ==========================================

#     if request.method == "POST":

#         edit_prompt = request.POST.get(
#             "edit_prompt",
#             ""
#         ).strip()

#         if not edit_prompt:

#             messages.error(
#                 request,
#                 "Please enter what you want to change."
#             )

#             return redirect(
#                 "ai_room_edit",
#                 design_id=design_id
#             )

#         # ==========================================
#         # FIND ROOT DESIGN
#         # ==========================================

#         root_design = old_design

#         while root_design.parent_design:

#             root_design = root_design.parent_design

#         # ==========================================
#         # FIND NEXT VERSION
#         # ==========================================

#         last_version = AIRoomDesign.objects.filter(
#             parent_design=root_design
#         ).order_by("-version").first()

#         if last_version:

#             next_version = last_version.version + 1

#         else:

#             next_version = old_design.version + 1

#         # ==========================================
#         # CREATE NEW VERSION
#         # ==========================================

#         new_design = AIRoomDesign.objects.create(

#             client=old_design.client,

#             # Keep original room image
#             original_image=old_design.original_image,

#             room_type=old_design.room_type,

#             design_style=old_design.design_style,

#             color_theme=old_design.color_theme,

#             lighting=old_design.lighting,

#             budget=old_design.budget,

#             prompt=edit_prompt,

#             status="processing",

#             # ======================================
#             # VERSIONING
#             # ======================================

#             parent_design=root_design,

#             version=next_version
#         )

#         print("====================================")
#         print("AI VERSION GENERATION")
#         print("Root Design:", root_design.id)
#         print("Old Design:", old_design.id)
#         print("New Design:", new_design.id)
#         print("Version:", next_version)
#         print("Edit Prompt:", edit_prompt)
#         print("====================================")

#         try:

#             # ==========================================
#             # GENERATE IMAGE
#             # ==========================================

#             generated_image = generate_room_design(
#                 new_design
#             )

#             print(
#                 "AI image generated successfully"
#             )

#             # ==========================================
#             # BASE64 → BYTES
#             # ==========================================

#             image_bytes = base64.b64decode(
#                 generated_image
#             )

#             # ==========================================
#             # SAVE IMAGE
#             # ==========================================

#             new_design.generated_image.save(

#                 f"room_design_{new_design.id}.png",

#                 ContentFile(image_bytes),

#                 save=False
#             )

#             # ==========================================
#             # COMPLETE
#             # ==========================================

#             new_design.status = "completed"

#             new_design.save()

#             print("====================================")
#             print("AI VERSION COMPLETED")
#             print("Design ID:", new_design.id)
#             print("Version:", new_design.version)
#             print(
#                 "Generated:",
#                 new_design.generated_image.name
#             )
#             print("====================================")

#             messages.success(
#                 request,
#                 f"Design version {new_design.version} created successfully!"
#             )

#             return redirect(
#                 "ai_room_result",
#                 design_id=new_design.id
#             )

#         except Exception as e:

#             print("====================================")
#             print("AI VERSION ERROR")
#             print(e)
#             print("====================================")

#             new_design.status = "failed"

#             new_design.save(
#                 update_fields=["status"]
#             )

#             messages.error(
#                 request,
#                 "AI generation failed. Please try again."
#             )

#             return redirect(
#                 "ai_room_result",
#                 design_id=new_design.id
#             )

#     # ==========================================
#     # GET EDIT PAGE
#     # ==========================================

#     return render(
#         request,
#         "ai_room_edit.html",
#         {
#             "design": old_design
#         }
#     )

@role_required("client")
@require_POST
def save_ai_design(request, design_id):

    design = get_object_or_404(
        AIRoomDesign,
        id=design_id,
        client_id=request.session["log_id"]
    )

    design.is_saved = not design.is_saved

    design.save(update_fields=["is_saved"])

    if design.is_saved:
        messages.success(
            request,
            "Design saved successfully!"
        )
    else:
        messages.success(
            request,
            "Design removed from saved designs."
        )

    return redirect(
        "ai_room_result",
        design_id=design.id
    )

# def save_ai_design(request, design_id):

#     if 'log_id' not in request.session:
#         return redirect("login")

#     design = get_object_or_404(
#         AIRoomDesign,
#         id=design_id,
#         client_id=request.session["log_id"]
#     )

#     design.is_saved = not design.is_saved

#     design.save(
#         update_fields=["is_saved"]
#     )

#     if design.is_saved:

#         messages.success(
#             request,
#             "Design saved successfully!"
#         )

#     else:

#         messages.success(
#             request,
#             "Design removed from saved designs."
#         )

#     return redirect(
#         "ai_room_result",
#         design_id=design.id
#     )

@role_required("client")
def ai_saved_designs(request):

    designs = AIRoomDesign.objects.filter(
        client_id=request.session["log_id"],
        is_saved=True
    ).order_by("-created_at")

    return render(
        request,
        "ai_saved_designs.html",
        {
            "designs": designs
        }
    )

# def ai_saved_designs(request):

#     if 'log_id' not in request.session:
#         return redirect("login")

#     designs = AIRoomDesign.objects.filter(
#         client_id=request.session["log_id"],
#         is_saved=True
#     ).order_by("-created_at")

#     return render(
#         request,
#         "ai_saved_designs.html",
#         {
#             "designs": designs
#         }
#     )

@role_required("client", "admin")
def ai_room_versions(request, design_id):

    if request.session.get("log_role") == "admin":
        design = get_object_or_404(
            AIRoomDesign,
            id=design_id
        )
    else:
        design = get_object_or_404(
            AIRoomDesign,
            id=design_id,
            client_id=request.session["log_id"]
        )

    root_design = design

    while root_design.parent_design:
        root_design = root_design.parent_design

    versions = AIRoomDesign.objects.filter(
        Q(id=root_design.id) |
        Q(parent_design=root_design)
    ).order_by("version")

    return render(request, "ai_room_versions.html", {
        "design": root_design,
        "versions": versions
    })

# def ai_room_versions(request, design_id):

#     if 'log_id' not in request.session:
#         return redirect("login")

#     design = get_object_or_404(
#         AIRoomDesign,
#         id=design_id,
#         client_id=request.session["log_id"]
#     )

#     # ==========================================
#     # FIND ROOT DESIGN
#     # ==========================================

#     root_design = design

#     while root_design.parent_design:

#         root_design = root_design.parent_design

#     # ==========================================
#     # GET ALL VERSIONS
#     # ==========================================

#     versions = AIRoomDesign.objects.filter(
#         Q(id=root_design.id) |
#         Q(parent_design=root_design)
#     ).order_by("version")

#     return render(
#         request,
#         "ai_room_versions.html",
#         {
#             "design": root_design,
#             "versions": versions
#         }
#     )

@role_required("client")
@require_POST
def delete_ai_design(request, design_id):

    if 'log_id' not in request.session:
        return redirect("login")

    design = get_object_or_404(
        AIRoomDesign,
        id=design_id,
        client_id=request.session["log_id"]
    )

    if request.method == "POST":

        design.delete()

        messages.success(
            request,
            "Design deleted successfully."
        )

        return redirect("ai_room_history")

    return redirect(
        "ai_room_history"
    )

@role_required("client", "admin")
@require_POST
@transaction.atomic
def restore_design_version(request, design_id, version_id):

    if "log_id" not in request.session:
        return redirect("login")

    design = get_object_or_404(
        AIRoomDesign.objects.select_for_update(),
        id=design_id,
        client_id=request.session["log_id"]
    )

    version = get_object_or_404(
        DesignVersion,
        id=version_id,
        design=design
    )

    # ---------------------------------
    # 1. Backup current design
    # ---------------------------------

    max_version = design.design_versions.aggregate(
        max_version=Max("version")
    )["max_version"]

    next_version = (max_version or 0) + 1

    backup_version = DesignVersion.objects.create(
        design=design,
        version=next_version,
        room_type=design.room_type,
        room_size=design.room_size,
        design_style=design.design_style,
        color_theme=design.color_theme,
        lighting=design.lighting,
        budget=design.budget,
        design_plan=design.prompt,
    )

    # Backup current image
    if design.generated_image:

        with design.generated_image.open("rb") as image_file:

            backup_version.generated_image.save(
                f"version_{next_version}.png",
                ContentFile(image_file.read()),
                save=True
            )

    # ---------------------------------
    # 2. Restore selected version
    # ---------------------------------

    design.room_type = version.room_type
    design.room_size = version.room_size
    design.design_style = version.design_style
    design.color_theme = version.color_theme
    design.lighting = version.lighting
    design.budget = version.budget

    design.prompt = version.design_plan or ""

    design.generated_image = version.generated_image

    design.status = "completed"

    design.save()

    return redirect(
        "ai_room_result",
        design_id=design.id
    )
