from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.validators import RegexValidator
from django.db.models import OuterRef, Subquery
from django.utils.html import format_html
from myproject.admin_analytics import rupees
from .admin_reports import ReportAdminMixin
from .models import (
    AIRoomDesign, DesignVersion, Packagecategory, Payment, Portfoliocategory,
    booking, category, contact, packages, portfolio, registermodel, review,
)

admin.site.unregister(get_user_model())


def validate_upload(image):
    if image.size > 10 * 1024 * 1024:
        raise forms.ValidationError("Select an image up to 10 MB.")


class PhoneField(forms.CharField):
    def __init__(self, **kwargs):
        super().__init__(validators=[RegexValidator(r"^[0-9]{10}$", "Enter a 10-digit phone number.")],
                         widget=forms.TextInput(attrs={"inputmode": "numeric", "pattern": "[0-9]{10}"}),
                         max_length=10, **kwargs)


@admin.register(get_user_model())
class StaffAccountAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "is_active", "is_staff",
                    "is_superuser", "date_joined", "last_login")
    list_per_page = 25


class RegisterAccountForm(forms.ModelForm):
    phone = PhoneField()
    Identy_Card = forms.ImageField(required=False, label="Identity card", validators=[validate_upload])
    password = forms.CharField(
        required=False, strip=False, min_length=8, max_length=128,
        widget=forms.PasswordInput, help_text="Leave blank to keep the current password.",
    )

    class Meta:
        model = registermodel
        fields = ("fullname", "email", "password", "phone", "Identy_Card", "Role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["Role"] = self.instance.account_role
        elif "password" in self.fields:
            self.fields["password"].required = True
            self.fields["password"].help_text = "Use at least 8 characters and avoid common passwords."
        if "fullname" in self.fields:
            self.fields["fullname"].label = "Full name"

    def clean_email(self):
        email = self.cleaned_data["email"]
        if registermodel.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("An account already uses this email address.")
        return email

    def clean_password(self):
        password = self.cleaned_data["password"]
        if password:
            validate_password(password)
            return make_password(password)
        if self.instance.pk:
            return self.instance.password
        raise forms.ValidationError("Enter an initial password.")


@admin.register(registermodel)
class RegisterAccountAdmin(admin.ModelAdmin):
    form = RegisterAccountForm
    list_display = ("id", "person", "email", "phone", "Role", "linked_login")
    list_display_links = ("id", "person")

    @admin.display(description="Name", ordering="fullname")
    def person(self, obj):
        return format_html('<span class="avatar">{}</span> {}', obj.fullname[:1].upper(), obj.fullname)

    @admin.display(description="Linked last login")
    def linked_login(self, obj):
        return getattr(obj, "login_time", None)

    fields = RegisterAccountForm.Meta.fields
    search_fields = ("fullname", "email", "phone")
    list_filter = ("Role",)
    ordering = ("-pk",)

    def get_fields(self, request, obj=None):
        if obj and not self.has_change_permission(request, obj):
            return tuple(field for field in self.fields if field != "password")
        return self.fields

    def get_queryset(self, request):
        records = super().get_queryset(request)
        if request.user.has_perm("auth.view_user") or request.user.has_perm("auth.change_user"):
            users = get_user_model().objects.filter(username=OuterRef("email"), is_staff=False)
            records = records.annotate(login_time=Subquery(users.values("last_login")[:1]))
        return records if request.user.is_superuser else records.exclude(Role__iexact="admin")

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name == "Role" and not request.user.is_superuser:
            kwargs["choices"] = [(key, label) for key, label in db_field.choices if key != "admin"]
        return super().formfield_for_choice_field(db_field, request, **kwargs)


class UniqueNameForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        model = self._meta.model
        for key, value in list(data.items()):
            if value and model.objects.exclude(pk=self.instance.pk).filter(**{key + "__iexact": value}).exists():
                self.add_error(key, "That name is already in use.")
        return data


@admin.register(category)
class CategoryAdmin(admin.ModelAdmin):
    form = UniqueNameForm
    list_display = ("id", "catname")
    search_fields = ("catname",)


@admin.register(Packagecategory)
class PackageTypeAdmin(admin.ModelAdmin):
    form = UniqueNameForm
    list_display = ("id", "Packcatname")
    search_fields = ("Packcatname",)


@admin.register(Portfoliocategory)
class StyleAdmin(admin.ModelAdmin):
    form = UniqueNameForm
    list_display = ("id", "Portcatname")
    search_fields = ("Portcatname",)


class ListingAdmin(admin.ModelAdmin):
    list_per_page = 24
    ordering = ("-pk",)
    exclude = ("client_id",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "Designerid":
            kwargs.update(label="Designer account", queryset=registermodel.objects.filter(Role__iexact="designer"))
        if db_field.name == "catid":
            kwargs.update(label="Category", required=False)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "ExtraServices":
            kwargs["required"] = False
        if db_field.name == "package_price":
            kwargs["min_value"] = 1
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if isinstance(field, forms.ImageField):
            field.validators.append(validate_upload)
            field.widget.attrs["aria-label"] = "Package image" if db_field.name == "package_img" else "Sample image"
            field.widget.attrs["accept"] = "image/*"
        return field


@admin.register(packages)
class PackageAdmin(ListingAdmin):
    list_select_related = ("package_type",)
    list_display = ("id", "Designer_Name", "package_type", "package_category", "package_price", "time_duration", "package_images")
    search_fields = ("Designer_Name", "Designerid__email", "package_desc", "package_category", "package_type__Packcatname")
    list_filter = ("package_type", "package_design_style", "BhkType")


@admin.register(portfolio)
class PortfolioAdmin(ListingAdmin):
    list_select_related = ("designstyle",)
    list_display = ("id", "Designer_Name", "designstyle", "experience", "sample_design")
    search_fields = ("Designer_Name", "Designerid__email", "designerskill", "aboutyourself")
    list_filter = ("designstyle", "catid")


class AppointmentForm(forms.ModelForm):
    cancel = forms.BooleanField(required=False, label="Cancel booking",
                                help_text="Cancelling does not refund a payment. Leave unchecked to retain the status.")

    def clean_cancel(self):
        cancel = self.cleaned_data["cancel"]
        if cancel:
            current = booking.objects.select_for_update().get(pk=self.instance.pk)
            if current.status not in ("Pending", "Confirmed"):
                raise forms.ValidationError("Only pending and confirmed bookings can be canceled.")
        return cancel


@admin.register(booking)
class BookingAdmin(ReportAdminMixin, admin.ModelAdmin):
    form = AppointmentForm
    export_fields = ("id", "Client_Name", "package_type", "date_time", "totalamount", "status")
    change_form_template = "admin/appointment.html"

    def get_fieldsets(self, request, obj=None):
        if not self.has_change_permission(request, obj):
            return [(title, {"fields": tuple(f for f in options["fields"] if f != "cancel")})
                    for title, options in self.fieldsets]
        return self.fieldsets

    def save_model(self, request, obj, form, change):
        fields = ["date_time", "location", "requirement"]
        if form.cleaned_data["cancel"]:
            obj.status = "canceled"
            fields.append("status")
        obj.save(update_fields=fields)

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        if obj and self.admin_site.get_model_admin(Payment).has_view_or_change_permission(request):
            context["payments"] = obj.payment_set.order_by("-pk")
        return super().render_change_form(request, context, add, change, form_url, obj)

    @admin.display(description="Designer", ordering="Designerid__fullname")
    def designer(self, obj):
        return obj.Designerid

    @admin.display(description="Total (INR)", ordering="totalamount")
    def amount_display(self, obj):
        return rupees(obj.totalamount) if obj.totalamount is not None else None

    list_display = ("id", "Client_Name", "designer", "package_type", "date_time", "amount_display", "status")
    search_fields = ("=id", "Client_Name", "Designerid__fullname", "location", "package_type")
    list_filter = ("status", "date_time", "package_type")
    list_select_related = ("Designerid",)
    ordering = ("-pk",)
    fieldsets = (
        ("Appointment", {"fields": ("Client_Name", "Designerid", "date_time", "location", "requirement", "cancel")}),
        ("Order", {"fields": ("status", "totalamount", "package_id", "package_type", "package_category",
                              "design_style", "BHKType", "propertySize", "Time_duration", "services", "client_id")}),
    )
    readonly_fields = ("Client_Name", "client_id", "package_id", "Designerid", "package_type",
                       "package_category", "totalamount", "status", "design_style", "services",
                       "BHKType", "propertySize", "Time_duration")

    def has_add_permission(self, request):
        return False

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "requirement":
            kwargs["required"] = False
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def has_delete_permission(self, request, obj=None):
        return False


class ContactForm(forms.ModelForm):
    phone_number = PhoneField(label="Phone number")


@admin.register(contact)
class ContactAdmin(admin.ModelAdmin):
    form = ContactForm
    list_display = ("id", "name", "email", "subject", "phone_number")
    search_fields = ("name", "email", "subject", "message", "phone_number")
    ordering = ("-pk",)
    readonly_fields = ("client_id", "Designerid")


@admin.register(review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "star", "review")
    list_filter = ("star",)
    search_fields = ("name", "review")
    readonly_fields = ("client_id",)
    ordering = ("-pk",)


@admin.register(Payment)
class PaymentAdmin(ReportAdminMixin, admin.ModelAdmin):
    export_fields = ("id", "booking_id", "booking__Client_Name", "amount", "status", "created_at",
                     "razorpay_order_id", "razorpay_payment_id")
    list_select_related = ("booking",)

    @admin.display(description="Customer", ordering="booking__Client_Name")
    def customer(self, obj):
        return obj.booking.Client_Name

    @admin.display(description="Gateway")
    def gateway(self, obj):
        return "Razorpay" if obj.razorpay_order_id or obj.razorpay_payment_id else None

    @admin.display(description="Amount (INR)", ordering="amount")
    def amount_display(self, obj):
        return rupees(obj.amount)

    list_display = ("id", "customer", "booking_id", "amount_display", "status", "created_at",
                    "gateway", "razorpay_payment_id", "razorpay_order_id")
    list_filter = ("status", "created_at")
    search_fields = ("=booking__id", "booking__Client_Name", "razorpay_order_id", "razorpay_payment_id")
    ordering = ("-created_at",)
    fields = ("booking", "amount", "status", "created_at", "razorpay_order_id", "razorpay_payment_id")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AIRoomDesign)
class RoomDesignAdmin(admin.ModelAdmin):
    change_list_template = "admin/design_list.html"
    change_form_template = "admin/design_detail.html"
    list_per_page = 18

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        if obj and self.admin_site.get_model_admin(DesignVersion).has_view_or_change_permission(request):
            context["versions"] = obj.design_versions.all()
        return super().render_change_form(request, context, add, change, form_url, obj)

    list_display = ("id", "client", "room_type", "design_style", "status", "is_saved", "created_at")
    list_filter = ("status", "room_type", "design_style", "is_saved", "created_at")
    search_fields = ("client__fullname", "client__email", "prompt")
    list_select_related = ("client",)
    readonly_fields = ("client", "chat_conversation", "parent_design", "version", "created_at",
                       "original_image", "generated_image", "status")
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False


@admin.register(DesignVersion)
class DesignVersionAdmin(admin.ModelAdmin):
    list_display = ("id", "design", "version", "room_type", "design_style", "created_at")
    list_select_related = ("design__client",)
    list_filter = ("room_type", "design_style", "created_at")
    search_fields = ("design__client__fullname", "design__client__email", "design_plan")
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
