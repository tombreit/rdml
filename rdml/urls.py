# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.defaults import server_error
from django.views.generic.base import RedirectView

urlpatterns = [
    path("_500/", server_error),  # Forcefully raise 500 Internal Server Error
    path("", RedirectView.as_view(url="resource/", permanent=False)),
    path("admin/", admin.site.urls),
    path("accounts/", include("rdml.accounts.urls")),
    path("resource/", include("rdml.doiresolver.urls")),
    path("doimanager/", include("rdml.doimanager.urls")),
    # The dashboard's numbers are on My resources now (for administrators).
    path("dashboard/", RedirectView.as_view(pattern_name="workspace:home", permanent=False)),
    path("workspace/", include("rdml.workspace.urls")),
]

if settings.DEBUG:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += debug_toolbar_urls()
