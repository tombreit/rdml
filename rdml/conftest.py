# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Fixtures shared by the tests of several apps."""

import datetime
import importlib
import os
from itertools import count

import pytest
from django.db import models
from django.utils.text import slugify
from huey.contrib.djhuey import HUEY

from rdml.core import middleware
from rdml.doimanager.models import DataCiteResource
from rdml.organization.models import Branding, Organization, OrganizationalUnit, Person
from rdml.research.models import ContributorPerson, CreatorPerson, FileInfo, ResearchResource

# Not autouse: tests that send requests through the IP restriction opt in,
# e.g. `pytestmark = pytest.mark.usefixtures("allow_localhost")`.


@pytest.fixture
def allow_localhost(monkeypatch):
    """The test client (127.0.0.1) passes the IP restriction."""
    monkeypatch.setattr(middleware, "ips_allowed", {"127.0.0.1"})
    monkeypatch.setattr(middleware, "ips_allowed_all", False)


@pytest.fixture
def deny_all_ips(monkeypatch):
    """No IP passes. The middleware computes its IP sets at import time, so
    ``override_settings(RDML_EDIT_ALLOWED_IP_RANGES=...)`` has no effect."""
    monkeypatch.setattr(middleware, "ips_allowed", set())
    monkeypatch.setattr(middleware, "ips_allowed_all", False)


@pytest.fixture
def plain_static_storage(settings):
    """Templates render {% static %} without a collectstatic manifest."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def no_linkcheck(monkeypatch):
    """Every URL counts as reachable; no network in tests."""
    monkeypatch.setattr("rdml.research.forms.linkchecker", lambda url: True)


@pytest.fixture
def huey_immediate():
    """Run tasks synchronously, as if the consumer picked them up at once."""
    previous = HUEY.immediate
    HUEY.immediate = True
    yield
    HUEY.immediate = previous


@pytest.fixture
def send_notifications(django_capture_on_commit_callbacks, huey_immediate):
    """``with send_notifications(): ...``: deliveries queued inside are sent at once (``mailoutbox``).

    Deliveries are queued when the transaction commits, which tests never do.
    """
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def steward(db):
    """Branding with the data steward address: the administrators' notifications go there."""
    return Branding.objects.create(organization_name="ACME Institute", data_steward_email="steward@example.org")


# For settings/ldap.py when the local .env has no LDAP values: no test may
# reach a directory.
LDAP_PLACEHOLDERS = {
    "AUTH_LDAP_SERVER_URI": "ldaps://dc.example.org",
    "AUTH_LDAP_BIND_DN": "cn=reader,cn=Users,dc=example,dc=org",
    "AUTH_LDAP_BIND_PASSWORD": "secret",
    "AUTH_LDAP_USERS_DN": "cn=Users,dc=example,dc=org",
    "AUTH_LDAP_GROUP_SUPERUSERS": "cn=superusers,cn=Users,dc=example,dc=org",
    "AUTH_LDAP_GROUP_STAFF": "cn=rdml-admins,cn=Users,dc=example,dc=org",
    "AUTH_LDAP_MIRROR_GROUPS_LIST": "rdml-admins",
}


@pytest.fixture
def uses_directory(settings, monkeypatch):
    """With LDAP (``AUTH_LDAP=True``): the settings of settings/ldap.py, whatever the local ``.env`` says.

    Values the environment does not have are placeholders.
    """
    for name, value in LDAP_PLACEHOLDERS.items():
        if name not in os.environ:
            monkeypatch.setenv(name, value)
    # Read once, at the first import: as at startup.
    ldap_settings = importlib.import_module("rdml.settings.ldap")
    for name in dir(ldap_settings):
        if name.isupper():
            setattr(settings, name, getattr(ldap_settings, name))
    settings.AUTH_LDAP = True


@pytest.fixture
def no_directory(settings):
    """Without LDAP (``AUTH_LDAP=False``): local accounts, whatever the local ``.env`` says."""
    settings.AUTH_LDAP = False
    settings.AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]


@pytest.fixture
def directory(monkeypatch, uses_directory):
    """The institute directory for the curators field: add ``{email: fields}`` to it.

    Nobody else is found. No LDAP in tests.
    """
    people = {}
    monkeypatch.setattr("rdml.workspace.forms.find_in_directory", lambda email: people.get(email))
    return people


@pytest.fixture
def publisher(db):
    return Organization.objects.create(name="Publisher", slug="publisher", ror_id="https://ror.org/04a8rd767")


@pytest.fixture
def organizational_unit(db):
    return OrganizationalUnit.objects.create(name="Unit", slug="unit")


@pytest.fixture
def person(publisher):
    return Person.objects.create(
        first_name="Ada", last_name="Example", name_slug="example-ada", email="ada@example.org", organization=publisher
    )


@pytest.fixture
def resource(publisher, organizational_unit):
    """A research resource with a DataCiteResource (no DOI yet) and no curators."""
    resource = ResearchResource.objects.create(
        title_en="Resource",
        slug="resource",
        language="de",
        publisher=publisher,
        organizational_unit=organizational_unit,
    )
    DataCiteResource.objects.create(resource=resource)
    return resource


@pytest.fixture
def curator(django_user_model, resource):
    """A curator as RDML adds them: no staff status, no permissions."""
    user = django_user_model.objects.create_user(email="curator@example.org", password="secret")
    user.first_name, user.last_name = "Cleo", "Curator"
    user.save()
    resource.curators.add(user)
    return user


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(email="other@example.org", password="secret")


# Resource fields without a sentinel: workflow state, users, and the
# relations whose rows get sentinels of their own (see ROW_MODELS).
NO_SENTINEL = {"is_public", "curators", "creators", "contributors", "child_resources"}

# Rows edited with a resource: field path prefix -> model.
ROW_MODELS = {"creators": CreatorPerson, "contributors": ContributorPerson, "files": FileInfo}


class SentinelBuilder:
    """Gives every field a value that identifies it in rendered output.

    Text fields (choices and max_length included: SQLite stores any string)
    hold ``sentinel:<path>:``; related objects are named so. Dates get a
    year of their own, numbers a number of their own. ``needles`` maps each
    field path to the string that shows the field was used.
    """

    def __init__(self):
        self.needles = {}
        self.years = count(2701)
        self.numbers = count(551001)
        self.neutral_organization = Organization.objects.create(name="Neutral organization", slug="neutral")

    def value(self, field, path):
        token = f"sentinel:{path}:"
        if isinstance(field, models.DateField):
            year = next(self.years)
            self.needles[path] = str(year)
            return datetime.date(year, 1, 1)
        if isinstance(field, (models.IntegerField, models.FloatField)):
            number = next(self.numbers)
            self.needles[path] = str(number)
            return number
        self.needles[path] = token
        if field.is_relation:
            return self.named(field.related_model, token)
        return token

    def named(self, model, token):
        """An instance of ``model`` whose required text fields hold ``token``."""
        kwargs = {}
        for field in model._meta.concrete_fields:
            if field.primary_key or field.blank or field.has_default() or not field.editable:
                continue
            if isinstance(field, models.ForeignKey):
                kwargs[field.name] = self.neutral_organization
            elif isinstance(field, models.SlugField):
                kwargs[field.name] = slugify(token)
            elif isinstance(field, models.EmailField):
                kwargs[field.name] = f"{slugify(token)}@example.org"
            else:
                kwargs[field.name] = token
        return model.objects.create(**kwargs)

    def fill(self, instance, fields, prefix=""):
        """Set a sentinel on each of ``fields``; returns the m2m values to add after saving."""
        m2m = {}
        for field in fields:
            path = f"{prefix}{field.name}"
            if field.many_to_many:
                m2m[field.name] = [self.value(field, path)]
            else:
                setattr(instance, field.name, self.value(field, path))
        return m2m


def editable_fields(model, exclude=()):
    fields = [*model._meta.concrete_fields, *model._meta.many_to_many]
    return [
        field
        for field in fields
        if field.editable and not field.primary_key and field.name not in exclude and not field.auto_created
    ]


@pytest.fixture
def sentinel_resource(db):
    """A public resource with a sentinel in every field, one row per inline model.

    :return: ``(resource, needles)``, ``needles`` maps field paths
        (``"title_en"``, ``"creators.person"``) to their sentinel string.
    """
    builder = SentinelBuilder()
    resource = ResearchResource(is_public=True)
    m2m = builder.fill(resource, editable_fields(ResearchResource, exclude=NO_SENTINEL))
    resource.save()
    for name, values in m2m.items():
        getattr(resource, name).set(values)

    for prefix, model in ROW_MODELS.items():
        row = model(resource=resource)
        builder.fill(row, editable_fields(model, exclude={"resource"}), prefix=f"{prefix}.")
        row.save()

    return resource, builder.needles
