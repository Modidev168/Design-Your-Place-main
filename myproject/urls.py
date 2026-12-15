"""
URL configuration for myproject project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path, re_path
from django.conf.urls.static import static
from django.conf import settings
from django.templatetags.static import static as static_url
from django.views.generic import RedirectView
from myapp.views import user_media



urlpatterns = [
    re_path(r"^media/(?P<path>(?:ai_rooms|identity_cards|photos)/.*)$", user_media),
    path("favicon.ico", RedirectView.as_view(url=static_url("images/logo.jpg"))),
    path("admin/", admin.site.urls),
    path("",include("myapp.urls")),
    path("api/chat/",include("chatbot.urls")),
    path("chat/",include("chatbot.urls")),

]+ static(settings.MEDIA_URL,document_root=settings.MEDIA_ROOT)
