// SPDX-FileCopyrightText: Thomas Breitner
//
// SPDX-License-Identifier: EUPL-1.2

// Table of contents of an edit form: marks the section in view (scrollspy),
// opens a section when its entry is picked, closes the TOC dialog. The
// section in view also becomes the anchor of the redirect after saving.

export function init(root) {
  const sections = [...root.querySelectorAll('details[data-section]')];
  const links = [...root.querySelectorAll('[data-toc-link]')];
  if (!sections.length || !links.length) return;
  const anchorState = root.querySelector('[data-anchor-state]');

  const markCurrent = (id) => {
    for (const link of links) {
      if (link.hash === `#${id}`) {
        link.setAttribute('aria-current', 'true');
      } else {
        link.removeAttribute('aria-current');
      }
    }
    if (anchorState) anchorState.value = id;
  };

  // A band in the upper part of the viewport: the first section in it is current.
  const inBand = new Set();
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          inBand.add(entry.target);
        } else {
          inBand.delete(entry.target);
        }
      }
      const current = sections.find((section) => inBand.has(section));
      if (current) markCurrent(current.id);
    },
    { rootMargin: '-10% 0px -60% 0px' },
  );
  for (const section of sections) observer.observe(section);

  root.addEventListener('click', (event) => {
    const link = event.target.closest('[data-toc-link]');
    if (!link) return;
    const section = document.getElementById(link.hash.slice(1));
    if (section) section.open = true;
    link.closest('dialog')?.close();
  });
}
