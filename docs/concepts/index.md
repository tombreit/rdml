<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# How RDML works

For everyone: what Research Data Management is, its parts and its roles. The guides build on this page.

Research Data Management Light (RDML) is a web application. It holds the metadata of research projects: who did the research, what it is about, when and how the data was collected, and under which conditions others may use it. The research data itself stays elsewhere, e.g. in an archive.

Why? Good metadata makes research data findable, citable and reusable (the [FAIR principles](https://www.go-fair.org/fair-principles/)). RDML collects it in one place, from the researchers who know the data best. It publishes a landing page for each project, and registers a DOI that others can cite. More: [Background](background.md).

## Three interfaces

| Interface | Address | For | What it does |
|---|---|---|---|
| Public frontend | {{ '[/resource/]({}/resource/)'.format(base_url) }} | everyone | Lists the published research resources. One {term}`landing page` per resource. |
| *My resources* | {{ '[/workspace/]({}/workspace/)'.format(base_url) }} | curators, administrators | Edit research resources. |
| Backend | {{ '[/admin/]({}/admin/)'.format(base_url) }} | administrators | Everything else: people, vocabularies, publishing, DOIs. |

Log in at {{ '[/accounts/login/]({}/accounts/login/)'.format(base_url) }}. The login, *My resources*, the backend and the DOI manager work only from allowed networks: {{ ip_ranges_allowed }}. The public frontend works from everywhere.

## Roles

| Role | Interface | Can |
|---|---|---|
| {term}`Curator` | *My resources* | Edit the research resources they curate. |
| {term}`Administrator` | *My resources*, backend | Add research resources and curators. Edit persons, organizations and vocabularies. Publish. Register DOIs. Configure notifications. |
| {term}`Superuser` | backend | Everything, including deleting research resources. |

:::{note}
Curators and creators are different things:

- **Curator:** a user. May log in and edit the record.
- **Creator:** a person (author) of the research data. Metadata only, e.g. for the DOI. No login.
:::

Details for administrators: [Permissions](../administrators/permissions.md).

## Life of a research resource

1. An administrator creates the research resource and adds its curators. The resource is not public.
1. RDML emails the curators. They complete the record in *My resources*.
1. RDML reminds the curators of empty {term}`recommended fields <recommended field>`.
1. An administrator checks the record and publishes it. Now it has a public landing page.
1. An administrator registers a DOI. DataCite gets the metadata. The DOI points to the landing page.
1. After later changes, an administrator sends the metadata to DataCite again.

Read more: [DOIs and landing pages](dois.md).

```{toctree}
:hidden:

dois
glossary
background
```
