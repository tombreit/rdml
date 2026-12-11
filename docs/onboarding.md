<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Onboarding

## TLDR

1. Get access
1. Open *My resources* and complete the records of your research resources
1. Ask the Research Data Management administrators to publish a record and to register a DOI
1. Done

## Interface

Research Data Management provides three interfaces:

1. a public {{ '[*Frontend*]({base_url}/resource/)'.format(base_url=base_url) }} with a listing of resources and *Landing pages* for each resource
1. *My resources*, {{ '[{base_url}/workspace/]({base_url}/workspace/)'.format(base_url=base_url) }}: where curators edit their research resources
1. the {{ '[*Backend*]({base_url}/admin/)'.format(base_url=base_url) }}, for the Research Data Management administrators

## Roles

| Role | Can |
|------|-----|
| *Curator* | Edit the research resources where they are listed as curator, in *My resources* |
| *Administrator* | Add and edit all research resources, add curators, edit persons and organizations; publish; register DOIs |
| *Superuser* | Everything, incl. deleting research resources |

```{note}
*Curators* and *Creators* are different things:

- *Curators*: users who may **edit** a research resource.
- *Creators*: persons (authors) of a research resource. Only metadata, e.g. for the DOI. No login, no permissions.
```

## Get access

1. Be in an allowed network (e.g. via VPN). Allowed IP address ranges: {{ ip_ranges_allowed }}
1. Ask the Research Data Management administrators for access, and tell them which research resources you curate. They add you as a curator with your institute email address, and RDML emails you a link to your research resource.
1. Log in: {{ '[{base_url}/accounts/login/]({base_url}/accounts/login/)'.format(base_url=base_url) }}
    - Email address: *your-institute-email*
    - Password: *your-institute-password*
1. After logging in you land in *My resources*: it lists the research resources you curate.

## Notifications

:::{figure} ./_static/rdml-workspace-notifications.png
:alt: My resources with two notifications above the list: a new curatorship and a DOI that is now findable, each with Open the resource and Dismiss
:width: 100%

*My resources*: notifications above the list of your research resources.
:::

RDML emails you, and lists the same notification in *My resources*:

- *You are now a curator of …*: someone added you as a curator of a research resource.
- *DOI registered*: the DOI of a research resource you curate is now registered or findable.
- *Now public*: the Research Data Management administrators published a research resource you curate; the email links to its landing page.
- *Embargo ends*: the embargo of a research resource you curate ends within 30 days. Check *Archiving and access*: from then on, access follows it.
- *Unreachable link*: the project website or the preregistration of a research resource you curate could not be reached in two daily checks in a row. The edit page warns on the field until a check reaches it again, or until you change the link. Some sites refuse automated requests: if the link works in your browser, nothing needs to be done.
- *Reminder: complete the record*: recommended fields are still empty. The email lists them and links to the record with their sections open; the edit page recalls the reminder. Reminders come a few times at most, and stop once the recommended fields are filled in. Fill in what you know: nothing is required.

You get no email about what you did yourself. *Dismiss* (or *Dismiss all*) removes a notification from *My resources*; the edit page of the research resource keeps listing its latest notifications. Replies to the emails reach the Research Data Management administrators.

## Edit a research resource

:::{figure} ./_static/rdml-workspace-edit.png
:alt: The edit page of a research resource: the Basics section open, the other sections closed, status and the list of sections on the right
:width: 100%

A research resource in *My resources*: *Basics* open, *Status* and the list of sections on the right.
:::

1. *My resources* › click the title of a research resource.
1. The page is one record in sections: *Basics*, *Creators*, *Description*, *Methods*, *Geographic coverage*, *Data files*, *Legal and ethics*, *Archiving and access*, *Publication and DOI*. Click a section title to open or close it. Each section says at the top what belongs there and who sees it.
1. Next to a section title:
    - red: errors from the last save, fix them and save again
    - *warning*: something a DOI needs is missing
    - *open*: a recommended field is still empty (e.g. no creator has a position yet), or something only the Research Data Management administrators can add (e.g. a ROR ID). The administrators choose which fields are recommended.
1. The list of sections (on the right; on small screens behind *Sections*) shows the same: a filled dot means nothing is left to do, a half-filled dot means open items or warnings, a red dot means errors. The two small buttons above the sections open or close all of them.
1. *Status* on the right: *Visibility* links to the public landing page once the resource is published; *Completeness* counts the recommended fields filled in (no count without recommended fields); *History of changes* lists every saved change.
1. Labels next to a field tell where its value appears:
    - *Public* (*Public once published*): on the public landing page
    - *DOI*: sent to DataCite with the DOI; DataCite's metadata is public
    - no label: only colleagues who are logged in see it
1. *Creators* and *Data files* hold one entry per person or file, each collapsed under its name; click it to open. *Add creator*, *Add data file* add an entry; tick *Remove* to delete one when saving.
1. Dates are entered as YYYY-MM-DD, e.g. 2024-03-01.
1. *Save changes* saves the whole page; it becomes active once you change something. Links (e.g. *Project website*) are checked: they must be reachable. They are checked again every day.
1. Your name in the top right corner opens a menu with *Log out*; it asks once more before logging you out.
1. Links to a section work: `…/workspace/resource/<id>/#methods` opens *Methods*; `?open=methods,legal` opens several sections.

:::{figure} ./_static/rdml-workspace-open-items.png
:alt: Creators and Description open; Description lists two open items; the list of sections shows half-filled dots and one warning
:width: 100%

Open items in *Description*; the list of sections on the right shows open items and a warning (*Publication and DOI*).
:::

:::{figure} ./_static/rdml-workspace-history.png
:alt: The history of changes of a research resource, newest first, each with date, person and the changed fields
:width: 100%

*History of changes*: who changed what and when, newest first.
:::

### What only the Research Data Management administrators do

Ask them to:

- create a new research resource
- add a person (creator), an organization, an organizational unit or a keyword that is missing from the lists
- add or remove curators
- publish a research resource (*Visibility*), register or update a DOI
- link related research resources

## Publish (Research Data Management administrators)

1. Backend › Research resource › *WORKFLOW* › check *Is public*.
1. Save.
1. The landing page is now listed in the {{ '[*Frontend*]({base_url}/resource/)'.format(base_url=base_url) }}.

## DOIs (Research Data Management administrators)

1. Requirements:
    - the research resource is public (to register a DOI or make it findable; afterwards the resource must stay public)
    - at least one creator
    - permission to register DOIs (Research Data Management administrators)
1. Research resource › *Register DOI* (or *Update DOI*).
1. DOI states:
    - *draft*: reserved, can be deleted
    - *registered*: resolvable, not indexed
    - *findable*: resolvable and indexed (DataCite Commons)
1. After changing the metadata of a research resource with a DOI: *Update DOI* › *Update metadata at DataCite*. The DOI state does not change.

![DOI backend](./_static/rdml-backend-doi.png){.bg-warning w=500px align=left}
