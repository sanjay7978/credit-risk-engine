/**
 * Thin client for the credit-risk decision engine API.
 *
 * Error messages intentionally match what the UI showed before this module existed:
 * POST endpoints surface `parseApiError(status, body)`, and the history endpoints keep
 * their original fixed messages. Network failures propagate unchanged.
 */

import { parseApiError } from '../phase6Helpers';

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export class ApiError extends Error {
  constructor(message, status, body = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
  }
}

async function postJson(path, payload, { signal } = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok) {
    const errData = await response.json().catch(() => ({}));
    throw new ApiError(parseApiError(response.status, errData), response.status, errData);
  }
  return response.json();
}

export function assess(applicant, options) {
  return postJson('/assess', applicant, options);
}

export function simulate(payload, options) {
  return postJson('/assess/simulate', payload, options);
}

export function counterfactual(payload, options) {
  return postJson('/assess/counterfactual', payload, options);
}

export async function getHistory({ decision = '', limit = 30 } = {}, { signal } = {}) {
  let url = `${API_BASE_URL}/history?limit=${limit}`;
  if (decision) {
    url += `&decision=${encodeURIComponent(decision)}`;
  }
  const response = await fetch(url, { signal });
  if (!response.ok) {
    throw new ApiError(`Failed to load history (${response.status})`, response.status);
  }
  return response.json();
}

export async function getAssessment(assessmentId, { signal } = {}) {
  const response = await fetch(`${API_BASE_URL}/history/${assessmentId}`, { signal });
  if (!response.ok) {
    throw new ApiError(`Failed to fetch detail for ${assessmentId}`, response.status);
  }
  return response.json();
}
