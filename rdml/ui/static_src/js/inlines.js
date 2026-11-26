// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Inline rows: "Add" clones the formset's empty form from its <template>
// (prefix __prefix__, as in the Django admin) and counts it in TOTAL_FORMS.
// A row's header shows the value of its title field
// (data-inline-title-field) while the user fills it in. Removing is the
// row's DELETE checkbox: no script needed.

const titleOf = (control) => {
  if (!control.value) return '';
  if (control instanceof HTMLSelectElement) return control.selectedOptions[0]?.textContent.trim() ?? '';
  return control.value.trim();
};

export const ROW_ADDED = 'ui:row-added';

export function init(root) {
  for (const inline of root.querySelectorAll('[data-inline]')) {
    const prefix = inline.dataset.inline;
    const template = inline.querySelector('[data-inline-template]');
    const rows = inline.querySelector('[data-inline-rows]');
    const total = inline.querySelector(`input[name="${prefix}-TOTAL_FORMS"]`);
    const max = inline.querySelector(`input[name="${prefix}-MAX_NUM_FORMS"]`);
    const add = inline.querySelector('[data-inline-add]');
    if (!template || !rows || !total || !add) continue;

    const titleField = inline.dataset.inlineTitleField;
    if (titleField) {
      const updateTitle = (event) => {
        if (!event.target.name?.endsWith(`-${titleField}`)) return;
        const title = event.target.closest('[data-inline-row]')?.querySelector('[data-inline-title]');
        if (title) title.textContent = titleOf(event.target) || title.dataset.newTitle;
      };
      inline.addEventListener('input', updateTitle);
      inline.addEventListener('change', updateTitle);
    }

    add.hidden = false;
    add.addEventListener('click', () => {
      const index = Number(total.value);
      if (max && index >= Number(max.value)) return;
      rows.insertAdjacentHTML('beforeend', template.innerHTML.replaceAll('__prefix__', String(index)));
      total.value = String(index + 1);
      const row = rows.lastElementChild;
      row.dispatchEvent(new CustomEvent(ROW_ADDED, { bubbles: true }));
      row.querySelector('.ts-control input, select, input:not([type="hidden"]), textarea')?.focus();
    });
  }
}
