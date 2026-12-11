<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# DOIs and landing pages

For everyone: what a DOI is, its states, and what becomes public.

A DOI (Digital Object Identifier) is a permanent link, e.g. `https://doi.org/10.12345/abcd-1234`. Researchers cite it in papers, so others can find the data. Unlike a normal web address, it is meant to work forever.

RDML registers DOIs with [DataCite](https://datacite.org/). Each DOI points to the {term}`landing page` of one research resource.

## Rules

- A research resource has zero or one DOI.
- A DOI belongs to one research resource.
- RDML never deletes a DOI. A DOI must always point to a working landing page.
- Only public research resources get a DOI. A resource with a *registered* or *findable* DOI must stay public: RDML refuses to unpublish it, and to delete it.

## DOI states

| State | Link works | In DataCite Commons (search) | Can be deleted | Next state |
|---|---|---|---|---|
| *unset* | – | – | – | *draft* |
| *draft* | no | no | yes | *registered* or *findable* |
| *registered* | yes | no | no | *findable* |
| *findable* | yes | yes | no | – |

- *Draft* reserves the DOI. Only DataCite knows it.
- *Registered* and *findable* are final: a DOI never goes back to *draft*.
- DataCite also allows *findable* → *registered*. RDML does not support this.
- Every state change sends the current metadata to DataCite.
- In every state, the metadata can be sent again without a state change.

## What DataCite gets

RDML sends metadata in the [DataCite Metadata Schema 4.7](https://datacite-metadata-schema.readthedocs.io/en/4.7/), through the DataCite REST API.

| ID | Property | Obligation | Source in RDML |
|---|---|---|---|
| 1 | Identifier | mandatory | The DOI; DataCite assigns the suffix |
| 2 | Creator | mandatory | Creators: name, ORCID, PuRe CoNE ID, GND ID; affiliation with ROR ID |
| 3 | Title | mandatory | English title; German title as `TranslatedTitle` |
| 4 | Publisher | mandatory | Publisher organization, with ROR ID |
| 5 | PublicationYear | mandatory | The year the DOI became *registered* or *findable*, or the end of the embargo if later. It does not change afterwards. |
| 7 | Contributor | recommended | Contributors, with their contributor type and affiliation |
| 9 | Language | optional | Language |
| 10 | ResourceType | mandatory | DataCite resource type and general resource type |
| 17 | Description | recommended | English and German abstract, as `Abstract` |

On the edit page, fields with the label *DOI* go to DataCite.

## What becomes public

| Where | What | Who sees it | How long |
|---|---|---|---|
| Landing page | Fields with the label *Public*. Creators with name, **email address**, ORCID and GND ID. | everyone | while the resource is public |
| DataCite | Fields with the label *DOI*. Creators with name, identifiers and affiliation. | everyone, worldwide | permanently |

:::{important}
DataCite metadata is public worldwide. Search engines and other services copy it.
A *registered* or *findable* DOI cannot be deleted.

Names, email addresses and identifiers of creators are personal data (GDPR). Tell the creators before the resource is published and before the DOI is registered.
:::

## Landing pages

- Address: `/resource/<short identifier>/` or `/resource/<id>/`.
- The {term}`short identifier` is part of the address. Choose it with care: it should not change.
- A resource that is not public has no landing page: its address answers *404 Not Found*.
- Planned: a {term}`tombstone page` for a DOI whose resource is withdrawn.
