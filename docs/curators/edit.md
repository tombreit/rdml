<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Edit a research resource

For curators: how the edit page works, what the labels and markers mean, and what becomes public.

:::{figure} /_static/rdml-workspace-edit.png
:alt: The edit page of a research resource: the Basics section open, the other sections closed, status and the list of sections on the right

The edit page: *Basics* open; *Status* and the list of sections on the right.
:::

## Open and save

1. *My resources* › click the title of a research resource.
1. Click a section title to open or close the section.
1. Change what you need.
1. Click {guilabel}`Save changes`. The button is active once you change something.

{guilabel}`Save changes` saves the whole page. Nothing is required: fill in what you know, save, and continue later. Unsaved changes are lost when you leave the page.

## Sections

The page is one record in sections. Each section says at the top what belongs there and who sees it.

| Section | What belongs there | Public |
|---|---|---|
| *Basics* | Titles, years, publisher, organizational unit, language, project website | partly |
| *Creators* | The people who created the data, with their position | yes |
| *Description* | Abstracts, subject areas, keywords | partly |
| *Methods* | Time dimension, data collection, population, sample, mode of collection | no |
| *Geographic coverage* | Countries and regions | no |
| *Data files* | One entry per data file in the archive | no |
| *Legal and ethics* | Data protection, sensitive information, ethics approval, funding, preregistration | no |
| *Archiving and access* | Availability, embargo, license, publications, study documentation | no |
| *Publication and DOI* | Resource type. Read-only: visibility, landing page, short identifier, DOI | partly |
| *Curators* | Who edits this record: read-only | no |

"Public" means: on the {term}`landing page`, once the resource is published. Colleagues who are logged in see more fields on the landing page.

## Labels next to a field

| Label | Meaning |
|---|---|
| *Public* or *Public once published* | Shown on the public landing page. |
| *DOI* | Sent to DataCite with the DOI. DataCite metadata is public worldwide. |
| no label | Only colleagues who are logged in see it. |

:::{important}
The landing page shows each creator with name, **email address**, ORCID and GND ID. DataCite metadata cannot be deleted. Read [What becomes public](../concepts/dois.md#what-becomes-public).
:::

## Markers next to a section title

| Marker | Meaning | What to do |
|---|---|---|
| red | Errors from the last save | Fix them, then save again. |
| *warning* | Something a DOI needs is missing | Fill it in. Without it, the administrators cannot register the DOI. |
| *open* | A {term}`recommended field` is empty, or something only the administrators can add (e.g. a ROR ID) | Fill it in when you can. If only the administrators can add it, ask them. |

The list of sections on the right shows the same for all sections at once: you see what is left to do without opening each section. On small screens the list is behind {guilabel}`Sections`.

- filled dot: nothing left to do
- half-filled dot: open items or warnings
- red dot: errors

The two small buttons above the list open or close all sections.

:::{figure} /_static/rdml-workspace-open-items.png
:alt: Creators and Description open; Description lists two open items; the list of sections shows half-filled dots and one warning

Open items in *Description*. The list of sections shows open items and a warning (*Publication and DOI*).
:::

## Status

The *Status* box on the right shows:

- *Visibility*: public or not. Links to the public landing page once the resource is published.
- *Completeness*: how many recommended fields are filled in. The reminders stop when all are filled in.
- {guilabel}`History of changes`: every saved change. Use it to see who changed a field, or to find an old value.

## Creators and data files

- One entry per person or file. Each entry is collapsed under its name: click to open.
- {guilabel}`Add creator` or {guilabel}`Add data file` adds an entry.
- To delete an entry: tick {guilabel}`Remove`, then save.
- A DOI needs at least one creator.
- *Data files* is for research data only. List questionnaires and reports under *Archiving and access › Study documentation*.
- A person is missing from the list? Ask the administrators to add them. Persons are shared by all research resources, so only the administrators add them.

## Embargo

An embargo keeps the data closed for a time, e.g. until the first paper is published. Enter the last day in *Archiving and access › Embargo until*.

- 30 days before the end, you and the data steward get an email. Use the time to check *Availability* and *License*: they describe the access after the embargo.
- If the embargo ends after the DOI registration, its end date becomes the publication year of the DOI.

## Other rules

- Dates: YYYY-MM-DD, e.g. `2024-03-01`.
- Links (e.g. *Project website*) must work when you save. Research Data Management checks them again every day, and emails you if a link stops working.
- To send a colleague directly to a section, add its name to the address: `…/workspace/resource/<id>/#methods` opens *Methods*. `?open=methods,legal` opens several sections.

## History of changes

:::{figure} /_static/rdml-workspace-history.png
:alt: The history of changes of a research resource, newest first, each with date, person and the changed fields

*History of changes*: who changed what, and when. Newest first.
:::
