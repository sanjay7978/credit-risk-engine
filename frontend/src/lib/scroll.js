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

/** Sent from a section inside a closed tab, so the tabs can open the one that holds it. */
export const REVEAL_EVENT = 'section:reveal';
const HIDDEN_PANEL = '[role="tabpanel"][hidden]';
const REVEAL_TRIES = 30;
let pending = 0;

const HOLD_MS = 10000;
const USER_INPUT = ['wheel', 'touchstart', 'pointerdown', 'keydown'];
let release = () => {};

/**
 * Tab panels grow while their cards load, which would push the section just scrolled to away (and
 * drop its focus if a loading card is replaced). Keep it in place until the reader takes over.
 */
function holdInPlace(id, focus) {
  release();
  const panel = document.getElementById(id)?.closest('[role="tabpanel"]');
  if (!panel || typeof ResizeObserver === 'undefined') return;
  let first = true; // observing reports the current size once
  const observer = new ResizeObserver(() => {
    if (first) {
      first = false;
      return;
    }
    const el = document.getElementById(id);
    if (!el || el.closest(HIDDEN_PANEL)) return;
    el.scrollIntoView({ behavior: 'auto', block: 'start' });
    if (focus && document.activeElement === document.body) focusWithoutScroll(el);
  });
  const stop = () => {
    observer.disconnect();
    clearTimeout(timer);
    USER_INPUT.forEach((type) => window.removeEventListener(type, stop, true));
    release = () => {};
  };
  const timer = setTimeout(stop, HOLD_MS);
  USER_INPUT.forEach((type) => window.addEventListener(type, stop, { capture: true, passive: true }));
  observer.observe(panel);
  release = stop;
}

/**
 * Scroll to the element with this id (CSS scroll-margin-top clears sticky bars). A section in a
 * closed tab is opened first, and scrolled to once it is on screen.
 */
export function scrollToId(id, { updateHash = true, focus = true } = {}) {
  const el = document.getElementById(id);
  if (!el) return false;
  cancelAnimationFrame(pending);
  release();
  if (updateHash) window.history.replaceState(window.history.state, '', `#${id}`);
  const go = () => {
    // Look again: a loading card may have been replaced, or the page left, while a tab opened.
    const target = document.getElementById(id);
    if (!target) return;
    target.scrollIntoView({ behavior: behavior(), block: 'start' });
    if (focus) focusWithoutScroll(target);
    holdInPlace(id, focus);
  };
  if (!el.closest(HIDDEN_PANEL)) {
    go();
    return true;
  }
  el.dispatchEvent(new CustomEvent(REVEAL_EVENT, { bubbles: true }));
  const wait = (tries) => {
    pending = requestAnimationFrame(() => {
      if (!document.getElementById(id)?.closest(HIDDEN_PANEL)) go();
      else if (tries > 1) wait(tries - 1);
    });
  };
  wait(REVEAL_TRIES);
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
