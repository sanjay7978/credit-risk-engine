/**
 * In-page navigation. Smooth unless the user prefers reduced motion; keyboard focus moves to
 * the destination so screen-reader and keyboard users land where sighted users do.
 */

function prefersReducedMotion() {
  return typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

// Browsers don't run smooth-scroll animations for hidden documents (background tabs,
// embedded previews); jump instantly there so navigation never silently does nothing.
function behavior() {
  const hidden = typeof document !== 'undefined' && document.visibilityState === 'hidden';
  return prefersReducedMotion() || hidden ? 'auto' : 'smooth';
}

function focusWithoutScroll(el) {
  if (!el) return;
  if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
  el.focus({ preventScroll: true });
}

/** Scroll to the element with this id (CSS scroll-margin-top clears sticky bars). */
export function scrollToId(id, { updateHash = true } = {}) {
  const el = document.getElementById(id);
  if (!el) return false;
  el.scrollIntoView({ behavior: behavior(), block: 'start' });
  if (updateHash) window.history.replaceState(window.history.state, '', `#${id}`);
  focusWithoutScroll(el);
  return true;
}

/** Scroll back to the top of the page and put focus on the main region. */
export function scrollToTop() {
  window.scrollTo({ top: 0, behavior: behavior() });
  window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search);
  focusWithoutScroll(document.getElementById('main'));
}

/** Click handler for `<a href="#id">`: smooth in-page scroll, normal behavior for modified clicks. */
export function onSectionLinkClick(event) {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const href = event.currentTarget.getAttribute('href') ?? '';
  if (!href.startsWith('#')) return;
  if (scrollToId(href.slice(1))) event.preventDefault();
}
