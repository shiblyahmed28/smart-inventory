from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("app.urls")),
    path("", RedirectView.as_view(url="/api/health/", permanent=False)),
]
