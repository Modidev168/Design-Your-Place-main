import csv

from django.contrib.admin.views.main import IncorrectLookupParameters
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, HttpResponseBadRequest
from django.urls import path, reverse

from myproject.admin_analytics import rupees
from .models import Payment


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


class ReportAdminMixin:
    change_list_template = "admin/report_list.html"
    list_per_page = 25

    def get_urls(self):
        return [path("export/", self.admin_site.admin_view(self.export),
                     name=f"myapp_{self.model._meta.model_name}_export")] + super().get_urls()

    def export(self, request):
        if not request.user.is_superuser or not self.has_view_permission(request):
            raise PermissionDenied
        try:
            records = self.get_changelist_instance(request).queryset
        except IncorrectLookupParameters:
            return HttpResponseBadRequest("Invalid filters")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{self.model._meta.model_name}.csv"'
        writer = csv.writer(response)
        writer.writerow(self.export_fields)
        for row in records.values_list(*self.export_fields).iterator(chunk_size=500):
            writer.writerow([csv_cell(value) for value in row])
        return response

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context)
        context = getattr(response, "context_data", None)
        if context and "cl" in context:
            if request.user.is_superuser:
                context["export_url"] = reverse(f"admin:myapp_{self.model._meta.model_name}_export")
            if self.model is Payment:
                totals = context["cl"].queryset.aggregate(
                    revenue=Sum("amount", filter=Q(status="Completed"), default=0),
                    pending=Count("id", filter=Q(status="Pending")),
                )
                context.update(revenue=rupees(totals["revenue"]), pending=totals["pending"])
        return response
