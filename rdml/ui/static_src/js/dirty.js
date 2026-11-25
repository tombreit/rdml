// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Unsaved changes: the save bar names the sections with changes, and the
// browser asks before leaving the page with them.

import { ROW_ADDED } from './inlines.js';

export function init(root) {
  const form = root.querySelector('[data-edit-form]');
  const message = form?.querySelector('[data-dirty-message]');
  if (!message) return;
  const sections = [...form.querySelectorAll('details[data-section]')];
  const changed = new Set();
  let submitting = false;

  const markChanged = (event) => {
    if (event.target.matches?.('[data-open-state], [data-anchor-state]')) return;
    const section = event.target.closest('details[data-section]');
    if (!section || changed.has(section)) return;
    changed.add(section);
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
    if (changed.size && !submitting) event.preventDefault();
  });
}
