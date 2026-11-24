# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.urls import path

from . import views

app_name = "doimanager"


urlpatterns = [
    path("datacite-metadata/<uuid:resource_id>/", views.datacite_manager, name="datacite_manager"),
    path(
        "datacite-metadata/<uuid:resource_id>/transition/<str:transition_to>/",
        views.datacite_transition,
        name="datacite_transition",
    ),
    path("datacite-metadata/<uuid:resource_id>/push/", views.datacite_push, name="datacite_push"),
]
