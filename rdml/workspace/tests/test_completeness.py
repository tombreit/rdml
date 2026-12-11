# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Recommended fields: one list, chosen by the administrators (D4)."""

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from rdml.notifications.models import NotificationSettings
from rdml.research.models import ContributionPosition, CreatorPerson
from rdml.workspace.completeness import DEFAULT_CHECKS, active_checks, catalog, completeness, prefetches, unmet

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "no_linkcheck")]


def choose(*keys):
    settings = NotificationSettings.load()
    settings.recommended_checks = list(keys)
    settings.save()


def keys(checks):
    return [check.key for check in checks]


def edit_page(client, resource):
    return client.get(reverse("workspace:resource_edit", args=[resource.pk]))


@pytest.fixture
def position(db):
    return ContributionPosition.objects.create(name="Principal investigator", weight=900)


@pytest.fixture
def curator_client(client, curator):
    client.force_login(curator)
    return client


# The catalog


def test_the_catalog_holds_every_optional_field_and_the_creator_checks_in_page_order():
    catalog_keys = keys(catalog())

    assert set(DEFAULT_CHECKS) < set(catalog_keys)
    assert {"website", "preregistration", "creators", "creators_details"} < set(catalog_keys)
    assert not {"title_en", "publisher", "organizational_unit", "language"} & set(catalog_keys)  # required
    assert not {"slug", "curators", "is_public"} & set(catalog_keys)  # not the curators' to edit
    assert catalog_keys.index("website") < catalog_keys.index("creators") < catalog_keys.index("abstract_en")


def test_the_default_is_the_former_list(db):
    assert keys(active_checks()) == list(DEFAULT_CHECKS)


def test_active_checks_follow_the_page_order_and_skip_unknown_keys(db):
    choose("keywords", "gone_field", "website")

    assert keys(active_checks()) == ["website", "keywords"]


# Checking


def test_simple_checks_read_the_stored_values(resource):
    checks = active_checks()
    assert completeness(resource, checks) == (0, 8)

    resource.abstract_en = "An abstract."
    resource.save()
    resource.cv_geographic_areas.create(country_code="DE", country_name="Germany")

    assert completeness(resource, checks) == (2, 8)


def test_creator_checks(resource, person, publisher, position):
    choose("creators", "creators_details")
    checks = active_checks()
    assert keys(unmet(resource, checks)) == ["creators"]  # no creator: none lacks details

    row = CreatorPerson.objects.create(resource=resource, person=person)
    assert keys(unmet(resource, checks)) == ["creators_details"]

    row.person_organization, row.contribution_position = publisher, position
    row.save()
    assert unmet(resource, checks) == []


def test_lists_prefetch_what_the_checks_read(resource):
    choose("keywords", "abstract_en", "creators_details")

    assert prefetches(active_checks()) == ["keywords", "creatorperson_set"]


# The edit page


def test_the_edit_page_flags_and_counts_the_chosen_fields(curator_client, resource):
    choose("website", "abstract_en")
    resource.abstract_en = "An abstract."
    resource.save()

    response = edit_page(curator_client, resource)

    html = response.content.decode()
    assert html.count("data-recommended") == 2
    assert "Project website is not set yet." in html
    assert "Keywords is not set yet." not in html  # no longer recommended
    assert response.context["completeness"] == {"base": 0, "value": 1, "max": 2}


def test_creator_checks_are_open_items_of_the_creators_section(curator_client, resource, person, publisher, position):
    choose("creators", "creators_details", "abstract_en")
    CreatorPerson.objects.create(resource=resource, person=person, contribution_position=position)

    response = edit_page(curator_client, resource)

    creators = next(section for section in response.context["sections"] if section.id == "creators")
    assert [notice.message for notice in creators.notices] == [
        "Not every creator has an affiliation and a position yet."
    ]
    # creators met; creators_details and abstract_en not: the script adds filled fields to the base.
    assert response.context["completeness"] == {"base": 1, "value": 1, "max": 3}
    assert 'data-progress-base="1"' in response.content.decode()


def test_no_creator_is_pointed_out_once(curator_client, resource):
    choose("creators")

    response = edit_page(curator_client, resource)

    creators = next(section for section in response.context["sections"] if section.id == "creators")
    assert [notice.message for notice in creators.notices] == ["A DOI needs at least one creator."]
    assert response.context["completeness"] == {"base": 0, "value": 0, "max": 1}


def test_without_recommended_fields_there_is_no_completeness(curator_client, resource):
    choose()

    edit_html = edit_page(curator_client, resource).content.decode()
    home_html = curator_client.get(reverse("workspace:home")).content.decode()

    assert "data-recommended" not in edit_html
    assert "Completeness" not in edit_html
    assert "Completeness" not in home_html


def test_my_resources_counts_the_chosen_checks(curator_client, resource, person):
    choose("creators", "creators_details", "abstract_en")
    CreatorPerson.objects.create(resource=resource, person=person)

    response = curator_client.get(reverse("workspace:home"))

    assert response.context["rows"][0]["completeness"] == (1, 3)


# The settings


@pytest.fixture
def configurator(client, django_user_model):
    user = django_user_model.objects.create_user(email="steward@example.org", password="secret")
    user.is_staff = True
    user.save()
    user.user_permissions.add(Permission.objects.get(codename="configure_notifications"))
    client.force_login(user)
    return client


def settings_url():
    return reverse("admin:notifications_notificationsettings_change", args=[NotificationSettings.load().pk])


def test_the_settings_offer_the_checks_by_section(configurator):
    response = configurator.get(settings_url())

    field = response.context["adminform"].form["recommended_checks"]
    assert field.value() == list(DEFAULT_CHECKS)
    groups = [group for group, _options in field.field.choices]
    assert groups[:3] == ["Basics", "Creators", "Description"]
    assert "Every creator has an affiliation and a position" in response.content.decode()


def test_choosing_the_checks(configurator):
    response = configurator.post(
        settings_url(),
        {
            "recommended_checks": ["keywords", "creators", "website"],
            "active_kinds": ["resource_created"],
            "reminder_first_after_days": "14",
            "reminder_repeat_after_days": "30",
            "reminder_max_count": "3",
        },
    )

    assert response.status_code == 302
    assert NotificationSettings.load().recommended_checks == ["website", "creators", "keywords"]


def test_unknown_checks_are_pointed_out_and_dropped_on_save(configurator):
    choose("abstract_en", "gone_field")

    assert "no longer exist, dropped when you save: gone_field" in configurator.get(settings_url()).content.decode()
