import { useEffect, useState } from 'react';

/**
 * Tracks which section is currently being read (the last one whose top has passed the
 * offset line) and whether a sentinel element has scrolled out of view.
 */
export function useScrollSpy(sectionIds, { offset = 96, sentinelId } = {}) {
  const [active, setActive] = useState(null);
  const [pastSentinel, setPastSentinel] = useState(false);
  const key = sectionIds.join('|');

  useEffect(() => {
    let frame = 0;
    const update = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        let current = null;
        for (const id of key.split('|')) {
          const el = document.getElementById(id);
          if (el && el.getBoundingClientRect().top - offset <= 1) current = id;
        }
        setActive(current);
        if (sentinelId) {
          const sentinel = document.getElementById(sentinelId);
          setPastSentinel(sentinel ? sentinel.getBoundingClientRect().bottom < offset / 2 : false);
        }
      });
    };
    update();
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, [key, offset, sentinelId]);

  return { active, pastSentinel };
}
