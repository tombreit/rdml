<!--
SPDX-FileCopyrightText: 2025 Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# FAQ for curators

For curators: common questions.

:::{dropdown} I cannot log in. My password is correct.
- Work from an allowed network, e.g. through the VPN. Allowed IP address ranges: {{ ip_ranges_allowed }}
- Use your **email address**, not your user name.
- An administrator must add you as a curator first. Until then, login is refused. See [Get access](index.md#get-access).
:::

:::{dropdown} I forgot my password.
- Does the login page ask for your institute email address and password? Then Research Data Management uses your institute password. Reset that password as usual at your institute.
- Otherwise: on the login page, click *Forgot your password, or never set one?*. Enter your email address. You get an email with a link to set a new password.
- No email? Check your spam folder. A new link comes at most every 5 minutes.
:::

:::{dropdown} Where is the login?
{{ '[{0}/accounts/login/]({0}/accounts/login/)'.format(base_url) }}
:::

:::{dropdown} I have an old link to the backend (…/admin/…).
You work in *My resources* now. An old backend link asks you to log in as usual, then shows *My resources*. Open your research resource there.
:::

:::{dropdown} A person, an organization or a keyword is missing from the list.
Ask the Research Data Management administrators. They add it. Then you can choose it.
:::

:::{dropdown} My link is marked "unreachable", but it works in my browser.
Some websites refuse automated requests. Nothing needs to be done. See [Unreachable links](notifications.md#unreachable-links).
:::

:::{dropdown} How do I publish my research resource, or get a DOI?
Ask the Research Data Management administrators. They check the record first. A DOI needs everything marked *warning* on the edit page.
:::

:::{dropdown} Which fields are public?
Fields with the label *Public* are on the landing page. Fields with the label *DOI* go to DataCite. See [Labels next to a field](edit.md#labels-next-to-a-field).
:::

:::{dropdown} Can I delete a research resource?
No. Only the Research Data Management administrators can delete a research resource. Ask them, and tell them why. A research resource with a registered or findable DOI cannot be deleted: the DOI must keep leading to its landing page.
:::

:::{dropdown} I get too many reminders.
Fill in the recommended fields: the reminders then stop. There are only a few reminders at most.
:::

:::{dropdown} Can I add another curator?
No. Ask the Research Data Management administrators. Tell them the person's email address.
:::
