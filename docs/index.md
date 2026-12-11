<!--
SPDX-FileCopyrightText: 2025 Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Research Data Management

:::{container} rdml-lead
Research Data Management describes the research projects of the institute and their data: who, what, when, how, and under which conditions.
It publishes a landing page for each project, and registers a DOI with DataCite, so others can find and cite the data.
:::

These pages help you to use, administer and run Research Data Management. Choose the guide for your role. Each guide starts with a short introduction.

## Choose your guide

::::{grid} 1 1 3 3
:gutter: 3
:class-container: rdml-audiences

:::{grid-item-card} {octicon}`pencil;1.2em;sd-mr-2` Curators
:class-card: rdml-audience

You maintain the records of your research projects.

- [Get access](curators/index.md#get-access)
- [Edit a research resource](curators/edit.md)
- [Emails you get](curators/notifications.md)

```{card-footer}
[Curator guide »](curators/index.md)
```
:::

:::{grid-item-card} {octicon}`people;1.2em;sd-mr-2` Administrators
:class-card: rdml-audience

You manage people, vocabularies, publishing and DOIs, in the browser.

- [Onboard a curator](administrators/people.md#onboard-a-curator)
- [Publish a research resource](administrators/resources.md#publish-a-research-resource)
- [Register a DOI](administrators/dois.md#register-a-doi)

```{card-footer}
[Administrator guide »](administrators/index.md)
```
:::

:::{grid-item-card} {octicon}`server;1.2em;sd-mr-2` Operators
:class-card: rdml-audience

You install, host and run RDML.

- [Installation methods](operators/index.md#installation-methods)
- [Settings](operators/configuration.md)
- [Backup and upgrade](operators/backup-upgrade.md)

```{card-footer}
[Operator guide »](operators/index.md)
```
:::

::::

## For everyone

::::{grid} 1 1 3 3
:gutter: 3

:::{grid-item-card} {octicon}`book;1.2em;sd-mr-2` How RDML works
:link: concepts/index
:link-type: doc

Interfaces, roles, and the life of a research resource.
:::

:::{grid-item-card} {octicon}`link;1.2em;sd-mr-2` DOIs and landing pages
:link: concepts/dois
:link-type: doc

DOI states, what DataCite gets, what becomes public.
:::

:::{grid-item-card} {octicon}`list-unordered;1.2em;sd-mr-2` Glossary
:link: concepts/glossary
:link-type: doc

The terms these pages use.
:::

::::

:::{admonition} Questions?
:class: tip

Write to the data steward of your institute. The email address is in the footer of every Research Data Management page (*Data steward*).
:::

```{toctree}
:hidden:

Curators <curators/index>
Administrators <administrators/index>
Operators <operators/index>
Concepts <concepts/index>
```
