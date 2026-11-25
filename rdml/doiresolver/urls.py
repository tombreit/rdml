# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.urls import path

from .views import (
    landing_page,
    # DoiListView,
    landing_page_list,
)

app_name = "doiresolver"

urlpatterns = [
    path("", landing_page_list, name="doi-list"),
    path("<uuid:pk_uuid>/", landing_page, name="landing-page"),
    path("<slug:identifier>/", landing_page, name="landing-page"),
    # path('<str:identifier>/', landing_page, name="landing-page"),
]
