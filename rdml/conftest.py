# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Fixtures shared by the tests of several apps."""

import datetime
from itertools import count

import pytest
from django.db import models
from django.utils.text import slugify

from rdml.organization.models import Organization
from rdml.research.models import ContributorPerson, CreatorPerson, FileInfo, ResearchResource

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
