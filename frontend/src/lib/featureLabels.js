/**
 * Human-readable descriptions of model explanation features.
 *
 * Rule: never fabricate an applicant value. A value is shown only when the explanation
 * feature maps directly to a submitted applicant input.
 *  - raw:      the feature IS an applicant input (src/features.py RAW_FEATURES) -> show it.
 *  - derived:  engineered in src/features.py -> tagged "Derived", no value shown.
 *  - category: a one-hot indicator ("NAME_INCOME_TYPE_Working") -> show the indicator's
 *              category and whether the applicant's submitted category matches it.
 *  - unmapped: anything else -> technical name only, no value.
 */

import { formatAmount } from './format';
import { HISTORY_FIELDS, formatHistoryValue } from './history';

// Categorical inputs that the preprocessing pipeline one-hot encodes (string columns in
// RAW_FEATURES). Longest names first so prefix matching is unambiguous.
const CATEGORICAL_COLUMNS = {
  WEEKDAY_APPR_PROCESS_START: 'Application weekday',
  NAME_CONTRACT_TYPE: 'Contract type',
  NAME_HOUSING_TYPE: 'Housing situation',
  ORGANIZATION_TYPE: 'Employer organization type',
  NAME_INCOME_TYPE: 'Income type',
  OCCUPATION_TYPE: 'Occupation',
  NAME_TYPE_SUITE: 'Accompanied by',
  FLAG_OWN_REALTY: 'Owns real estate',
  FLAG_OWN_CAR: 'Owns a car',
};
const CATEGORICAL_PREFIXES = Object.keys(CATEGORICAL_COLUMNS).sort((a, b) => b.length - a.length);

const YES_NO_CATEGORIES = { Y: 'Yes', N: 'No' };

const amount = (v) => formatAmount(v);
const count = (v) => String(Number(v));
const yesNo = (v) => (Number(v) === 1 ? 'Yes' : 'No');
const submitted = (v) => (Number(v) === 1 ? 'Submitted' : 'Not submitted');

const RAW = {
  AMT_INCOME_TOTAL: { label: 'Annual income', format: amount },
  AMT_CREDIT: { label: 'Credit amount', format: amount },
  AMT_ANNUITY: { label: 'Monthly loan repayment', format: amount },
  AMT_GOODS_PRICE: { label: 'Goods price', format: amount },
  CNT_CHILDREN: { label: 'Number of children', format: count },
  CNT_FAM_MEMBERS: { label: 'Household size', format: count },
  OWN_CAR_AGE: { label: 'Car age', format: (v) => `${Number(v)} yrs` },
  REGION_POPULATION_RELATIVE: {
    label: 'Region population density (relative)',
    format: (v) => Number(v).toPrecision(3),
  },
  HOUR_APPR_PROCESS_START: {
    label: 'Application hour',
    format: (v) => `${String(Number(v)).padStart(2, '0')}:00`,
  },
  DAYS_LAST_PHONE_CHANGE: {
    label: 'Time since last phone change',
    format: (v) => (Number(v) === 0 ? 'Same day' : `${Math.abs(Number(v))} days`),
  },
  FLAG_EMP_PHONE: { label: 'Employer phone provided', format: yesNo },
  FLAG_WORK_PHONE: { label: 'Work phone provided', format: yesNo },
  FLAG_PHONE: { label: 'Home phone provided', format: yesNo },
  FLAG_EMAIL: { label: 'Email provided', format: yesNo },
  AMT_REQ_CREDIT_BUREAU_HOUR: { label: 'Credit bureau enquiries (last hour)', format: count },
  AMT_REQ_CREDIT_BUREAU_DAY: { label: 'Credit bureau enquiries (last day)', format: count },
  AMT_REQ_CREDIT_BUREAU_WEEK: { label: 'Credit bureau enquiries (last week)', format: count },
  AMT_REQ_CREDIT_BUREAU_MON: { label: 'Credit bureau enquiries (last month)', format: count },
  AMT_REQ_CREDIT_BUREAU_QRT: { label: 'Credit bureau enquiries (last quarter)', format: count },
  AMT_REQ_CREDIT_BUREAU_YEAR: { label: 'Credit bureau enquiries (last year)', format: count },
};
for (let n = 2; n <= 21; n += 1) {
  RAW[`FLAG_DOCUMENT_${n}`] = { label: `Document ${n}`, format: submitted };
}
// The optional credit-history summary (challenger model only): submitted inputs too.
for (const field of HISTORY_FIELDS) {
  RAW[field.key] = { label: field.label, format: (v) => formatHistoryValue(field.key, v) };
}

// Engineered in src/features.py. Values are intentionally not shown in this first pass.
const DERIVED = {
  employment_years: 'Employment length',
  employment_missing: 'Employment length not reported',
  credit_to_income: 'Credit-to-income ratio',
  annuity_to_income: 'Annuity-to-income ratio',
  goods_to_credit: 'Goods-to-credit ratio',
  children_to_family: 'Children-to-household ratio',
};

function isMissing(value) {
  return value === null || value === undefined || value === '' || Number.isNaN(value);
}

function describeCategory(feature, applicant) {
  const column = CATEGORICAL_PREFIXES.find((prefix) => feature.startsWith(`${prefix}_`));
  if (!column) return null;
  const rawCategory = feature.slice(column.length + 1);
  const display = (c) => (column.startsWith('FLAG_OWN_') ? YES_NO_CATEGORIES[c] ?? c : c);
  const applicantValue = applicant?.[column];
  const provided = !isMissing(applicantValue);
  return {
    kind: 'category',
    label: CATEGORICAL_COLUMNS[column],
    column,
    indicatorCategory: display(rawCategory),
    applicantCategory: provided ? display(String(applicantValue)) : null,
    matches: provided ? String(applicantValue) === rawCategory : null,
  };
}

/**
 * Describe one reason code for display.
 *
 * @param {{feature: string, shap_value: number, direction: string}} code
 * @param {Record<string, unknown> | null | undefined} applicant submitted applicant inputs
 */
export function describeDriver(code, applicant) {
  const { feature } = code;
  const base = { feature, contribution: Number(code.shap_value), direction: code.direction };

  if (RAW[feature]) {
    const value = applicant?.[feature];
    if (isMissing(value)) {
      return { ...base, kind: 'raw', label: RAW[feature].label, value: null, valueNote: 'Not provided (imputed by the model)' };
    }
    return { ...base, kind: 'raw', label: RAW[feature].label, value: RAW[feature].format(value), valueNote: null };
  }

  if (DERIVED[feature]) {
    return { ...base, kind: 'derived', label: DERIVED[feature], value: null, valueNote: null };
  }

  const category = describeCategory(feature, applicant);
  if (category) {
    return { ...base, ...category, value: null, valueNote: null };
  }

  return { ...base, kind: 'unmapped', label: feature, value: null, valueNote: null };
}

/** Human label for a feature name (raw input, derived, or categorical indicator). */
export function labelForFeature(feature) {
  if (RAW[feature]) return RAW[feature].label;
  if (DERIVED[feature]) return DERIVED[feature];
  const column = CATEGORICAL_PREFIXES.find((prefix) => feature === prefix || feature.startsWith(`${prefix}_`));
  return column ? CATEGORICAL_COLUMNS[column] : feature;
}
