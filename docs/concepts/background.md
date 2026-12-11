<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Background

For everyone: why RDML exists, the ideas behind it, and further reading.

## Goals

RDML helps to make research data **FAIR**: Findable, Accessible, Interoperable, Reusable.

- Collect the metadata of research projects in one place.
- Give each project a unique, readable identifier.
- Let researchers maintain their own records, without administrator permissions.
- Let the Research Data Management administrators check, publish and register the records.
- Register DOIs with DataCite, and keep their metadata current.
- Give every DOI a landing page that keeps working, also after a project ends.

Planned features and ideas: [GitHub issues](https://github.com/tombreit/rdml/issues).

## User stories

New project
: A researcher starts a new project. An administrator adds it to RDML. The researcher completes the metadata.

Assign a DOI
: A project gets a DOI. The researcher asks for it; an administrator registers it. From then on, the DOI points to a landing page with the project's metadata.

Discontinued project
: A project with a DOI ends early. Its landing page should become a placeholder page (tombstone page) for the DOI. Planned, see [DOIs and landing pages](dois.md#landing-pages).

## Readable project identifiers

An idea, not implemented: build the identifier of a project from blocks, like a set of building blocks.

```text
organization: myorg
department:   crim
suffix:       covid19
→ identifier: myorg-crim-covid19
```

Today the {term}`short identifier` is chosen freely.

## Further reading

DOIs
: - [Constructing your DOIs (Crossref)](https://www.crossref.org/documentation/member-setup/constructing-your-dois/)
  - [Cool DOIs (DataCite blog)](https://blog.datacite.org/cool-dois/)
  - [Characters in the suffix of a DOI (DataCite)](https://support.datacite.org/docs/what-characters-should-i-use-in-the-suffix-of-my-doi)
  - [DataCite API error codes](https://support.datacite.org/docs/api-error-codes)
  - [DOIs at the Max Planck Digital Library](https://mpdl.zendesk.com/hc/en-us/articles/360010502479-Digital-Object-Identifier-DOI)
  - [da|ra technical report 2014-18 (PDF)](https://www.da-ra.de/media/pages/downloads/best-practice/guide/55a6047c79-1610971972/TechnicalReport_2014-18.pdf)

Landing pages
: - [Landing pages (DataCite)](https://support.datacite.org/docs/landing-pages)
  - [Landing page guidance (Scientific Data, 2019)](https://www.nature.com/articles/s41597-019-0031-8)
  - [Landing pages (ETH Zurich library)](https://documentation.library.ethz.ch/display/DOID/Landing+pages)
  - Examples: [PeerJ](https://peerj.com/articles/cs-1/), [SSOAR](https://www.ssoar.info/ssoar/handle/document/54975), [WDCC](https://cera-www.dkrz.de/WDCC/ui/cerasearch/entry?acronym=CCSRNIES_SRES_B2), [re3data](https://www.re3data.org/repository/r3d100010249), [GESIS](https://data.gesis.org/sharing/#!Detail/10.7802/2371), [UvA](https://dare.uva.nl/search?identifier=d8d1a8f7-8ab9-4a2b-9576-a3a7a9ba78c6)

Metadata
: - [SowiDataNet metadata schema 1.0 (PDF)](https://www.ssoar.info/ssoar/bitstream/handle/document/54975/ssoar-2017-jensen_et_al-SowiDataNet_-_Metadatenschema_Version_1-0.pdf?sequence=3&isAllowed=y&lnkname=ssoar-2017-jensen_et_al-SowiDataNet_-_Metadatenschema_Version_1-0.pdf)
  - [Classification of subject areas (GESIS)](https://www.bonn.iz-soz.de/information/databases/classification/klass2.html)
  - Citations: [citation.crosscite.org](https://citation.crosscite.org/), [its documentation](https://citation.crosscite.org/docs.html), [pybtex](https://bitbucket.org/pybtex-devs/pybtex/src/master/)

Similar platforms
: - [SowiDataNet|datorium (GESIS)](https://data.gesis.org/sharing/)
  - [DataCite](https://datacite.org/)
  - [re3data.org](https://www.re3data.org/search?query=&subjects%5B%5D=11305%20Criminology)
  - [RDMO](https://rdmorganiser.github.io/)
