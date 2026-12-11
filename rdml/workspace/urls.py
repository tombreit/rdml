# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.urls import path

from . import views

app_name = "workspace"

urlpatterns = [
    path("", views.home, name="home"),
    path("resource/new/", views.resource_new, name="resource_new"),
    path("curators/lookup/", views.curator_lookup, name="curator_lookup"),
    path("resource/<uuid:pk>/", views.resource_edit, name="resource_edit"),
    path("resource/<uuid:pk>/lookup/<str:name>/", views.resource_lookup, name="resource_lookup"),
    path("resource/<uuid:pk>/history/", views.resource_history, name="resource_history"),
    path("notifications/<uuid:notification_pk>/dismiss/", views.notification_dismiss, name="notification_dismiss"),
    path("notifications/dismiss/", views.notifications_dismiss_all, name="notifications_dismiss_all"),
]
