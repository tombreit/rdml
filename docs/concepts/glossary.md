<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Glossary

For everyone: the terms these pages use.

```{glossary}
Administrator
  A user who manages people, vocabularies, publishing and DOIs. Uses *My resources* and the backend. See [Permissions](../administrators/permissions.md).

Backend
  The administration interface at `/admin/`. For administrators.

Creator
  A person (author) of the research data. Metadata only, e.g. for the DOI. A creator has no login. Not the same as a {term}`curator`.

Curator
  A user who may edit a research resource in *My resources*. An administrator adds the curators of each research resource. Not the same as a {term}`creator`.

Data steward
  The person or team who coordinates research data management at the institute, and their email address. The address is in the footer of every page: write to it with questions about Research Data Management. It also receives notifications, and the replies to curators' emails.

DataCite
  The registration agency for DOIs that RDML uses. See [DOIs and landing pages](dois.md).

DOI
  Digital Object Identifier: a permanent link to the landing page of a research resource. See [DOIs and landing pages](dois.md).

DOI manager
  The page where administrators register a DOI, change its state and send metadata to DataCite.

Embargo
  A date until which the research data is not available. Field *Embargo until* in *Archiving and access*. The curators and the data steward get an email 30 days before it ends.

GND ID
  The identifier of a person in the Integrated Authority File (Gemeinsame Normdatei) of the German National Library.

Landing page
  The public web page of a research resource. Its DOI points there. It exists only while the research resource is public.

My resources
  The interface at `/workspace/` where curators edit their research resources.

Open item
  Something still missing in a record, e.g. an empty {term}`recommended field`. Shown next to a section title. It does not block saving.

ORCID
  A persistent identifier for researchers, e.g. `https://orcid.org/0000-0002-1825-0097`.

PuRe CoNE ID
  The identifier of a person in the Max Planck Society's PuRe repository.

Recommended field
  A field that a complete record has. The administrators choose these fields. An empty recommended field is an {term}`open item`.

Research resource
  The record of one research project or study in RDML: its metadata, creators and data files.

ROR ID
  The identifier of an organization in the Research Organization Registry, a link starting with `https://ror.org/`.

Short identifier
  A short, readable name of a research resource, e.g. `covid19-survey`. Part of the landing page address. Administrators set it.

Superuser
  A user with every permission, including deleting research resources.

Test drive
  A mode for notifications. All notification emails go to test addresses, not to the real recipients. Account emails, with a link to set a password, still go to the person. See [Test drive](../administrators/notifications.md#test-drive).

Tombstone page
  Planned: a page for a DOI whose research resource is withdrawn.

Warning
  Something a DOI needs is missing. Shown next to a section title. It does not block saving.
```
