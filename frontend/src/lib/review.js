/**
 * Vocabulary for underwriter reviews (backend/reviews.py). A review sits beside the model's
 * recorded assessment; it never replaces it.
 */

export const REVIEW_REASONS = [
  { value: 'INCOME_VERIFIED', label: 'Income or employment verified' },
  { value: 'AFFORDABILITY', label: 'Affordability concern' },
  { value: 'ADDITIONAL_INFORMATION', label: 'Additional information supplied' },
  { value: 'CREDIT_HISTORY', label: 'Credit history checked outside the model' },
  { value: 'DATA_QUALITY', label: 'Application data looked wrong or unusual' },
  { value: 'POLICY_EXCEPTION', label: 'Policy exception approved' },
  { value: 'OTHER', label: 'Other (explained in the note)' },
];

export const REVIEW_OUTCOMES = {
  RESOLVED: { label: 'Resolved', status: 'ok', description: 'An underwriter decided a manual-review case.' },
  CONFIRMED: { label: 'Confirmed', status: 'ok', description: 'The reviewer upheld the policy decision.' },
  LOW_SIDE_OVERRIDE: { label: 'Low-side override', status: 'warn', description: 'Approved although the policy said reject.' },
  HIGH_SIDE_OVERRIDE: { label: 'High-side override', status: 'warn', description: 'Declined although the policy said approve.' },
};

export const NOTE_MIN = 10;
export const NOTE_MAX = 1000;

export function reasonLabel(value) {
  return REVIEW_REASONS.find((reason) => reason.value === value)?.label ?? value;
}

export function outcomeMeta(type) {
  return REVIEW_OUTCOMES[type] ?? { label: String(type), status: 'neutral', description: '' };
}

/** What recording `finalDecision` on a case the policy decided as `modelDecision` would be. */
export function previewOutcome(modelDecision, finalDecision) {
  if (!finalDecision) return null;
  if (modelDecision === 'MANUAL_REVIEW') return 'RESOLVED';
  if (modelDecision === finalDecision) return 'CONFIRMED';
  return finalDecision === 'APPROVE' ? 'LOW_SIDE_OVERRIDE' : 'HIGH_SIDE_OVERRIDE';
}

/** Client-side checks that mirror the API's validation, so errors show before submitting. */
export function validateReview({ finalDecision, reasonCategory, note, reviewer }) {
  const errors = {};
  if (!finalDecision) errors.finalDecision = 'Choose the final decision.';
  if (!reasonCategory) errors.reasonCategory = 'Choose the main reason.';
  const trimmed = (note ?? '').trim();
  if (trimmed.length < NOTE_MIN) errors.note = `Explain what you checked (at least ${NOTE_MIN} characters).`;
  else if (trimmed.length > NOTE_MAX) errors.note = `Keep the note under ${NOTE_MAX} characters.`;
  if ((reviewer ?? '').trim().length < 2) errors.reviewer = 'Enter your name or reviewer ID.';
  return errors;
}
