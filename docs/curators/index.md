<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Curator guide

Welcome! This guide is for researchers who look after the records of their research projects.

In Research Data Management you describe your research projects and data: who created the data, what it is about, how it was collected, and under which conditions others may use it. This record is the basis for the public landing page of your project and for its DOI, a permanent link that others can cite.

You edit your records in *My resources*. The edit page explains each section, and marks what is still missing. The Research Data Management administrators help you, and do the steps that need a check: publishing and registering DOIs.

## In short

1. Get access: the administrators add you as a {term}`curator` of your research resources.
1. Open *My resources*. Complete the records of your research resources. You can do this in several sessions.
1. Ask the administrators to publish a record and to register a DOI.

## Get access

1. Ask the Research Data Management administrators for access. Tell them which research resources you curate.
1. They add you as a {term}`curator`, with your email address.
1. Research Data Management emails you a link to your research resource. It also says which password you use: see [Log in](#log-in).

Research Data Management accepts logins only from the institute's network. From outside, connect through the VPN first. Allowed IP address ranges: {{ ip_ranges_allowed }}

## Log in

1. Open {{ '[{0}/accounts/login/]({0}/accounts/login/)'.format(base_url) }}.
1. Enter your email address and your password.
1. You see *My resources*: the research resources you curate, and your notifications.

Which password? The email that added you as a curator says it:

- Your institute password, if Research Data Management uses the institute directory. Then the login page asks for your institute email address and password.
- Otherwise a password of its own, for Research Data Management only. A new account gets an email with a link to set it. The link works once, and for a few days. Later, use *Forgot your password, or never set one?* on the login page.

To log out: click your name in the top right corner › {guilabel}`Log out`. Research Data Management asks once more before it logs you out.

:::{figure} /_static/rdml-workspace-notifications.png
:alt: My resources with two notifications above the list of research resources

*My resources*: notifications above the list of your research resources.
:::

## What you can do

- Edit all fields of your research resources. Only *Visibility*, *Short identifier* and *Curators* are read-only: the administrators set them.
- Add, change and remove creators and data files.
- Choose persons, organizations and vocabulary entries from the lists.
- See the history of changes: who changed what, and when.

Next: [Edit a research resource](edit.md).

## What the administrators do for you

Some steps need a check, or change lists that everybody uses. Ask the Research Data Management administrators to:

- create a new research resource
- add a person, an organization, an organizational unit or a keyword that is missing from a list
- add or remove curators
- publish a research resource
- register a DOI, or send changed metadata to DataCite
- link related research resources

**How to reach them:** write to the {term}`data steward`. The email address is in the footer of every Research Data Management page (*Data steward*). Replies to the emails you get from Research Data Management reach the same address.

```{toctree}
:hidden:

edit
notifications
faq
```
