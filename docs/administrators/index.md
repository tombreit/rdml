<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Administrator guide

Welcome! This guide is for the Research Data Management administrators.

You make Research Data Management work for the researchers:

- You add research resources, and the researchers who curate them.
- You keep the shared lists in order: persons, organizations, keywords and other vocabularies.
- You check the records, publish them, and register their DOIs with DataCite.
- You decide which emails the curators get, and when.

All of this happens in the browser: in *My resources* and in the backend. Installing and running the application: see the [Operator guide](../operators/index.md).

**New here?** For a new installation, start with [First setup](first-setup.md). Then read [People](people.md) and [Research resources](resources.md). [How RDML works](../concepts/index.md) explains the terms and roles.

## Your tasks

| Task | Where | Page |
|---|---|---|
| Set up a new installation, once | backend | [First setup](first-setup.md) |
| Add a research resource | *My resources* | [Research resources](resources.md#add-a-research-resource) |
| Add or remove curators | *My resources* | [People](people.md#onboard-a-curator) |
| Add persons, organizations, keywords | backend | [Research resources](resources.md#persons-organizations-and-vocabularies) |
| Publish a research resource | backend | [Research resources](resources.md#publish-a-research-resource) |
| Register a DOI, update its metadata | DOI manager | [DOIs](dois.md) |
| Send all DOI metadata again | backend | [DataCite batch update](dois.md#datacite-batch-update) |
| Configure notifications and reminders | backend | [Notifications](notifications.md) |
| Onboard and offboard administrators | backend; with LDAP, also the LDAP directory | [People](people.md) |
| Look up a permission | – | [Permissions](permissions.md) |

## *My resources* or backend?

- *My resources* ({{ '[{0}/workspace/]({0}/workspace/)'.format(base_url) }}): research resources and their curators.
- Backend ({{ '[{0}/admin/]({0}/admin/)'.format(base_url) }}): everything else.

In *My resources* you see:

- the research resources you curate yourself
- beside the list: the numbers of all research resources (with and without DOI, public and not public), each linked to its list in the backend
- {guilabel}`New research resource`

You can open **every** research resource in *My resources*, e.g. to see what a curator sees. You also edit the *Short identifier* and the *Curators* there.

:::{figure} /_static/rdml-workspace-home.png
:alt: My resources of an administrator: two research resources, and the numbers of all research resources on the right

*My resources* of an administrator: the numbers of all research resources beside the list.
:::

## Help for curators

Curators write to the data steward address with their questions. Send them to the [Curator guide](../curators/index.md): it explains access, the edit page and the emails. The emails that Research Data Management sends to curators link to it too.

```{toctree}
:hidden:

first-setup
people
resources
dois
notifications
permissions
```
