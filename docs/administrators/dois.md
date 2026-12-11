<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# DOIs

For administrators: register DOIs, change their state, and send metadata to DataCite. Background: [DOIs and landing pages](../concepts/dois.md).

## Register a DOI

Requirements:

- The permission `doimanager | datacite resource | Can register and update DOI records`.
- An active [DataCite configuration](first-setup.md#4-datacite-configuration).
- The research resource is public. It must stay public afterwards.
- The record has no *warning* on the edit page. A DOI needs: at least one creator, the English title, a publisher, the language, the resource type and the general resource type.
- The creators know that their metadata becomes public worldwide, permanently.

Steps:

1. {menuselection}`Backend --> Research resources` › the resource › {guilabel}`Register DOI`.
1. The DOI manager opens. It shows the DOI state at DataCite and the metadata RDML will send.
1. Choose the next state:
   - *draft*: reserves the DOI. It can still be deleted at DataCite.
   - *registered*: the DOI works, but is not in DataCite's search.
   - *findable*: the DOI works and is in DataCite's search. The usual choice.
1. RDML sends the metadata and changes the state.

*Registered* and *findable* are final: the DOI cannot be deleted or return to *draft*.

RDML emails the curators and the data steward (*DOI registered*). Not for drafts.

![The DOI manager in the backend](/_static/rdml-backend-doi.png)

## Update the metadata of a DOI

DataCite keeps the metadata until RDML sends it again. Changes in RDML do not reach DataCite by themselves. So after a change to a field with the label *DOI*, to the creators or contributors, or to their persons or organizations: send the metadata again. Otherwise DataCite shows the old data.

1. {menuselection}`Backend --> Research resources` › the resource › {guilabel}`Update DOI`.
1. {guilabel}`Update metadata at DataCite`.

The DOI state does not change.

## DataCite batch update

Sends the current metadata of **every** DOI of the active DataCite configuration (*draft*, *registered*, *findable*) to DataCite. The DOI states do not change.

Use it:

- after an RDML update that changes the DataCite metadata, e.g. a new schema version
- after a fix in data many DOIs share, e.g. the ROR ID of the publisher

Requirements:

- The permission `doimanager | datacite batch run | Can run DataCite batch metadata updates`.
- The task consumer runs. Ask the operator if a run stays *Pending*.
- {menuselection}`Backend --> Sites`: the domain of this installation. RDML refuses a development domain (e.g. `example.com`) for the PROD instance.

Steps:

1. {menuselection}`Backend --> Doimanager --> DataCite batch runs --> Start DataCite batch update`.
1. Check the DataCite instance (TEST or PROD), the DOI prefix and the sample landing page address.
1. Start with *Dry run* checked (the default). Nothing goes to DataCite.
1. The page refreshes until the run ends.
1. {guilabel}`Download log`. For each DOI: *would update* (with the changed fields), *unchanged*, *skipped* or *failed*. Plus warnings, e.g. a publisher without ROR ID.
1. Fix what the log reports.
1. Start again, without *Dry run*.

How a run works:

- For each DOI it fetches the DataCite record, compares it with RDML's metadata, and sends only changed records.
- It skips DOIs with another prefix, e.g. PROD DOIs in a TEST setup.
- A failed DOI does not stop the run. Wrong DataCite credentials do.
- A run interrupted by a restart is marked *Failed*. Start a new one.

Every run is recorded:

- *DataCite batch runs*: status, counters, log
- *Auditlog*: the run, and each updated DOI record, with the user who started the run
- *History* of each updated research resource
- *DataCite API history* of each updated DOI ({menuselection}`Backend --> Doimanager --> Datacite resources`), with the run ID

The operator can run the same from the command line: see [Management commands](../operators/operations.md#management-commands).

## DOI states in RDML

Landing pages and lists show the state that RDML stored. RDML updates it:

- every night at 03:00 UTC (04:00 CET, 05:00 CEST)
- when you open the DOI manager
- during every batch run, dry runs included
