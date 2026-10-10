/**
 * The optional credit-history summary sent with an application (src/history.py HISTORY_FEATURES).
 *
 * Only the challenger model (feature pipeline v2) reads these fields; the champion ignores them.
 * Shares and ratios travel as fractions (0.25) and are edited as percentages (25%). An empty
 * field means "not known", which is different from a count of 0 ("checked, none on file").
 */

import { formatAmount } from './format';

const share = { unit: '%', scale: 100, step: 1 };

export const HISTORY_GROUPS = [
  {
    title: 'Credit bureau',
    fields: [
      { key: 'bureau_loans', label: 'Credit bureau loans', hint: 'Loans the bureau reports, any status.', kind: 'count', step: 1 },
      { key: 'bureau_active_loans', label: 'Active bureau loans', kind: 'count', step: 1 },
      { key: 'bureau_debt_to_credit', label: 'Debt to credit on active loans', hint: 'Outstanding debt ÷ total credit of active loans.', kind: 'share', ...share, max: 10 },
      { key: 'bureau_max_days_overdue', label: 'Worst days overdue', kind: 'days', unit: 'days', step: 1 },
      { key: 'bureau_overdue_amount', label: 'Amount overdue', kind: 'amount', step: 100 },
      { key: 'bureau_years_since_last_credit', label: 'Time since last bureau credit', kind: 'years', unit: 'yrs', step: 0.1, max: 30 },
    ],
  },
  {
    title: 'Previous applications',
    fields: [
      { key: 'prev_applications', label: 'Previous applications', hint: 'Earlier applications with this lender.', kind: 'count', step: 1 },
      { key: 'prev_refused_share', label: 'Share refused', kind: 'share', ...share, max: 1 },
      { key: 'prev_years_since_last_decision', label: 'Time since last decision', kind: 'years', unit: 'yrs', step: 0.1, max: 30 },
    ],
  },
  {
    title: 'Repayment history',
    fields: [
      { key: 'inst_late_share', label: 'Instalments paid late', hint: 'Paid after the due date ÷ all instalment payments.', kind: 'share', ...share, max: 1 },
      { key: 'inst_mean_days_late', label: 'Average days late', hint: 'On-time payments count as 0.', kind: 'days', unit: 'days', step: 0.1 },
      { key: 'inst_underpaid_share', label: 'Instalments underpaid', kind: 'share', ...share, max: 1 },
      { key: 'pos_max_days_past_due', label: 'Worst days past due, POS loans', kind: 'days', unit: 'days', step: 1 },
    ],
  },
  {
    title: 'Credit cards',
    fields: [
      { key: 'cc_mean_utilisation', label: 'Average card utilisation', hint: 'Average balance ÷ credit limit.', kind: 'share', ...share, max: 10 },
      { key: 'cc_max_days_past_due', label: 'Worst days past due, cards', kind: 'days', unit: 'days', step: 1 },
    ],
  },
];

export const HISTORY_FIELDS = HISTORY_GROUPS.flatMap((group) => group.fields);
export const HISTORY_KEYS = HISTORY_FIELDS.map((field) => field.key);
const BY_KEY = Object.fromEntries(HISTORY_FIELDS.map((field) => [field.key, field]));
const COUNT_KEYS = ['bureau_loans', 'bureau_active_loans', 'prev_applications'];

function isMissing(value) {
  return value === null || value === undefined || value === '' || Number.isNaN(value);
}

/** Model value (fraction) -> form value (percent), and back. */
export function toFormValue(key, value) {
  if (isMissing(value)) return null;
  const scale = BY_KEY[key]?.scale ?? 1;
  return Math.round(Number(value) * scale * 1e6) / 1e6;
}

export function fromFormValue(key, value) {
  if (isMissing(value)) return null;
  const scale = BY_KEY[key]?.scale ?? 1;
  return Number(value) / scale;
}

/** "Checked, nothing on file": zero counts, everything else unknown. */
export function noRecordsHistory() {
  return Object.fromEntries(COUNT_KEYS.map((key) => [key, 0]));
}

/** The history fields actually provided (non-empty), in model units. */
export function providedHistory(applicant = {}) {
  return Object.fromEntries(HISTORY_KEYS.filter((key) => !isMissing(applicant[key])).map((key) => [key, Number(applicant[key])]));
}

export function hasHistory(applicant = {}) {
  return Object.keys(providedHistory(applicant)).length > 0;
}

/** Field errors for the history step (model units). Empty fields are always valid. */
export function validateHistory(history = {}) {
  const errors = {};
  for (const field of HISTORY_FIELDS) {
    const value = history[field.key];
    if (isMissing(value)) continue;
    const n = Number(value);
    if (!Number.isFinite(n) || n < 0) {
      errors[field.key] = 'Must be zero or more.';
    } else if (field.max != null && n > field.max) {
      errors[field.key] = field.scale ? `Must be at most ${field.max * field.scale}%.` : `Must be at most ${field.max}.`;
    } else if (field.kind === 'count' && !Number.isInteger(n)) {
      errors[field.key] = 'Must be a whole number.';
    }
  }
  if (!errors.bureau_active_loans && !isMissing(history.bureau_active_loans) && !isMissing(history.bureau_loans)
    && Number(history.bureau_active_loans) > Number(history.bureau_loans)) {
    errors.bureau_active_loans = 'Cannot exceed the number of bureau loans.';
  }
  return errors;
}

/** Display a model-unit value, e.g. 0.25 -> "25%", 3.2 -> "3.2 yrs". */
export function formatHistoryValue(key, value) {
  if (isMissing(value)) return null;
  const field = BY_KEY[key];
  const n = Number(value);
  if (!field) return String(n);
  switch (field.kind) {
    case 'share': return `${(n * 100).toFixed(n * 100 >= 10 || Number.isInteger(n * 100) ? 0 : 1)}%`;
    case 'amount': return formatAmount(n);
    case 'years': return `${n.toFixed(1)} yrs`;
    case 'days': return `${Number.isInteger(n) ? n : n.toFixed(1)} days`;
    default: return String(n);
  }
}

export function historyLabel(key) {
  return BY_KEY[key]?.label ?? null;
}

/** The "Credit history" record section, only when some of the summary was provided. */
export function historySections(applicant = {}) {
  if (!hasHistory(applicant)) return [];
  return [{
    title: 'Credit history',
    rows: HISTORY_FIELDS.map((field) => {
      const value = formatHistoryValue(field.key, applicant[field.key]);
      return { key: field.key, label: field.label, value: value ?? 'Not provided', missing: value === null };
    }),
  }];
}
