// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Sections (<details data-section>) of an edit form:
// - the open sections go into ?open= and the form's hidden input, so a
//   reload, a shared link and the redirect after saving keep them open
// - the section of the #hash target opens
// - the section (and the inline row) of an invalid field opens, so the browser
//   can show its message
// - expand all, collapse all

const SECTION = 'details[data-section]';

export function init(root) {
  const form = root.querySelector('[data-edit-form]');
  if (!form) return;
  const sections = [...form.querySelectorAll(SECTION)];
  const openState = form.querySelector('[data-open-state]');

  const syncOpenState = () => {
    const ids = sections.filter((section) => section.open).map((section) => section.id);
    if (openState) openState.value = ids.join(',');
    const query = ids.length ? `?open=${ids.join(',')}` : '';
    history.replaceState(history.state, '', `${location.pathname}${query}${location.hash}`);
  };

  const openHashTarget = () => {
    const target = location.hash.length > 1 ? document.getElementById(location.hash.slice(1)) : null;
    const section = target?.closest(SECTION);
    if (section) section.open = true;
  };

  for (const section of sections) section.addEventListener('toggle', syncOpenState);
  window.addEventListener('hashchange', openHashTarget);
  openHashTarget();

  // `invalid` does not bubble: listen in the capture phase.
  form.addEventListener(
    'invalid',
    (event) => {
      for (let details = event.target.closest('details'); details; details = details.parentElement.closest('details')) {
        details.open = true;
      }
    },
    true,
  );

  for (const actions of root.querySelectorAll('[data-sections-actions]')) actions.hidden = false;
  root.addEventListener('click', (event) => {
    const button = event.target.closest('[data-sections-expand], [data-sections-collapse]');
    if (!button) return;
    const open = button.matches('[data-sections-expand]');
    for (const section of sections) section.open = open;
  });
}
