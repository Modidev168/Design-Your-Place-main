from django.contrib.admin import AdminSite
from django.contrib.admin.models import LogEntry
from django.core.paginator import Paginator
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.text import Truncator

from .admin_analytics import dashboard


class ProjectAdminSite(AdminSite):
    enable_nav_sidebar = False
    site_header = "Interior Home Decor"
    site_title = "Design Your Place admin"
    index_title = "Admin dashboard"
    index_template = "admin/project_dashboard.html"

    sections = {
        "Accounts and access": {
            "myapp.registermodel": "Website accounts",
            "auth.user": "Django users and staff",
            "auth.group": "Permission groups",
        },
        "Design catalog": {
            "myapp.packages": "Packages",
            "myapp.portfolio": "Portfolio entries",
            "myapp.packagecategory": "Package types",
            "myapp.portfoliocategory": "Design styles",
            "myapp.category": "Categories",
        },
        "Bookings and feedback": {
            "myapp.booking": "Bookings",
            "myapp.payment": "Payments",
            "myapp.contact": "Contact messages",
            "myapp.review": "Reviews",
        },
        "AI designs and chat": {
            "myapp.airoomdesign": "AI room designs",
            "myapp.designversion": "Design versions",
            "chatbot.chatconversation": "Conversations",
            "chatbot.chatmessage": "Chat messages",
            "chatbot.designcontext": "Chat design details",
        },
    }

    def get_app_list(self, request, app_label=None):
        apps = super().get_app_list(request, app_label)
        names = {key: name for section in self.sections.values() for key, name in section.items()}
        for app in apps:
            if app["app_label"] == "myapp":
                app["name"] = "Design Your Place"
            for item in app["models"]:
                item["name"] = names.get(item["model"]._meta.label_lower, item["name"])
        return apps

    def each_context(self, request):
        context = super().each_context(request)
        items = {entry["model"]._meta.label_lower: entry
                 for app in context["available_apps"] for entry in app["models"]}
        sections = {}
        icons = ("users", "shield-check", "key-round", "package", "images", "layers", "palette",
                 "tags", "calendar-days", "credit-card", "mail", "star", "wand-sparkles",
                 "history", "messages-square", "message-square", "notebook")
        icon_iter = iter(icons)
        for heading, labels in self.sections.items():
            visible = []
            for key in labels:
                icon = next(icon_iter)
                if key in items:
                    entry = items[key]
                    entry["icon"] = icon
                    url = entry["admin_url"] or entry["add_url"]
                    entry["active"] = bool(url and request.path.startswith(url))
                    if entry["active"]:
                        context["current_entry"] = entry
                    if url:
                        visible.append(entry)
            if visible:
                sections[heading] = visible
        context.update(sections=sections, admin_items=items)
        return context

    def get_urls(self):
        pages = [path(f"{page}/", self.admin_view(self.workspace), {"page": page}, name=page)
                 for page in ("activity", "settings", "profile", "search")]
        return pages + super().get_urls()

    def activity(self, request, items):
        logs = LogEntry.objects.select_related("user", "content_type").order_by("-action_time")
        if not request.user.is_superuser:
            logs = logs.filter(user=request.user)
        page = Paginator(logs, 15).get_page(request.GET.get("log_page"))
        for log in page:
            key = str(log.content_type.app_label) + "." + log.content_type.model if log.content_type else ""
            if not log.is_deletion() and items.get(key, {}).get("admin_url"):
                log.link = log.get_admin_url()
        return page

    def workspace(self, request, page):
        context = self.each_context(request)
        titles = {"activity": "Recent activity", "settings": "Settings",
                  "profile": "Admin profile", "search": "Search results"}
        context.update(page=page, title=titles[page])
        if page == "activity":
            context["activity"] = self.activity(request, context["admin_items"])
        if page == "search":
            term = request.GET.get("q", "").strip()[:100]
            results = []
            for entry in context["admin_items"].values():
                if not term or not entry["admin_url"]:
                    continue
                manager = self.get_model_admin(entry["model"])
                if not manager.get_search_fields(request):
                    continue
                records = manager.get_queryset(request)
                related = manager.get_list_select_related(request)
                if isinstance(related, (list, tuple)) and related:
                    records = records.select_related(*related)
                matches, distinct = manager.get_search_results(request, records, term)
                if distinct:
                    matches = matches.distinct()
                for record in matches[:5]:
                    if manager.has_view_or_change_permission(request, record):
                        url = reverse("admin:" + record._meta.label_lower.replace(".", "_") + "_change",
                                      args=[record.pk])
                        results.append((entry["name"], Truncator(str(record)).chars(80), url))
            context.update(term=term, results=results)
        return TemplateResponse(request, "admin/workspace.html", context)

    def index(self, request, extra_context=None):
        response = super().index(request, extra_context)
        context = response.context_data
        items = context["admin_items"]
        context.update(dashboard(request, items, self))
        context["activity"] = self.activity(request, items)
        context["shortcuts"] = [items[k] for k in ("myapp.packages", "myapp.portfolio", "myapp.registermodel")
                                if items.get(k, {}).get("add_url")]
        return response
