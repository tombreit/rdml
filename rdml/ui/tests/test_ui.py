# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The UI components. The tests use RDML models as examples; ``rdml.ui`` itself knows none."""

import ast
import json
import uuid
from pathlib import Path

import pytest
from django import forms
from django.apps import apps
from django.template.loader import render_to_string
from django.test import RequestFactory

from rdml.classification.models import CVGeographicArea
from rdml.doimanager.models import DataCiteResource
from rdml.research.models import CreatorPerson, ResearchResource
from rdml.ui.forms import EditForm, edit_inlineformset_factory
from rdml.ui.lookups import lookup_response
from rdml.ui.sections import (
    OPEN,
    WARNING,
    InlineSection,
    Marker,
    Notice,
    ReadOnlyField,
    Section,
    bind_sections,
    parse_open_ids,
)
from rdml.ui.widgets import LookupSelectMultiple

UI_DIR = Path(__file__).resolve().parent.parent


class TitleForm(EditForm):
    class Meta:
        model = ResearchResource
        fields = ["title_en", "abstract_en", "date_start", "date_completed"]


class AreaForm(EditForm):
    class Meta:
        model = ResearchResource
        fields = ["cv_geographic_areas"]
        widgets = {"cv_geographic_areas": LookupSelectMultiple}


CreatorFormSet = edit_inlineformset_factory(ResearchResource, CreatorPerson, fields=["person"])


def form_data(instance, form_class, **changes):
    """POST data of an unchanged form for ``instance``, plus ``changes``."""
    form = form_class(instance=instance)
    data = {name: form[name].value() or "" for name in form.fields}
    return {**data, **changes}


# The import rule


def test_ui_imports_nothing_from_other_rdml_apps():
    for path in UI_DIR.rglob("*.py"):
        if "tests" in path.relative_to(UI_DIR).parts:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                modules = [node.module or ""]
            elif isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            else:
                continue
            for module in modules:
                assert not module.startswith("rdml"), f"{path.name} imports {module}"


def test_ui_has_no_models_and_no_urls():
    assert list(apps.get_app_config("ui").get_models()) == []
    assert not (UI_DIR / "models.py").exists()
    assert not (UI_DIR / "urls.py").exists()
    assert not (UI_DIR / "views.py").exists()


# Forms


@pytest.mark.django_db
def test_edit_forms_use_the_ui_field_template_other_forms_not(resource):
    html = TitleForm(instance=resource)["title_en"].as_field_group()
    assert 'class="ui-field' in html
    assert 'class="form-control"' in html

    class PlainForm(forms.ModelForm):
        class Meta:
            model = ResearchResource
            fields = ["title_en"]

    assert "ui-field" not in PlainForm(instance=resource)["title_en"].as_field_group()


@pytest.mark.django_db
def test_invalid_fields_get_bootstrap_invalid_class(resource):
    form = TitleForm(form_data(resource, TitleForm, title_en=""), instance=resource)

    assert not form.is_valid()
    assert "is-invalid" in str(form["title_en"])
    assert 'aria-invalid="true"' in str(form["title_en"])
    # Bootstrap's feedback, under the id the widget's aria-describedby names.
    assert 'aria-describedby="id_title_en_error"' in str(form["title_en"])
    assert '<div class="invalid-feedback d-block" id="id_title_en_error">' in form["title_en"].as_field_group()


@pytest.mark.django_db
def test_model_error_on_a_field_outside_the_form_becomes_a_non_field_error(resource):
    """Pitfall 1: Resource.clean() checks is_public, which the form lacks."""
    DataCiteResource.objects.filter(resource=resource).update(doi="10.12345/abc", state="findable")
    resource.refresh_from_db()

    class PlainForm(forms.ModelForm):
        class Meta:
            model = ResearchResource
            fields = TitleForm.Meta.fields

    with pytest.raises(ValueError, match="has no field named 'is_public'"):
        PlainForm(form_data(resource, TitleForm), instance=resource).is_valid()

    form = TitleForm(form_data(resource, TitleForm), instance=resource)
    assert not form.is_valid()
    (message,) = form.excluded_field_errors["is_public"]
    assert "must stay public" in message
    assert form.non_field_errors() == [message]


@pytest.mark.django_db
def test_lookup_widget_renders_only_selected_options_and_survives_tampered_ids(resource):
    selected = CVGeographicArea.objects.create(country_code="DE", country_name="Germany")
    CVGeographicArea.objects.create(country_code="FR", country_name="France")

    form = AreaForm({"cv_geographic_areas": [str(selected.pk), "not-a-uuid"]}, instance=resource)
    html = str(form["cv_geographic_areas"])

    assert "Germany" in html
    assert "France" not in html
    assert not form.is_valid()
    assert "cv_geographic_areas" in form.errors


@pytest.mark.django_db
def test_lookup_urls_reach_the_widget(resource):
    form = AreaForm(instance=resource, lookup_urls={"cv_geographic_areas": "/lookup/areas/"})

    assert 'data-lookup-url="/lookup/areas/"' in str(form["cv_geographic_areas"])


# Sections


SECTIONS = [
    Section("basics", "Basics", fields=("title_en", ("date_start", "date_completed"), "is_public")),
    Section("description", "Description", fields=("abstract_en",)),
    InlineSection("creators", "Creators", fields=("person",), row_title="person"),
]
RECOMMENDED = ("date_start", "abstract_en", "is_public")  # is_public: no form field, ignored


def bind(resource, data=None, **kwargs):
    form = TitleForm(data, instance=resource)
    formset = CreatorFormSet(data, instance=resource, prefix="creators")
    if data:
        form.is_valid()
        formset.is_valid()
    return bind_sections(
        SECTIONS,
        form=form,
        formsets={"creators": formset},
        readonly_values={"is_public": ReadOnlyField("Visibility", "Not public")},
        **{"recommended": RECOMMENDED, **kwargs},
    )


def management(prefix, total, initial=0):
    return {f"{prefix}-TOTAL_FORMS": str(total), f"{prefix}-INITIAL_FORMS": str(initial)}


@pytest.mark.django_db
def test_rows_hold_form_fields_and_read_only_values(resource):
    basics, _description, _creators = bind(resource)

    assert [[item.name for item in row] for row in basics.rows[:2]] == [["title_en"], ["date_start", "date_completed"]]
    (visibility,) = basics.rows[2]
    assert visibility.is_readonly
    assert visibility.value == "Not public"
    html = render_to_string("ui/readonly_field.html", {"field": visibility})
    assert '<div class="form-control-plaintext ui-field__value">Not public</div>' in html


@pytest.mark.django_db
def test_empty_recommended_fields_are_open_items(resource):
    sections = bind(resource)
    basics, description, _creators = sections

    assert basics.notices == [Notice(OPEN, "Date start is not set yet.", "date_start")]
    assert description.notices == [Notice(OPEN, "Abstract (EN) is not set yet.", "abstract_en")]
    assert (sections.recommended_total, sections.recommended_filled) == (2, 0)
    assert basics.state == "open"


@pytest.mark.django_db
def test_notices_go_to_the_section_of_their_target(resource):
    notices = [
        Notice(WARNING, "Needs a publisher ROR ID.", "title_en"),
        Notice(WARNING, "At least one creator.", "creators"),
        Notice(WARNING, "Somewhere else.", "unknown"),
    ]
    sections = bind(resource, notices=notices)
    basics, _description, creators = sections

    assert basics.warning_count == 1
    assert basics.notices[0].level == WARNING, "warnings come first"
    assert creators.warning_count == 1
    assert sections.page_notices == [notices[2]]


@pytest.mark.django_db
def test_markers_reach_form_fields_inline_fields_and_read_only_values(resource, person):
    CreatorPerson.objects.create(resource=resource, person=person)
    public = Marker("public", "Public", "Shown on the public landing page", icon="globe")
    basics, _description, creators = bind(
        resource, markers={"title_en": [public], "is_public": [public], "creators.person": [public]}
    )

    assert "ui-marker--public" in basics.rows[0][0].as_field_group()
    assert basics.rows[2][0].markers == [public]
    (row,) = creators.forms
    assert row.title == "Example, Ada"
    assert "ui-marker--public" in row.rows[0][0].as_field_group()
    assert "ui-marker--public" in creators.empty_form.rows[0][0].as_field_group()


@pytest.mark.django_db
def test_sections_with_errors_open_and_count_fields_with_errors(resource):
    data = {**form_data(resource, TitleForm, title_en="", date_start="2020-01-01", date_completed="2019-01-01")}
    data.update(management("creators", 0))
    basics, description, _creators = bind(resource, data, open_ids=["description"])

    assert basics.error_count == 3  # title_en, date_start, date_completed
    assert basics.is_open
    assert description.is_open
    assert basics.state == "error"


@pytest.mark.django_db
def test_inline_error_count_ignores_deleted_rows(resource):
    data = {
        **form_data(resource, TitleForm),
        **management("creators", 2),
        "creators-0-person": str(uuid.uuid4()),  # no such person
        "creators-1-person": str(uuid.uuid4()),
        "creators-1-DELETE": "on",
    }
    _basics, _description, creators = bind(resource, data)

    assert creators.error_count == 1
    assert creators.is_open


@pytest.mark.django_db
def test_errors_of_read_only_values_show_there_not_on_top(resource):
    DataCiteResource.objects.filter(resource=resource).update(doi="10.12345/abc", state="findable")
    resource.refresh_from_db()
    data = {**form_data(resource, TitleForm), **management("creators", 0)}

    form = TitleForm(data, instance=resource)
    form.is_valid()
    sections = bind_sections(
        SECTIONS,
        form=form,
        formsets={"creators": CreatorFormSet(data, instance=resource, prefix="creators")},
        readonly_values={"is_public": ReadOnlyField("Visibility", "Not public")},
    )
    form_without_visibility = TitleForm(data, instance=resource)
    form_without_visibility.is_valid()
    sections_without = bind_sections([Section("basics", "Basics", fields=("title_en",))], form=form_without_visibility)

    basics = sections.sections[0]
    assert "must stay public" in basics.rows[2][0].errors[0]
    assert basics.error_count == 1
    assert sections.page_errors == []
    assert "must stay public" in sections_without.page_errors[0]


def test_parse_open_ids_keeps_known_ids_in_page_order():
    assert parse_open_ids("creators,bogus,basics,basics", SECTIONS) == ["basics", "creators"]
    assert parse_open_ids("", SECTIONS) == []
    assert parse_open_ids(None, SECTIONS) == []


# Lookups


@pytest.mark.django_db
def test_lookup_response_pages_and_returns_only_id_and_text():
    for number in range(25):
        CVGeographicArea.objects.create(country_code="DE", country_name=f"Germany {number:02}")
    CVGeographicArea.objects.create(country_code="FR", country_name="France")
    queryset = CVGeographicArea.objects.all()

    def get(**params):
        request = RequestFactory().get("/", params)
        return json.loads(lookup_response(request, queryset, ["country_name", "country_code"]).content)

    first = get(q="germ")
    assert len(first["results"]) == 20
    assert first["more"] is True
    assert set(first["results"][0]) == {"id", "text"}
    second = get(q="germ", page=2)
    assert len(second["results"]) == 5
    assert second["more"] is False
    assert {r["id"] for r in first["results"]}.isdisjoint(r["id"] for r in second["results"])

    assert get(q="germany 07")["results"][0]["text"] == "DE (Germany 07)"
    assert get(q="fr de")["results"] == []  # all terms must match
    assert len(get(q="x" * 500)["results"]) == 0
    # Terms beyond the fifth are ignored: the five first ones match France.
    assert get(q="fr fr fr fr fr nomatch")["results"][0]["text"] == "FR (France)"


@pytest.mark.django_db
def test_section_and_toc_templates_render(resource, person):
    CreatorPerson.objects.create(resource=resource, person=person)
    sections = bind(resource, open_ids=["basics"])

    html = "".join(render_to_string("ui/section.html", {"section": section}) for section in sections)
    toc = render_to_string("ui/toc.html", {"sections": sections})

    assert '<details class="ui-section" id="basics" data-section data-state="open" open>' in html
    assert '<details class="ui-section" id="description"' in html
    assert 'name="creators-TOTAL_FORMS"' in html
    assert "<template data-inline-template>" in html
    assert 'name="creators-__prefix__-person"' in html
    assert "Example, Ada" in html
    assert "Abstract (EN) is not set yet." in html
    assert "data-recommended" in html
    assert 'href="#creators"' in toc
    assert toc.count("data-badges-for") == 3


@pytest.mark.django_db
def test_stored_rows_start_collapsed_new_and_invalid_rows_open(resource, person):
    creator = CreatorPerson.objects.create(resource=resource, person=person)
    _basics, _description, creators = bind(resource)

    (row,) = creators.forms
    assert (row.title, row.is_open, row.error_count) == ("Example, Ada", False, 0)
    assert (creators.empty_form.title, creators.empty_form.is_open) == ("New entry", True)

    data = {
        **form_data(resource, TitleForm),
        **management("creators", 1, initial=1),
        "creators-0-id": str(creator.pk),
        "creators-0-resource": str(resource.pk),
        "creators-0-person": "",
    }
    _basics, _description, creators = bind(resource, data)
    (row,) = creators.forms
    assert (row.is_open, row.error_count) == (True, 1)


@pytest.mark.django_db
@pytest.mark.usefixtures("plain_static_storage")
def test_markers_show_an_image_or_an_icon(resource):
    doi = Marker("doi", "DOI", "Sent to DataCite", image="img/doi-logo.svg")
    public = Marker("public", "Public", "Shown publicly", icon="globe")
    basics, _description, _creators = bind(resource, markers={"title_en": [public, doi]})

    html = basics.rows[0][0].as_field_group()

    assert '<img class="ui-marker__image" src="/static/img/doi-logo.svg" alt="">' in html
    assert '<i class="fa-solid fa-globe" aria-hidden="true"></i>' in html
