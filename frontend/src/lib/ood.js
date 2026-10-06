/**
 * Presentation of the advisory out-of-distribution check recorded with each case
 * (src/ood.py). The check compares inputs with the training data. It never changes the PD
 * or the decision, so the UI presents it as a data-quality signal, not a risk signal.
 */

import { formatAmount } from './format';
import { labelForFeature } from './featureLabels';

export const OOD_SEVERITY = {
  NORMAL: { status: 'ok', label: 'Within training range', short: 'In range' },
  MODERATE: { status: 'warn', label: 'Unusual inputs', short: 'Unusual' },
  HIGH: { status: 'error', label: 'Far outside training range', short: 'Far outside' },
};

/** Severity metadata, or null when the case was recorded without a check. */
export function oodMeta(severity) {
  return severity ? OOD_SEVERITY[severity] ?? { status: 'neutral', label: String(severity), short: String(severity) } : null;
}

const RATIO = (v) => `${Number(v).toFixed(2)}×`;
const FORMATS = {
  credit_to_income: RATIO,
  goods_to_credit: RATIO,
  annuity_to_income: (v) => `${(Number(v) * 100).toFixed(1)}%`,
  employment_years: (v) => `${Number(v).toFixed(1)} yrs`,
  DAYS_LAST_PHONE_CHANGE: (v) => `${Math.abs(Math.round(Number(v)))} days`,
  CNT_FAM_MEMBERS: (v) => String(Math.round(Number(v))),
};

/** A feature value in the unit it is measured in (amounts are currency-neutral). */
export function formatFeatureValue(feature, value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  return (FORMATS[feature] ?? formatAmount)(value);
}

/** One flagged input, described for display. */
export function describeOodFlag(flag) {
  const lower = formatFeatureValue(flag.feature, flag.lower_bound);
  const upper = formatFeatureValue(flag.feature, flag.upper_bound);
  return {
    feature: flag.feature,
    label: labelForFeature(flag.feature),
    value: formatFeatureValue(flag.feature, flag.value),
    range: `${lower} – ${upper}`,
    direction: flag.direction === 'BELOW_MINIMUM' ? 'below' : 'above',
  };
}
