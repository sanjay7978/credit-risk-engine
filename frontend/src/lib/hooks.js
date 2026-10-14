/**
 * Data hooks shared by several pages. Each wraps an existing API call; none adds a new
 * endpoint or derives data the API does not return.
 */
import { useEffect, useState } from 'react';

import { REVIEWS_EVENT, getAiStatus, getHistory, getReviewSummary, simulate } from '../api/client';
import { DECISIONS } from './policy';
import { rememberPolicy } from './policyCache';
import { DEFAULT_PRESETS } from '../presets';

/**
 * Recorded decision counts across the whole ledger (one count query per decision, using the
 * history endpoint's total_count). Returns { status: 'loading' | 'ready' | 'error', counts, error }.
 */
export function useDecisionCounts(reloadKey = 0) {
  const [state, setState] = useState({ reloadKey: null });
  useEffect(() => {
    const controller = new AbortController();
    Promise.all(
      Object.keys(DECISIONS).map((decision) =>
        getHistory({ decision, limit: 1 }, { signal: controller.signal }).then((r) => [decision, r.total_count]),
      ),
    )
      .then((entries) => setState({ reloadKey, status: 'ready', counts: Object.fromEntries(entries) }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ reloadKey, status: 'error', error });
      });
    return () => controller.abort();
  }, [reloadKey]);
  return state.reloadKey === reloadKey ? state : { status: 'loading' };
}

/** The most recent recorded cases (same /history contract as the ledger). */
export function useRecentCases(limit = 8, reloadKey = 0) {
  const [state, setState] = useState({ key: null });
  const key = `${limit}|${reloadKey}`;
  useEffect(() => {
    const controller = new AbortController();
    getHistory({ limit }, { signal: controller.signal })
      .then((data) => setState({ key, status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ key, status: 'error', error });
      });
    return () => controller.abort();
  }, [limit, key]);
  return state.key === key ? state : { status: 'loading' };
}

/** The served policy, read with a non-recorded scenario call on a synthetic sample. */
export function useServedPolicy() {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    simulate({ applicant: DEFAULT_PRESETS.medium_risk.data, modifications: {} }, { signal: controller.signal })
      .then((data) => {
        rememberPolicy(data.policy);
        setState({ status: 'ready', policy: data.policy, at: new Date().toISOString() });
      })
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', error });
      });
    return () => controller.abort();
  }, []);
  return state;
}

/**
 * Cases waiting for an underwriter (GET /reviews/summary `pending`), for the sidebar count.
 * Refreshes when `refreshKey` changes (route changes) and whenever a review is recorded.
 * Null while unknown or unavailable, so callers simply show nothing.
 */
export function useReviewPending(refreshKey) {
  const [pending, setPending] = useState(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const bump = () => setTick((t) => t + 1);
    window.addEventListener(REVIEWS_EVENT, bump);
    return () => window.removeEventListener(REVIEWS_EVENT, bump);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    getReviewSummary({ signal: controller.signal })
      .then((data) => setPending(Number.isFinite(data?.pending) ? data.pending : null))
      .catch((error) => {
        if (error?.name !== 'AbortError') setPending(null);
      });
    return () => controller.abort();
  }, [refreshKey, tick]);
  return pending;
}

/** Review queue size, resolutions and override rate (GET /reviews/summary). */
export function useReviewSummary(reloadKey = 0) {
  const [state, setState] = useState({ reloadKey: null });
  useEffect(() => {
    const controller = new AbortController();
    getReviewSummary({ signal: controller.signal })
      .then((data) => setState({ reloadKey, status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ reloadKey, status: 'error', error });
      });
    return () => controller.abort();
  }, [reloadKey]);
  return state.reloadKey === reloadKey ? state : { status: 'loading' };
}

/** Whether the AI features are on: { status: 'loading' | 'ready' | 'error', data, error }. */
export function useAiStatus() {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    getAiStatus({ signal: controller.signal })
      .then((data) => setState({ status: 'ready', data }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', error });
      });
    return () => controller.abort();
  }, []);
  return state;
}
