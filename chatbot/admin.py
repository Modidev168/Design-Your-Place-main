from django.contrib import admin
from django.contrib.admin.views.main import ChangeList
from django.core.paginator import Paginator
from myapp.models import AIRoomDesign
from .models import ChatConversation, ChatMessage, DesignContext

class InboxChangeList(ChangeList):
    def get_filters_params(self, params=None):
        filters = super().get_filters_params(params)
        filters.pop("_thread", None)
        filters.pop("_older", None)
        return filters


@admin.register(ChatConversation)
class ChatConversationAdmin(admin.ModelAdmin):
    change_list_template = "admin/inbox.html"
    list_per_page = 15

    def get_changelist(self, request, **kwargs):
        return InboxChangeList

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context)
        context = getattr(response, "context_data", None)
        if not context or "cl" not in context:
            return response
        conversations = list(context["cl"].result_list)
        if conversations:
            selected = next((c for c in conversations if str(c.pk) == request.GET.get("_thread")), conversations[0])
            context["thread"] = selected
            if self.admin_site.get_model_admin(ChatMessage).has_view_or_change_permission(request):
                messages = selected.messages.order_by("-created_at", "-pk")
                context["history"] = Paginator(messages, 40).get_page(request.GET.get("_older"))
            if self.admin_site.get_model_admin(AIRoomDesign).has_view_or_change_permission(request):
                context["rooms"] = selected.room_designs.order_by("-created_at")[:6]
            if self.admin_site.get_model_admin(DesignContext).has_view_or_change_permission(request):
                context["design_info"] = DesignContext.objects.filter(conversation=selected).first()
        return response

    list_display = ("id","user","title","created_at","updated_at")
    search_fields = ("title", "user__username", "user__email")
    list_select_related = ("user",)
    list_filter = ("created_at",)
    ordering = ("-updated_at",)

@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id","conversation","role","created_at",)
    list_filter = ("role","created_at",)
    search_fields = ("content", "conversation__title", "conversation__user__username")
    list_select_related = ("conversation",)
    ordering = ("-created_at",)


@admin.register(DesignContext)
class DesignContextAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "room_type", "design_style", "budget", "updated_at")
    search_fields = ("conversation__title", "conversation__user__username", "design_plan")
    list_filter = ("room_type", "design_style", "updated_at")
    list_select_related = ("conversation",)
    ordering = ("-updated_at",)
