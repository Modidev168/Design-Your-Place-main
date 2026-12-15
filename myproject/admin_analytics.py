"""Permission-scoped reporting for the admin home."""
from datetime import date, timedelta
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.urls import reverse
from django.utils import timezone


def rupees(value):
    whole, decimals = f"{value or 0:.2f}".split(".")
    groups = [whole[-3:]]
    rest = whole[:-3]
    while rest:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    return "₹" + ",".join(groups) + "." + decimals


PERIODS = {"all": "All time", "today": "Today", "week": "Last 7 days",
           "month": "Last 30 days", "mtd": "This month", "year": "This year", "custom": "Custom dates"}


def dates(params):
    today = timezone.localdate()
    period = params.get("period", "all")
    starts = {"today": today, "week": today - timedelta(days=6), "month": today - timedelta(days=29),
              "mtd": today.replace(day=1), "year": today.replace(month=1, day=1)}
    if period in starts:
        return period, starts[period], today, ""
    if period == "custom":
        try:
            start, end = (date.fromisoformat(params.get(name, "")) for name in ("start", "end"))
            if date(1900, 1, 1) <= start <= end <= date(9998, 12, 31):
                return period, start, end, ""
        except ValueError:
            pass
        return "all", None, None, "Choose a valid start and end date in chronological order. Showing all time."
    return "all", None, None, ""


def monthly(records, field, measure):
    return [(row["month"].strftime("%b %Y"), row["value"])
            for row in records.annotate(month=TruncMonth(field)).values("month")
            .annotate(value=measure).order_by("month")]


def grouped(records, field, limit=None):
    rows = records.values(field).annotate(total=Count("pk")).order_by("-total", field)
    return [(row[field] or "Unspecified", row["total"]) for row in rows[:limit]]


def sparkline(series):
    values = series[-12:]
    if len(values) < 2:
        return ""
    low = min(values)
    span = max(values) - low or 1
    return " ".join(f"{i * 64 / (len(values) - 1):.1f},{22 - (value-low)*20/span:.1f}"
                    for i, value in enumerate(values))


def recent_bookings(request, records, show_payments):
    params = request.GET
    statuses = records.order_by("status").values_list("status", flat=True).distinct()
    term = params.get("q", "").strip()[:100]
    if term:
        match = Q(Client_Name__icontains=term) | Q(package_type__icontains=term)
        if term.isdecimal() and len(term) < 18:
            match |= Q(pk=int(term))
        records = records.filter(match)
    if params.get("status"):
        records = records.filter(status=params["status"][:255])
    sorts = {"-date_time": "Newest appointment", "date_time": "Oldest appointment",
             "-totalamount": "Highest amount", "totalamount": "Lowest amount", "-pk": "Recently added",
             "Client_Name": "Customer name"}
    sort = params.get("sort") if params.get("sort") in sorts else "-pk"
    if show_payments:
        records = records.prefetch_related("payment_set")
    page = Paginator(records.order_by(sort, "-pk"), 8).get_page(params.get("page"))
    for order in page:
        order.amount_text = rupees(order.totalamount) if order.totalamount is not None else "—"
        if show_payments:
            payments = sorted(order.payment_set.all(), key=lambda p: p.pk, reverse=True)
            order.payment_text = next((p.status for p in payments if p.status == "Completed"),
                                      payments[0].status if payments else "No payment")
        order.detail = reverse("admin:myapp_booking_change", args=[order.pk])
    return dict(orders=page, statuses=statuses, sorts=sorts, sort=sort, term=term, show_payments=show_payments)


def dashboard(request, items, site):
    period, start, end, error = dates(request.GET)
    cards, charts = [], []
    context = dict(period=period, periods=PERIODS, start=start, end=end, range_error=error,
                   today=timezone.localdate(), cards=cards, charts=charts)

    def chart(title, kind, pairs, money=False):
        charts.append(dict(title=title, kind=kind, labels=[p[0] for p in pairs],
                           series=[{"label": title, "data": [p[1] for p in pairs]}], money=money))

    for key, field, label, icon, states in (
        ("myapp.registermodel", None, "Website accounts", "users", ()),
        ("myapp.booking", "date_time", "Total bookings", "calendar-days", ("Pending", "Confirmed", "Completed")),
        ("myapp.payment", "created_at", "Total revenue", "indian-rupee", ("Completed", "Pending")),
        ("myapp.airoomdesign", "created_at", "AI room designs", "wand-sparkles", ("completed", "failed")),
        ("myapp.contact", None, "Contact messages", "mail", ()),
        ("auth.user", "date_joined", "", "", ()),
    ):
        item = items.get(key)
        if not item or not item["admin_url"]:
            continue
        base = site.get_model_admin(item["model"]).get_queryset(request)
        filters, previous = {}, None
        if field and start:
            filters = {field + "__date__gte": start, field + "__date__lte": end}
            days = (end - start).days + 1
            if start.toordinal() > days:
                previous = base.filter(**{field + "__date__gte": start - timedelta(days=days),
                                          field + "__date__lt": start})
        records = base.filter(**filters)
        if key == "auth.user":
            chart("Django user registrations", "line", monthly(records, field, Count("pk")))
            continue
        money = key == "myapp.payment"
        measures = {"total": Sum("amount", filter=Q(status="Completed"), default=0) if money else Count("pk")}
        measures.update({state: Count("pk", filter=Q(status=state)) for state in states})
        totals = records.aggregate(**measures)
        prior = previous.aggregate(**measures) if previous is not None else {}
        for name, value in totals.items():
            query = filters.copy()
            title = label
            if name != "total":
                title = name.capitalize() + " " + ("payments" if money else "bookings")
                if key == "myapp.airoomdesign":
                    title = "Successful AI designs" if name == "completed" else "Failed AI designs"
                query["status__exact"] = name
            elif money:
                query["status__exact"] = "Completed"
            change = round(100 * (value / prior[name] - 1), 1) if prior.get(name) else None
            cards.append(dict(label=title, value=rupees(value) if money and name == "total" else value,
                              icon=icon, change=change, timeless=not field, primary=name == "total",
                              url=item["admin_url"] + ("?" + urlencode(query) if query else "")))
        primary = cards[-len(totals)]
        if money:
            chart("Monthly revenue", "line", monthly(records.filter(status="Completed"), field, Sum("amount")), True)
            primary["revenue"] = True
            primary["spark"] = sparkline(charts[-1]["series"][0]["data"])
            chart("Payment status", "pie", grouped(records, "status"))
        elif key == "myapp.booking":
            chart("Monthly bookings", "bar", monthly(records, field, Count("pk")))
            primary["spark"] = sparkline(charts[-1]["series"][0]["data"])
            chart("Booking status", "doughnut", grouped(records, "status"))
            popular = records.values("package_id", "package_type").annotate(n=Count("pk")).order_by("-n")[:8]
            chart("Most booked packages", "bar", [(f"#{r['package_id']} {r['package_type']}", r["n"]) for r in popular])
            context.update(recent_bookings(request, records, bool(items.get("myapp.payment", {}).get("admin_url"))))
        elif key == "myapp.airoomdesign":
            rows = list(records.annotate(month=TruncMonth(field)).values("month").annotate(
                success=Count("pk", filter=Q(status="completed")), failed=Count("pk", filter=Q(status="failed"))
            ).order_by("month"))
            charts.append(dict(title="AI generation outcomes", kind="bar",
                               labels=[r["month"].strftime("%b %Y") for r in rows],
                               series=[dict(label=key.title(), data=[r[key] for r in rows]) for key in ("success", "failed")]))
            chart("Popular AI design styles", "bar", grouped(records, "design_style", 8))
    cards.sort(key=lambda card: not card["primary"])
    charts.sort(key=lambda c: c["title"] not in ("Monthly revenue", "Monthly bookings"))
    context["metrics"] = [(c["label"], c["value"], c["url"]) for c in cards]
    return context
