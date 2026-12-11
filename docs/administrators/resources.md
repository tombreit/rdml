<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Research resources

For administrators: add, publish and link research resources. Maintain persons, organizations and vocabularies.

## Add a research resource

Needs the permission `research | research resource | Can add`.

1. Check that these exist in the backend, or add them:
   - the publisher (*Organization*)
   - the *Organizational unit*
   - the *Persons* of all creators
1. *My resources* › {guilabel}`New research resource`.
1. Fill in:
   - *Title*
   - *Short identifier*: part of the landing page address. Empty: a random one. Choose with care, it should not change.
   - *Publisher*, *Organizational unit*
   - *Curators*: as in [Onboard a curator](people.md#onboard-a-curator)
1. {guilabel}`Create`.
1. The edit page opens. Add more, or leave it to the curators.

RDML emails the curators and the data steward. The research resource is not public.

:::{figure} /_static/rdml-workspace-new.png
:alt: The page New research resource: title, short identifier, publisher, organizational unit, and the curators field offering to add an email address from the institute directory

*New research resource*: a curator who has never logged in is added with their institute email address.
:::

## Publish a research resource

Before you publish:

- Check the record. The edit page shows warnings and open items.
- The creators know that their names and email addresses become public. See [What becomes public](../concepts/dois.md#what-becomes-public).

Publish:

1. {menuselection}`Backend --> Research resources` › the resource.
1. Section *WORKFLOW* › check *Is public*.
1. {guilabel}`Save`.

Then:

- The landing page is listed in the public frontend: {{ '[{0}/resource/]({0}/resource/)'.format(base_url) }}
- RDML emails the curators (*Now public*).

Unpublish: uncheck *Is public*. Not possible while the DOI is *registered* or *findable*: the DOI points to the landing page.

## Related resources

A research resource can link to other research resources, e.g. a dataset that belongs to a project.

1. {menuselection}`Backend --> Research resources` › the resource.
1. Section *Related resources* › add a row: the other resource and the relation type (DataCite relation types: *IsPartOf*, *HasPart*, *Cites*, *IsCitedBy*, *IsSupplementTo*, *IsSupplementedBy*).
1. {guilabel}`Save`.

Curators cannot edit related resources.

## Persons, organizations and vocabularies

Curators choose from these lists. They cannot add entries. Missing entries are your task.

| List | Where in the backend | Notes |
|---|---|---|
| Organizations | *Organization › Organizations* | Publisher and affiliations. Add the ROR ID: DataCite needs it. |
| Organizational units | *Organization › Organizational units* | Departments, research groups |
| Persons | *Organization › Persons* | Creators. Name, email, ORCID, GND ID, PuRe CoNE ID, organization. |
| Contribution positions | *Research › Contribution positions* | Position of a creator, e.g. principal investigator |
| Keywords | *Classification › Keywords* | Free keywords |
| Subject areas, countries and regions, modes of collection, time dimensions, sampling procedures, funding agencies, availability, file types | *Classification* | Controlled vocabularies |

Large vocabularies are imported from files by the operator: see [Import vocabularies](../operators/operations.md#import-vocabularies).

:::{note}
A person's email address is public on the landing page of every public resource they created.
:::

## History and audit log

- Each research resource: *History of changes* in *My resources*, or {guilabel}`History` in the backend.
- Everything: {menuselection}`Backend --> Auditlog --> Log entries`. Needs `auditlog | log entry | Can view`.
- Only superusers delete research resources: {menuselection}`Backend --> Research resources` › the resource › {guilabel}`Delete`.
- A research resource with a *registered* or *findable* DOI cannot be deleted: the DOI must keep leading to its landing page. The delete page then lists the DOI as protected.
- A *draft* DOI does not block the delete. The draft stays at DataCite: delete it there, if needed.
