# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The screenshots of the docs and README.md: docs/_static/rdml-*.png.

``make screenshots`` runs this file: ``.venv/bin/pytest docs/screenshots.py``.
pytest collects it only when it is named, so the normal test run skips it.
Fictional data in a throwaway test database, pytest-django's live server,
Chromium via Playwright; nothing is sent to DataCite. Do not run it together
with ``pytest rdml``: rdml/conftest.py would be registered twice.
"""

import datetime
import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from auditlog.context import set_actor
from auditlog.models import LogEntry
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Max
from django.test import override_settings
from playwright.sync_api import sync_playwright

from rdml.classification.models import (
    CVArchivingAccessAvailability,
    CVClassificationKeyword,
    CVGeographicArea,
    CVModeOfCollection,
    CVResearchFundingAgency,
    CVSamplingProcedure,
    CVSubjectArea,
    CVTimeDimension,
    Filetype,
)
from rdml.doimanager import views as doimanager_views
from rdml.doimanager.models import DataCiteConfiguration, DataCiteResource
from rdml.notifications.models import Notification
from rdml.organization.models import Branding, Organization, OrganizationalUnit, Person
from rdml.research.models import ContributionPosition, CreatorPerson, FileInfo, ResearchResource

# Playwright's sync API keeps an asyncio event loop in this thread, and Django
# refuses database queries from such a thread unless told it is safe here.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

pytest_plugins = ["rdml.conftest"]
pytestmark = pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "without_ldap")

STATIC = Path(__file__).parent / "_static"
WIDTH = 1280
HEIGHT = 900  # One window full (whole_page=False)
SHORT = 600  # Whole pages: at least this high
BERLIN = ZoneInfo("Europe/Berlin")


def fixed_id(name):
    """The same primary key in every run: URLs and identifiers on the pages stay the same."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"https://acme.example/{name}")


def at(day, hour=10, minute=0):
    return datetime.datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=BERLIN)


@pytest.fixture(scope="session", autouse=True)
def plain_http():
    """The live server speaks plain HTTP. SecurityMiddleware reads the setting
    once, when the (session-scoped) live server starts."""
    with override_settings(SECURE_SSL_REDIRECT=False):
        yield


@pytest.fixture
def without_ldap(settings):
    """Users come from the database only: no directory."""
    settings.AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


class Camera:
    def __init__(self, browser, base_url, client):
        self.browser = browser
        self.base_url = base_url
        self.client = client

    def shoot(self, url, name, *, user=None, whole_page=True, act=None):
        """Save ``url`` as ``docs/_static/<name>.png``, as ``user`` (``None``: logged out).

        ``whole_page``: the window grows to the height of the page, so sticky
        parts stay where they are on screen; otherwise one window full.
        ``act(page)``: what a user does on the page before the screenshot.
        """
        context = self.browser.new_context(
            base_url=self.base_url,
            viewport={"width": WIDTH, "height": SHORT if whole_page else HEIGHT},
            locale="en-GB",
            color_scheme="light",
            reduced_motion="reduce",
        )
        try:
            if user:
                self.client.force_login(user)
                cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].value
                context.add_cookies([{"name": settings.SESSION_COOKIE_NAME, "value": cookie, "url": self.base_url}])
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "response",
                lambda response: response.status >= 400 and "/static/" in response.url and errors.append(response.url),
            )

            response = page.goto(url, wait_until="networkidle")
            assert response.ok, f"{url}: {response.status}"
            page.evaluate("document.fonts.ready.then(() => true)")
            while (
                whole_page
                and (height := page.evaluate("document.documentElement.scrollHeight")) != page.viewport_size["height"]
            ):
                page.set_viewport_size({"width": WIDTH, "height": height})
            if act:
                act(page)
            page.screenshot(path=STATIC / f"{name}.png", animations="disabled")
            assert not errors, errors
        finally:
            context.close()


@pytest.fixture
def camera(browser, live_server, client):
    return Camera(browser, live_server.url, client)


@pytest.fixture
def acme(transactional_db):
    return seed()


@contextmanager
def as_of(actor, when):
    """Changes made inside: by ``actor``, at ``when``.

    The clock stands still (``created``, ``updated``); the audit log entries
    get ``when``, a second apart in the order they were written.
    """
    last = LogEntry.objects.aggregate(last=Max("pk"))["last"] or 0
    with set_actor(actor), mock.patch("django.utils.timezone.now", return_value=when):
        yield
    for offset, pk in enumerate(LogEntry.objects.filter(pk__gt=last).order_by("pk").values_list("pk", flat=True)):
        LogEntry.objects.filter(pk=pk).update(timestamp=when + datetime.timedelta(seconds=offset))


def seed():
    """ACME: an invented institute with five research resources. Every name is made up."""
    Branding.objects.create(
        organization_name="ACME Institute",
        organization_abbr="ACME",
        organization_affiliation="ACME Society",
    )
    # PROD: no TEST-instance banner. Nothing calls DataCite: see test_doi_manager.
    DataCiteConfiguration.objects.create(
        datacite_instance=DataCiteConfiguration.DataCiteInstance.PRODUCTION,
        doi_prefix="10.5072",  # DataCite's prefix for examples and tests
        repo_id="ACME.RDML",
        backend_password="not-used",
    )

    acme = Organization.objects.create(
        name="ACME Institute for Social Research",
        slug="acme",
        abbr="ACME",
        url="https://acme.example",
        ror_id="https://ror.org/0acme0000",  # Wrong checksum: no real organization's ROR ID.
    )
    sociology = OrganizationalUnit.objects.create(name="Department of Comparative Sociology", slug="sociology")
    mobility = OrganizationalUnit.objects.create(name="Research Group Mobility and Wellbeing", slug="mobility")
    opinion = OrganizationalUnit.objects.create(name="Department of Public Opinion Research", slug="opinion")

    pi = ContributionPosition.objects.create(name="Principal investigator", weight=900)
    researcher = ContributionPosition.objects.create(name="Researcher", weight=500)
    assistant = ContributionPosition.objects.create(name="Research assistant", weight=300)

    def person(first, last, **kwargs):
        slug = f"{last}-{first}".lower().replace("á", "a")
        email = f"{first[0]}.{last}@acme.example".lower().replace("á", "a")
        return Person.objects.create(
            first_name=first, last_name=last, name_slug=slug, email=email, organization=acme, **kwargs
        )

    okafor = person("Mira", "Okafor")
    # ORCID's documented example iD of a fictitious person.
    lindqvist = person("Jonas", "Lindqvist", orcid_id="https://orcid.org/0000-0002-1825-0097")
    raman = person("Priya", "Raman")
    ferreira = person("Tomás", "Ferreira")
    hofbauer = person("Lena", "Hofbauer")
    mensah = person("Kwame", "Mensah")

    def creator(resource, person, position, organization=acme):
        return CreatorPerson.objects.create(
            id=fixed_id(f"{resource.slug}/{person.name_slug}"),
            resource=resource,
            person=person,
            person_organization=organization,
            contribution_position=position,
        )

    users = get_user_model().objects
    mira = users.create_user(email="m.okafor@acme.example", password="not-used")  # a curator: not staff
    mira.first_name, mira.last_name = "Mira", "Okafor"
    mira.save()
    robin = users.create_superuser(email="r.keller@acme.example", password="not-used")
    robin.first_name, robin.last_name = "Robin", "Keller"
    robin.save()

    sociology_area = CVSubjectArea.objects.create(name_en="Sociology", name_de="Soziologie", code="1.2", slug="soc")
    keyword = {
        name: CVClassificationKeyword.objects.create(name_en=name, slug=name.replace(" ", "-"))
        for name in (
            "social trust",
            "civic participation",
            "neighbourhoods",
            "panel study",
            "commuting",
            "wellbeing",
            "climate policy",
            "public opinion",
            "youth employment",
        )
    }
    panel = CVTimeDimension.objects.create(code="1.1", name_en="Longitudinal: Panel", slug="panel")
    cross_section = CVTimeDimension.objects.create(code="2", name_en="Cross-section", slug="cross-section")
    stratified = CVSamplingProcedure.objects.create(code="1.2", name_en="Probability: Stratified", slug="stratified")
    capi = CVModeOfCollection.objects.create(
        code="1.1.2", name_en="Interview: Face-to-face interview: Computer-assisted (CAPI/CAMI)", slug="capi"
    )
    cawi = CVModeOfCollection.objects.create(
        code="3.1.2", name_en="Self-administered questionnaire: Web-based (CAWI)", slug="cawi"
    )
    germany = CVGeographicArea.objects.create(country_code="DE", country_name="Germany")
    CVGeographicArea.objects.create(country_code="AT", country_name="Austria")
    netherlands = CVGeographicArea.objects.create(country_code="NL", country_name="Netherlands")
    foundation = CVResearchFundingAgency.objects.create(name_en="ACME Research Foundation", slug="arf")
    on_request = CVArchivingAccessAvailability.objects.create(
        name_en="Restricted access (on request)", slug="on-request"
    )
    stata = Filetype.objects.create(extension=".dta", software="Stata")
    csv = Filetype.objects.create(extension=".csv")

    common = {"publisher": acme, "language": "en", "datacite_resource_type_general": "Dataset"}

    # The civic panel: nearly complete, findable DOI, a history of changes.
    with as_of(robin, at("2026-02-02", 9, 40)):
        civic = ResearchResource.objects.create(
            id=fixed_id("civic"),
            slug="civic-trust-panel",
            title_en="Neighbourhood Trust and Civic Participation Panel 2019–2023",
            title_de="Nachbarschaftliches Vertrauen und zivilgesellschaftliche Beteiligung: Panel 2019–2023",
            organizational_unit=sociology,
            website="https://civic-trust.acme.example",
            date_start=datetime.date(2019, 1, 1),
            date_completed=datetime.date(2023, 12, 31),
            datacite_resource_type="Survey data",
            **common,
        )
        civic.curators.set([mira, robin])
    with as_of(mira, at("2026-02-09", 14, 5)):
        creator(civic, okafor, pi)
        creator(civic, lindqvist, researcher)
        creator(civic, raman, assistant)
    with as_of(mira, at("2026-02-16", 11, 20)):
        civic.abstract_en = (
            "How does trust among neighbours relate to taking part in local civic life? This panel followed "
            "4,200 residents of 40 urban neighbourhoods in five annual waves, from 2019 to 2023. It measures "
            "generalised and neighbourhood trust, contacts with neighbours, volunteering, attendance at local "
            "meetings and voting in municipal elections, together with residential moves and changes in the "
            "neighbourhoods. The data allow within-person analyses of how trust and participation change over time."
        )
        civic.abstract_de = (
            "Wie hängt das Vertrauen unter Nachbarn mit der Beteiligung am lokalen Gemeinwesen zusammen? Das Panel "
            "begleitete 4.200 Bewohnerinnen und Bewohner aus 40 städtischen Nachbarschaften in fünf jährlichen Wellen."
        )
        civic.save()
        civic.cv_subject_areas.set([sociology_area])
        civic.keywords.set([keyword[name] for name in ("social trust", "civic participation", "neighbourhoods")])
    with as_of(mira, at("2026-02-23", 16, 45)):
        civic.cv_time_dimension.set([panel])
        civic.cv_sampling_procedure.set([stratified])
        civic.cv_mode_of_collection.set([capi, cawi])
        civic.time_dimension_specified = "Five annual waves, 2019 to 2023; refreshment sample in wave 3."
        civic.population_universe = "Residents aged 18 and over of 40 urban neighbourhoods"
        civic.sampling_procedure_specified = "Neighbourhoods stratified by population density and housing type."
        civic.sample_size = 4200
        civic.data_collection_start_at = datetime.date(2019, 3, 1)
        civic.data_collection_end_at = datetime.date(2023, 5, 1)
        civic.data_protection_concept = (
            "Informed consent of all respondents; data pseudonymised before analysis, contact data kept separately."
        )
        civic.ethical_approval = "ACME Ethics Committee, 2018-07"
        civic.research_funding_grant_id = "ARF-2018-114"
        civic.archiving_access_availability = on_request
        civic.archiving_access_license = "CC_BY_NC"
        civic.save()
        civic.research_funding_agency.set([foundation])
    with as_of(mira, at("2026-03-02", 10, 15)):
        FileInfo.objects.create(
            id=fixed_id("civic-trust-panel/w1-w5"),
            resource=civic,
            filename="civic_trust_panel_w1-w5_v2.dta",
            filetype=stata,
            filesize=48.6,
            description="All five waves in long format, one row per respondent and wave.",
            internal_version_date=datetime.date(2024, 2, 1),
            number_of_variables=412,
            number_of_cases=17350,
            id_variable="pid",
            weighting_variable="w_design",
        )
        FileInfo.objects.create(
            id=fixed_id("civic-trust-panel/neighbourhoods"),
            resource=civic,
            filename="civic_trust_neighbourhoods_v1.csv",
            filetype=csv,
            filesize=0.2,
            description="Characteristics of the 40 neighbourhoods, linkable via the neighbourhood code.",
            internal_version_date=datetime.date(2023, 11, 15),
            number_of_variables=26,
            number_of_cases=40,
        )
    with as_of(mira, at("2026-03-09", 9, 5)):
        civic.data_collection_end_at = datetime.date(2023, 6, 1)
        civic.save()
    with as_of(robin, at("2026-03-16", 15, 30)):
        civic.is_public = True
        civic.save()
    DataCiteResource.objects.create(
        resource=civic,
        doi="10.5072/acme-civic-2023",
        state=DataCiteResource.State.FINDABLE,
        publication_year=2024,
        citation_snippet=(
            "Okafor, M., Lindqvist, J., &amp; Raman, P. (2024). <i>Neighbourhood Trust and Civic Participation "
            "Panel 2019–2023</i> (Version 2) [Data set]. ACME Institute for Social Research. "
            "https://doi.org/10.5072/acme-civic-2023"
        ),
    )

    with as_of(robin, at("2026-01-12", 13, 0)):
        commute = ResearchResource.objects.create(
            id=fixed_id("commute"),
            slug="commute-diary",
            title_en="Commuting Patterns and Wellbeing: A Diary Study",
            organizational_unit=mobility,
            is_public=True,
            date_start=datetime.date(2022, 4, 1),
            date_completed=datetime.date(2024, 9, 30),
            datacite_resource_type="Diary data",
            abstract_en=(
                "Daily diaries of 380 commuters over four weeks: travel mode, duration and delays of each trip, "
                "and mood, stress and sleep on the same day."
            ),
            **common,
        )
        commute.curators.set([robin])
        commute.keywords.set([keyword["commuting"], keyword["wellbeing"]])
        commute.cv_subject_areas.set([sociology_area])
        commute.cv_geographic_areas.set([germany])
        creator(commute, hofbauer, pi)
        creator(commute, mensah, researcher)
    DataCiteResource.objects.create(
        resource=commute, doi="10.5072/acme-commute-diary", state=DataCiteResource.State.REGISTERED
    )

    with as_of(robin, at("2026-03-04", 8, 50)):
        climate = ResearchResource.objects.create(
            id=fixed_id("climate"),
            slug="climate-policy-survey-2024",
            title_en="Attitudes towards Climate Policy in European Cities (Survey 2024)",
            organizational_unit=opinion,
            is_public=True,
            date_start=datetime.date(2024, 1, 1),
            datacite_resource_type="Survey data",
            abstract_en=(
                "A web survey of 6,000 residents of twelve European cities on support for local climate "
                "policies, such as low-traffic zones, building retrofits and congestion charges."
            ),
            **common,
        )
        climate.curators.set([robin])
        climate.keywords.set([keyword["climate policy"], keyword["public opinion"]])
        climate.cv_time_dimension.set([cross_section])
        climate.cv_mode_of_collection.set([cawi])
        climate.cv_geographic_areas.set([germany, netherlands])
        creator(climate, ferreira, pi)
        creator(climate, raman, researcher)
    DataCiteResource.objects.create(
        resource=climate, doi="10.5072/acme-climate-2024", state=DataCiteResource.State.DRAFT
    )

    with as_of(robin, at("2026-03-18", 11, 10)):
        youth = ResearchResource.objects.create(
            id=fixed_id("youth"),
            slug="youth-transitions-interviews",
            title_en="Youth Employment Transitions: Qualitative Interviews",
            organizational_unit=sociology,
            date_start=datetime.date(2025, 2, 1),
            datacite_resource_type="Interview transcripts",
            **common,
        )
        youth.curators.set([mira])
        youth.keywords.set([keyword["youth employment"]])
        creator(youth, lindqvist, pi)
    DataCiteResource.objects.create(resource=youth)

    # Not public yet, with gaps on purpose: no resource type (a warning), no
    # subject area, keywords or geographic areas (open items).
    with as_of(robin, at("2026-03-20", 14, 0)):
        media = ResearchResource.objects.create(
            id=fixed_id("media"),
            slug="older-adults-media-pilot",
            title_en="Digital Media Use among Older Adults: Pilot Survey",
            organizational_unit=opinion,
            date_start=datetime.date(2025, 9, 1),
            abstract_en="A pilot survey on smartphone, messenger and news use among people aged 65 and over.",
            **common,
        )
        media.curators.set([mira])
        creator(media, mensah, pi, organization=None)
        creator(media, hofbauer, researcher, organization=None)
    DataCiteResource.objects.create(resource=media)

    # Mira's notifications, as the events would have created them: the DOI of
    # her panel, her two newer resources (the older one dismissed).
    def notification(kind, resource, when, *, read=False, **context):
        context = {"title": resource.title_en, "slug": resource.slug, "actor": "Robin Keller", **context}
        with as_of(robin, when):
            Notification.objects.create(
                kind=kind,
                resource=resource,
                recipient_user=mira,
                recipient_email=mira.email,
                key=f"{resource.pk}:{kind}",
                context=context,
                read_at=when if read else None,
            )

    doi = "10.5072/acme-civic-2023"
    state = {"doi": doi, "state": "findable", "doi_url": f"https://doi.org/{doi}"}
    notification("doi_registered", civic, at("2026-03-16", 15, 35), **state)
    notification("curator_added", youth, at("2026-03-18", 11, 10), read=True)
    notification("curator_added", media, at("2026-03-20", 14, 0))

    return SimpleNamespace(
        mira=mira, robin=robin, civic=civic, commute=commute, climate=climate, youth=youth, media=media
    )


def test_public_listing(camera, acme):
    camera.shoot("/resource/", "rdml-public-listing")


def test_public_landing_page(camera, acme):
    camera.shoot(f"/resource/{acme.civic.slug}/", "rdml-public-detail")


def test_doi_manager(camera, acme, monkeypatch):
    def stored_state(client, datacite):
        """DataCite's answer, from what is stored: no network."""
        if not datacite.doi:
            return None, "unset"
        return {"doi": datacite.doi, "state": datacite.state}, datacite.state

    monkeypatch.setattr(doimanager_views, "_fetch_remote", stored_state)
    camera.shoot(f"/doimanager/datacite-metadata/{acme.commute.pk}/", "rdml-backend-doi", user=acme.robin)


def test_my_resources(camera, acme):
    camera.shoot("/workspace/", "rdml-workspace-home", user=acme.robin)


def test_my_resources_of_a_curator(camera, acme):
    """Notifications above the list."""
    camera.shoot("/workspace/", "rdml-workspace-notifications", user=acme.mira)


def test_edit_page(camera, acme):
    camera.shoot(f"/workspace/resource/{acme.civic.pk}/", "rdml-workspace-edit", user=acme.mira)


def test_edit_page_open_items(camera, acme):
    camera.shoot(
        f"/workspace/resource/{acme.media.pk}/?open=creators,description#creators",
        "rdml-workspace-open-items",
        user=acme.mira,
        whole_page=False,
    )


def test_history(camera, acme):
    """The newest changes: the whole page lists every field of the first version, too."""
    camera.shoot(
        f"/workspace/resource/{acme.civic.pk}/history/", "rdml-workspace-history", user=acme.mira, whole_page=False
    )


def test_new_resource(camera, acme):
    """An administrator adds a curator who has never logged in, by their address."""

    def fill_in(page):
        page.fill("#id_title_en", "Neighbourhood Ties Panel")
        page.fill("#id_slug", "neighbourhood-ties")
        for name, option in (("publisher", "ACME Institute"), ("organizational_unit", "Comparative Sociology")):
            page.locator(f"#id_{name}-ts-control").click()
            page.locator(f"#id_{name}-ts-dropdown .option:has-text('{option}')").click()
        curators = page.locator("#id_curators-ts-control")
        curators.click()
        curators.press_sequentially("okafor")
        page.locator("#id_curators-ts-dropdown .option:has-text('Mira Okafor')").click()
        curators.press_sequentially("j.fischer@acme.example")
        page.wait_for_selector("#id_curators-ts-dropdown .create")

    camera.shoot("/workspace/resource/new/", "rdml-workspace-new", user=acme.robin, act=fill_in)
