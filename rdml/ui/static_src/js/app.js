// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Site-wide bundle, loaded on every page. Both packages register themselves on
// import: Bootstrap its data API (the header's navbar collapse), htmx its
// attribute processing. Bootstrap pulls in Popper itself.
import 'bootstrap';
import 'htmx.org';
import { init as initListFilter } from './list-filter.js';

initListFilter(document);
