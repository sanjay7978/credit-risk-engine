import { useEffect, useState } from 'react';

const STORAGE_KEY = 'crw-theme';
const VALID = new Set(['system', 'light', 'dark']);

function readStored() {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return VALID.has(stored) ? stored : 'system';
  } catch {
    return 'system';
  }
}

/**
 * Theme preference: 'system' follows the OS; 'light' / 'dark' pin the scheme by setting
 * data-theme on the given root element (which must carry the .ds-root class).
 */
export function useThemePreference(rootElement) {
  const [preference, setPreference] = useState(readStored);

  useEffect(() => {
    const root = rootElement ?? document.documentElement;
    if (preference === 'system') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', preference);
    try {
      window.localStorage.setItem(STORAGE_KEY, preference);
    } catch {
      // Storage can be unavailable (private mode, blocked site data); the choice still applies.
    }
  }, [preference, rootElement]);

  return [preference, setPreference];
}
