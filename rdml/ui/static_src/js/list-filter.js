// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// <search data-list-filter="<list id>">: typing hides the list items whose
// data-filter-text lacks one of the typed words. Hidden without JS.

export function init(root) {
  for (const search of root.querySelectorAll('[data-list-filter]')) {
    const list = document.getElementById(search.dataset.listFilter);
    const input = search.querySelector('input[type="search"]');
    if (!list || !input) continue;
    search.hidden = false;
    input.addEventListener('input', () => {
      const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
      for (const item of list.querySelectorAll('[data-filter-text]')) {
        item.hidden = !words.every((word) => item.dataset.filterText.includes(word));
      }
    });
  }
}
