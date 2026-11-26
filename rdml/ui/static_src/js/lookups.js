// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Searchable selects (Tom Select). `data-enhance`: all options are in the
// page, searched in the browser. `data-lookup-url`: options come from the
// JSON endpoint (rdml.ui.lookups), 20 per page, while the user types.
// Imports name files in dist/: Parcel does not read the package's "exports".

import clearButton from 'tom-select/dist/esm/plugins/clear_button/plugin.js';
import removeButton from 'tom-select/dist/esm/plugins/remove_button/plugin.js';
import virtualScroll from 'tom-select/dist/esm/plugins/virtual_scroll/plugin.js';
import TomSelect from 'tom-select/dist/esm/tom-select.js';
import { ROW_ADDED } from './inlines.js';

TomSelect.define('clear_button', clearButton);
TomSelect.define('remove_button', removeButton);
TomSelect.define('virtual_scroll', virtualScroll);

const SELECTS = 'select[data-enhance], select[data-lookup-url]';

const nextPageUrl = (url) => {
  const next = new URL(url, location.href);
  next.searchParams.set('page', String(Number(next.searchParams.get('page') ?? '1') + 1));
  return next.toString();
};

const remoteSettings = (url) => {
  let controller;
  return {
    valueField: 'id',
    labelField: 'text',
    searchField: [],
    // The server has filtered: show what it returned.
    score: () => () => 1,
    loadThrottle: 300,
    shouldLoad: (query) => query.trim().length > 0,
    firstUrl: (query) => `${url}?${new URLSearchParams({ q: query })}`,
    async load(query, callback) {
      const pageUrl = this.getUrl(query);
      controller?.abort(); // A newer query makes the pending one stale.
      controller = new AbortController();
      try {
        const response = await fetch(pageUrl, { signal: controller.signal, headers: { Accept: 'application/json' } });
        if (!response.ok) throw new Error(`Lookup failed: ${response.status}`);
        const { results, more } = await response.json();
        if (more) this.setNextUrl(query, nextPageUrl(pageUrl));
        callback(results);
      } catch {
        callback();
      }
    },
  };
};

const enhance = (select) => {
  if (select.tomselect) return;
  const plugins = [];
  if (select.multiple) plugins.push('remove_button');
  else if (!select.required) plugins.push('clear_button');
  const url = select.dataset.lookupUrl;
  if (url) plugins.push('virtual_scroll');
  // The select's empty option ("- Select an option -") becomes the
  // placeholder, not a choice; clearing posts "" (allowEmptyOption: false).
  const settings = { plugins, maxOptions: null };
  if (url) Object.assign(settings, { placeholder: 'Type to search' }, remoteSettings(url));
  new TomSelect(select, settings);
};

export function init(root) {
  for (const select of root.querySelectorAll(SELECTS)) enhance(select);
  root.addEventListener(ROW_ADDED, (event) => {
    for (const select of event.target.querySelectorAll(SELECTS)) enhance(select);
  });
}
