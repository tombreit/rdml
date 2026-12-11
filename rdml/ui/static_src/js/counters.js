// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Open items, live: while the user fills in recommended fields
// ([data-recommended]), their notices hide, and the section's open-item
// counters (section header and both TOCs), its node state and the
// completeness bar ([data-progress="recommended"]) follow. Errors and
// warnings change on save only, and so do the recommended items that are
// not fields (e.g. creators): the bar's data-progress-base counts them.

const isEmpty = (field) => {
  const control = field.querySelector('select, textarea, input:not([type="hidden"])');
  if (!control) return false;
  if (control.multiple) return control.selectedOptions.length === 0;
  return control.value.trim() === '';
};

const refresh = (root, section) => {
  const recommended = [...section.querySelectorAll('[data-recommended]')];
  const names = new Set(recommended.map((field) => field.dataset.field));
  let open = 0;
  for (const field of recommended) {
    const empty = isEmpty(field);
    const notice = section.querySelector(`[data-notice-for="${field.dataset.field}"]`);
    if (notice) notice.hidden = !empty;
    if (empty) open += 1;
  }
  // Open items not tied to a recommended field (e.g. a missing ROR ID).
  for (const notice of section.querySelectorAll('.ui-notice--open')) {
    if (!names.has(notice.dataset.noticeFor)) open += 1;
  }
  const warnings = section.querySelectorAll('.ui-notice--warning').length;

  for (const badge of root.querySelectorAll(`[data-badges-for="${section.id}"] [data-open-count]`)) {
    badge.hidden = open === 0;
    badge.querySelector('[data-open-number]').textContent = String(open);
  }
  if (section.dataset.state === 'error') return;
  const state = open || warnings ? 'open' : 'complete';
  section.dataset.state = state;
  for (const item of root.querySelectorAll(`[data-toc-item="${section.id}"]`)) item.dataset.state = state;
};

const refreshProgress = (root, form) => {
  const bar = root.querySelector('progress[data-progress="recommended"]');
  const base = Number(bar?.dataset.progressBase || 0);
  const filled = base + [...form.querySelectorAll('[data-recommended]')].filter((field) => !isEmpty(field)).length;
  for (const bar of root.querySelectorAll('progress[data-progress="recommended"]')) bar.value = filled;
  for (const number of root.querySelectorAll('[data-progress-value="recommended"]'))
    number.textContent = String(filled);
};

export function init(root) {
  const form = root.querySelector('[data-edit-form]');
  if (!form) return;
  const onChange = (event) => {
    const section = event.target.closest('details[data-section]');
    if (!section?.querySelector('[data-recommended]')) return;
    refresh(root, section);
    refreshProgress(root, form);
  };
  form.addEventListener('input', onChange);
  form.addEventListener('change', onChange);
}
