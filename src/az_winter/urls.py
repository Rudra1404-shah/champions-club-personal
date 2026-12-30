from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("az_winter.accounts.urls")),
    path("api/members/", include("az_winter.members.urls")),
    # courts, sales, crm, finance, hr: added as each API is built (see PROGRESS.md)
]
