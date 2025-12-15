"""
URL configuration for bizcore project.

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
from django.urls import path, include,re_path
from django.conf import settings
from django.conf.urls.static import static
import users.urls
import clubs.urls
import events.urls
import ai_assistant.urls
import notifications.urls
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
from rest_framework import permissions
from django.http import FileResponse, Http404
import os


schema_view = get_schema_view(
    openapi.Info(
        title="BizApp API",
        default_version="v1",
        description="API documentation for BizApp project",
        contact=openapi.Contact(email="support@testyourapp.online"),
        license=openapi.License(name="BSD License"),
    ),
    public=True,
    permission_classes=[permissions.AllowAny],
)
from django.http import FileResponse, Http404
from django.conf import settings
import os

def serve_media(request, path):
    """Serve media files"""
    file_path = os.path.join(settings.MEDIA_ROOT, path)
    if os.path.exists(file_path):
        return FileResponse(open(file_path, 'rb'))
    else:
        raise Http404("File not found")

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/users/', include(users.urls)),
    path('api/events/', include(events.urls)),
    path('api/clubs/', include(clubs.urls)),
    path('api/notifications/', include(notifications.urls)),
    path('api/news/', include("news.urls")),
    path("api/", include(ai_assistant.urls)),
    path("api/ai/matchmaking/", include("ai_matchmaking.urls")),
     path('swagger/', schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),
    path('redoc/', schema_view.with_ui('redoc', cache_timeout=0), name='schema-redoc'),
    re_path(r'^media/(?P<path>.*)$', serve_media, name='serve_media'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
