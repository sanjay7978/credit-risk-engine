import { useEffect, useState } from 'react';

import { API_BASE_URL, ENGINE_EVENT, getHealth } from '../api/client';
import { StatusDot } from '../design/components/StatusBadge';

const POLL_MS = 30000;

/**
 * Liveness of the decision engine from GET /health (cheap; safe to poll while the tab is
 * visible). This says nothing about the database or the model bundle — the Model & system
 * page runs the full readiness check on demand.
 */
export default function EngineStatus() {
  const [state, setState] = useState('checking');

  useEffect(() => {
    let cancelled = false;
    let timer;
    const check = async () => {
      try {
        await getHealth();
        if (!cancelled) setState('online');
      } catch {
        if (!cancelled) setState('offline');
      }
    };
    // Always check once on load; afterwards poll only while the tab is visible.
    const poll = () => {
      if (document.visibilityState !== 'hidden') check();
    };
    // Any API call in the app also reports liveness, so the indicator never contradicts
    // an error shown on the page.
    const onEngine = (event) => setState(event.detail);
    check();
    timer = setInterval(poll, POLL_MS);
    document.addEventListener('visibilitychange', poll);
    window.addEventListener(ENGINE_EVENT, onEngine);
    return () => {
      cancelled = true;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', poll);
      window.removeEventListener(ENGINE_EVENT, onEngine);
    };
  }, []);

  const label = { checking: 'Checking engine…', online: 'Engine online', offline: 'Engine unreachable' }[state];
  const status = { checking: 'pending', online: 'ok', offline: 'error' }[state];
  return (
    <div className="app-status" role="status" title={`${API_BASE_URL}/health`}>
      <StatusDot status={status} label={label} />
    </div>
  );
}
