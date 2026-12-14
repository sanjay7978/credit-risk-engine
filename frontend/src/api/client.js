/**
 * Thin client for the credit-risk decision engine API.
 *
 * Every failure is an ApiError: `status` is the HTTP status, or 0 when the engine could
 * not be reached at all (network error, server down, CORS). `detail` carries FastAPI's
 * error detail when present.
 */

import { parseApiError } from '../lib/applicantInputs';

/**
 * The engine's base URL from VITE_API_BASE_URL (build time), else the local engine. A bare host
 * gets https://, and a bare Render service name (no dot, as render.yaml's `host` property supplies
 * it, e.g. `credit-risk-api-u9u7`) becomes its public `<name>.onrender.com`.
 */
export function resolveApiBaseUrl(value) {
  const url = (value ?? '').trim().replace(/\/+$/, '');
  if (!url) return 'http://localhost:8000';
  if (url.includes('://')) return url;
  return `https://${url.includes('.') ? url : `${url}.onrender.com`}`;
}

export const API_BASE_URL = resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL);

export class ApiError extends Error {
  constructor(message, status, body = null, { engineOnline = false } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
    this.engineOnline = engineOnline;
  }

  /** True only when the engine itself is down, not when one request failed opaquely. */
  get unreachable() {
    return this.status === 0 && !this.engineOnline;
  }
}

/** Every request outcome doubles as a liveness signal for the status indicator. */
export const ENGINE_EVENT = 'crw:engine';
/** Dispatched after an underwriter decision is recorded, so live counts refresh. */
export const REVIEWS_EVENT = 'crw:reviews';
function reportEngine(state) {
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent(ENGINE_EVENT, { detail: state }));
}

async function engineIsOnline() {
  try {
    return (await fetch(`${API_BASE_URL}/health`)).ok;
  } catch {
    return false;
  }
}

async function request(path, { method = 'GET', payload, signal, fallbackMessage } = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: payload === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: payload === undefined ? undefined : JSON.stringify(payload),
      signal,
    });
  } catch (error) {
    if (error?.name === 'AbortError') throw error;
    // A browser cannot distinguish "server down" from an unhandled server error whose
    // response lacks CORS headers. Ask /health to tell the two apart.
    if (await engineIsOnline()) {
      reportEngine('online');
      throw new ApiError(
        'The engine is online, but this request failed without a readable response (usually an unhandled server error).',
        0,
        null,
        { engineOnline: true },
      );
    }
    reportEngine('offline');
    throw new ApiError(`Can't reach the decision engine at ${API_BASE_URL}.`, 0);
  }
  reportEngine('online');
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const message = body?.detail ? parseApiError(response.status, body) : fallbackMessage ?? `Request failed (${response.status})`;
    throw new ApiError(message, response.status, body);
  }
  return response.json();
}

export function assess(applicant, { source, ...options } = {}) {
  // source: 'tour' marks the guided-tour demo case, which the ledger's aggregates leave out.
  return request(source ? `/assess?source=${encodeURIComponent(source)}` : '/assess', { method: 'POST', payload: applicant, ...options });
}

export function simulate(payload, options = {}) {
  return request('/assess/simulate', { method: 'POST', payload, ...options });
}

export function counterfactual(payload, options = {}) {
  return request('/assess/counterfactual', { method: 'POST', payload, ...options });
}

export function getHistory({ decision = '', limit = 30, offset = 0, reviewStatus = '', sort = '', q = '', ambiguous = false } = {}, options = {}) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (q) params.set('q', q);
  if (offset) params.set('offset', String(offset));
  if (decision) params.set('decision', decision);
  if (reviewStatus) params.set('review_status', reviewStatus);
  if (sort) params.set('sort', sort);
  if (ambiguous) params.set('ambiguous', 'true');
  return request(`/history?${params}`, { ...options, fallbackMessage: 'Failed to load history' });
}

/** Record the underwriter's decision. The model's audit record is never modified. */
export function createReview(assessmentId, review, options = {}) {
  return request(`/history/${encodeURIComponent(assessmentId)}/review`, {
    method: 'POST',
    payload: review,
    ...options,
    fallbackMessage: 'Failed to record the review',
  });
}

/**
 * The decision policy in force: version, PD thresholds and hard rules (GET /policy).
 * Read-only, nothing is recorded.
 */
export function getPolicy(options = {}) {
  return request('/policy', { ...options, fallbackMessage: 'Failed to load the decision policy' });
}

/** Served (illustrative) pricing assumptions. */
export function getPricingPolicy(options = {}) {
  return request('/pricing/policy', { ...options, fallbackMessage: 'Failed to load the pricing assumptions' });
}

/** Break-even and suggested rate at the requested (or given) terms. Not recorded. */
export function price(payload, options = {}) {
  return request('/assess/price', { method: 'POST', payload, ...options });
}

/** Priced counteroffers that change only the loan amount and term. Not recorded. */
export function findCounteroffers(payload, options = {}) {
  return request('/assess/counteroffers', { method: 'POST', payload, ...options });
}

/** The decision across a grid of loan amounts and terms, with the closest approval. Not recorded. */
export function riskMap(payload, options = {}) {
  return request('/assess/risk-map', { method: 'POST', payload, ...options });
}

/** Issue one counteroffer on a case; the server re-prices it before recording. */
export function issueCounteroffer(assessmentId, offer, options = {}) {
  return request(`/history/${encodeURIComponent(assessmentId)}/counteroffer`, {
    method: 'POST',
    payload: offer,
    ...options,
    fallbackMessage: 'Failed to issue the counteroffer',
  });
}

export function getReviewSummary(options = {}) {
  return request('/reviews/summary', { ...options, fallbackMessage: 'Failed to load the review summary' });
}

export function getRecentReviews({ limit = 10 } = {}, options = {}) {
  return request(`/reviews?limit=${limit}`, { ...options, fallbackMessage: 'Failed to load recent reviews' });
}

export function getAssessment(assessmentId, options = {}) {
  return request(`/history/${encodeURIComponent(assessmentId)}`, {
    ...options,
    fallbackMessage: `Failed to fetch detail for ${assessmentId}`,
  });
}

export function getHealth(options = {}) {
  return request('/health', options);
}

/** Readiness reloads and dry-runs the champion bundle server-side: call on demand, never poll. */
export async function getReadiness(options = {}) {
  try {
    return await request('/readiness', options);
  } catch (error) {
    // 503 carries the readiness report in its body; surface it as data, not as a failure.
    if (error instanceof ApiError && error.status === 503 && error.body?.status) return error.body;
    throw error;
  }
}

export function getChampion(options = {}) {
  return request('/mlops/champion', options);
}

/** Drift of the most recent recorded assessments against the reference population. */
export function getMonitoringSummary({ window = 500 } = {}, options = {}) {
  return request(`/monitoring/summary?window=${window}`, { ...options, fallbackMessage: 'Failed to load monitoring' });
}

/** Champion vs the shadow-scored challenger: offline evidence and live agreement. */
export function getShadowSummary({ window = 1000 } = {}, options = {}) {
  return request(`/mlops/shadow/summary?window=${window}`, { ...options, fallbackMessage: 'Failed to load the challenger comparison' });
}

/** Whether the AI features are on, the model, and the guide's suggested questions. */
export function getAiStatus(options = {}) {
  return request('/ai/status', { ...options, fallbackMessage: 'Failed to read the AI status' });
}

/** Ask the project guide; `messages` is the conversation so far, ending with the question. */
export function askGuide(messages, options = {}) {
  return request('/ai/guide', { method: 'POST', payload: { messages }, ...options, fallbackMessage: 'The guide could not answer' });
}

/** Draft and record the applicant letter for a declined or counteroffered case. */
export function draftLetter(assessmentId, { useAi = true } = {}, options = {}) {
  return request(`/history/${encodeURIComponent(assessmentId)}/letter`, {
    method: 'POST',
    payload: { use_ai: useAi },
    ...options,
    fallbackMessage: 'Failed to draft the letter',
  });
}

/** Read a plain-text description of an applicant into form fields. Nothing is recorded. */
export function fillApplication(text, options = {}) {
  return request('/ai/fill-form', { method: 'POST', payload: { text }, ...options, fallbackMessage: 'Could not read that description' });
}
