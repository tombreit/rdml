// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Site-wide bundle, loaded on every page. Bootstrap registers its data API on
// import (the header's navbar collapse and user menu); it pulls in Popper.
import 'bootstrap';
import { init as initListFilter } from './list-filter.js';

initListFilter(document);
