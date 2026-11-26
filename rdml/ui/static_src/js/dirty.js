// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Unsaved changes: the save button is active only with changes, the save bar
// names the sections with changes, and the browser asks before leaving the
// page with them. `data-unsaved` on the form: the page shows changes that
// are not saved yet (an invalid form shown again).

import { ROW_ADDED } from './inlines.js';

export function init(root) {
  const form = root.querySelector('[data-edit-form]');
  const message = form?.querySelector('[data-dirty-message]');
  if (!message) return;
  const save = form.querySelector('[data-save-button]');
  const sections = [...form.querySelectorAll('details[data-section]')];
  const changed = new Set();
  let unsaved = form.hasAttribute('data-unsaved');
  let submitting = false;

  if (unsaved) {
    message.textContent = 'Not saved yet';
  } else if (save) {
    save.disabled = true;
  }

  const markChanged = (event) => {
    if (event.target.matches?.('[data-open-state], [data-anchor-state]')) return;
    const section = event.target.closest('details[data-section]');
    if (!section || changed.has(section)) return;
    changed.add(section);
    unsaved = true;
    if (save) save.disabled = false;
    const titles = sections
      .filter((candidate) => changed.has(candidate))
      .map((candidate) => candidate.querySelector('.ui-section__title')?.textContent.trim());
    message.textContent = `Unsaved changes in ${titles.join(', ')}`;
  };

  for (const type of ['input', 'change', ROW_ADDED]) form.addEventListener(type, markChanged);
  form.addEventListener('submit', () => {
    submitting = true;
  });
  window.addEventListener('beforeunload', (event) => {
    if (unsaved && !submitting) event.preventDefault();
  });
}
