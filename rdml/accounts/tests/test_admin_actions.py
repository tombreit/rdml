# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The user admin's action "Remove staff status of selected users"."""

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage")]

ACTION = "remove_staff_status"


def changelist():
    return reverse("admin:accounts_customuser_changelist")


def run_action(client, *users):
    return client.post(changelist(), {"action": ACTION, "_selected_action": [user.pk for user in users]}, follow=True)


@pytest.fixture
def make_user(django_user_model):
    def make(email, **flags):
        user = django_user_model.objects.create_user(email=email, password="secret")
        for name, value in flags.items():
            setattr(user, name, value)
        user.save()
        return user

    return make


@pytest.fixture
def root(make_user):
    return make_user("root@example.org", is_staff=True, is_superuser=True)


def test_removes_the_staff_status_and_logs_it(client, root, make_user):
    former_editors = [make_user(f"editor{n}@example.org", is_staff=True) for n in (1, 2)]
    curator = make_user("curator@example.org")
    client.force_login(root, backend="django.contrib.auth.backends.ModelBackend")

    response = run_action(client, *former_editors, curator)

    for user in [*former_editors, curator]:
        user.refresh_from_db()
        assert not user.is_staff
    assert "Removed the staff status of 2 users." in response.content.decode()
    entries = LogEntry.objects.filter(user=root, object_id__in=[str(user.pk) for user in former_editors])
    assert [entry.get_change_message() for entry in entries] == ["Changed Staff status."] * 2


def test_keeps_the_acting_user_and_superusers(client, root, make_user):
    admin = make_user("admin@example.org", is_staff=True)
    admin.user_permissions.add(*Permission.objects.filter(codename__in=["view_customuser", "change_customuser"]))
    other_root = make_user("root2@example.org", is_staff=True, is_superuser=True)
    client.force_login(admin, backend="django.contrib.auth.backends.ModelBackend")

    response = run_action(client, admin, other_root)

    admin.refresh_from_db()
    other_root.refresh_from_db()
    assert admin.is_staff and other_root.is_staff
    html = response.content.decode()
    assert "Removed the staff status of 0 users." in html
    assert "Kept the staff status of yourself and of superusers:" in html
    assert "admin@example.org" in html and "root2@example.org" in html


def test_only_offered_with_the_change_permission(client, make_user):
    viewer = make_user("viewer@example.org", is_staff=True)
    viewer.user_permissions.add(Permission.objects.get(codename="view_customuser"))
    editor = make_user("editor@example.org", is_staff=True)
    client.force_login(viewer, backend="django.contrib.auth.backends.ModelBackend")

    assert f'value="{ACTION}"' not in client.get(changelist()).content.decode()
    run_action(client, editor)
    editor.refresh_from_db()
    assert editor.is_staff
