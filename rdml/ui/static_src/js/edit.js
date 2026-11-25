// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Bundle for pages with an edit form, loaded after app.js. Each component
// does nothing on a page without its data-* hooks.

import { init as initCounters } from './counters.js';
import { init as initDirty } from './dirty.js';
import { init as initInlines } from './inlines.js';
import { init as initLookups } from './lookups.js';
import { init as initSections } from './sections.js';
import { init as initToc } from './toc.js';

// Lookups before dirty: enhancing a select must not count as a change.
for (const init of [initSections, initToc, initInlines, initLookups, initDirty, initCounters]) init(document);
