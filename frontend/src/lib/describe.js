/**
 * "Describe the applicant": turning the server's verified extraction (POST /ai/fill-form)
 * into form state. The server has already checked every value; this only places them in the
 * form, says which ones came from the text, and says honestly what is still unknown.
 */

import { formatAmount } from './format';
import { SENTINEL_DAYS_EMPLOYED, daysEmployedToYears } from './applicantInputs';

export const MAX_DESCRIPTION_CHARS = 1500;

export const EXAMPLES = [
  {
    label: 'Salaried nurse',
    text: 'Maria is a nurse at a city hospital and works for a salary. She earns 3,500 a month, has been there 3 years, rents a flat and has two children. She would like a 300k cash loan.',
  },
  {
    label: 'Retired driver',
    text: 'Raj is a retired driver on a pension of 18,000 a month. He owns his house and a 9 year old car and has no children. He wants a revolving loan of 80,000 to buy a TV that costs 75,000.',
  },
];

/** Where each field lives in the form, so the result can say what it means and where to fix it. */
export const FIELDS = {
  CNT_FAM_MEMBERS: { label: 'Household size', step: 1, format: (v) => String(v) },
  CNT_CHILDREN: { label: 'Children', step: 1, format: (v) => String(v) },
  NAME_HOUSING_TYPE: { label: 'Housing', step: 1 },
  FLAG_OWN_REALTY: { label: 'Owns real estate', step: 1, format: (v) => (v === 'Y' ? 'Yes' : 'No') },
  FLAG_OWN_CAR: { label: 'Owns a car', step: 1, format: (v) => (v === 'Y' ? 'Yes' : 'No') },
  OWN_CAR_AGE: { label: 'Car age', step: 1, format: (v) => `${v} yrs` },
  AMT_INCOME_TOTAL: { label: 'Annual income', step: 2, format: formatAmount },
  NAME_INCOME_TYPE: { label: 'Income type', step: 2 },
  OCCUPATION_TYPE: { label: 'Occupation', step: 2 },
  ORGANIZATION_TYPE: { label: 'Employer type', step: 2 },
  DAYS_EMPLOYED: {
    label: 'Employment length',
    step: 2,
    format: (v) => (Number(v) === SENTINEL_DAYS_EMPLOYED ? 'Not employed / pensioner' : `${daysEmployedToYears(v)} yrs`),
  },
  NAME_CONTRACT_TYPE: { label: 'Contract type', step: 3 },
  AMT_CREDIT: { label: 'Credit amount', step: 3, format: formatAmount },
  AMT_ANNUITY: { label: 'Annuity (annual)', step: 3, format: formatAmount },
  AMT_GOODS_PRICE: { label: 'Goods price', step: 3, format: formatAmount },
};

const DOCUMENT_FLAGS = Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`FLAG_DOCUMENT_${i + 2}`, i + 2 === 3 ? 1 : 0]));

/**
 * The form before any description: the API's own defaults, with the five values it cannot
 * run without left empty. Nothing from a synthetic sample is carried over.
 */
export const BLANK_APPLICATION = {
  SK_ID_CURR: 100000,
  NAME_CONTRACT_TYPE: null,
  AMT_CREDIT: null,
  AMT_ANNUITY: null,
  AMT_GOODS_PRICE: null,
  AMT_INCOME_TOTAL: null,
  NAME_INCOME_TYPE: null,
  OCCUPATION_TYPE: null,
  ORGANIZATION_TYPE: 'Business Entity Type 3',
  DAYS_EMPLOYED: null,
  CNT_CHILDREN: 0,
  CNT_FAM_MEMBERS: 1,
  FLAG_OWN_CAR: 'N',
  OWN_CAR_AGE: null,
  FLAG_OWN_REALTY: 'Y',
  NAME_HOUSING_TYPE: 'House / apartment',
  NAME_TYPE_SUITE: 'Unaccompanied',
  WEEKDAY_APPR_PROCESS_START: 'MONDAY',
  HOUR_APPR_PROCESS_START: 10,
  REGION_POPULATION_RELATIVE: 0.02,
  DAYS_LAST_PHONE_CHANGE: 0,
  FLAG_EMP_PHONE: 1,
  FLAG_WORK_PHONE: 0,
  FLAG_PHONE: 0,
  FLAG_EMAIL: 0,
  ...DOCUMENT_FLAGS,
  AMT_REQ_CREDIT_BUREAU_HOUR: 0,
  AMT_REQ_CREDIT_BUREAU_DAY: 0,
  AMT_REQ_CREDIT_BUREAU_WEEK: 0,
  AMT_REQ_CREDIT_BUREAU_MON: 0,
  AMT_REQ_CREDIT_BUREAU_QRT: 0,
  AMT_REQ_CREDIT_BUREAU_YEAR: 0,
};

// Fields the form always shows a value for. When the text doesn't state one, the API's default
// is used, and the result says so instead of passing it off as something the text said.
const DEFAULTED = ['CNT_FAM_MEMBERS', 'CNT_CHILDREN', 'NAME_HOUSING_TYPE', 'FLAG_OWN_REALTY', 'FLAG_OWN_CAR', 'ORGANIZATION_TYPE'];

export function displayValue(name, value) {
  const format = FIELDS[name]?.format;
  return format ? format(value) : String(value);
}

/** The form state for a verified extraction, and what the result panel should say. */
export function applyFill(result) {
  const data = { ...BLANK_APPLICATION, ...result.fields };
  const filled = Object.keys(result.fields).filter((name) => FIELDS[name]);
  const understood = filled.map((name) => ({
    name,
    label: FIELDS[name].label,
    value: displayValue(name, result.fields[name]),
    evidence: result.evidence?.[name] ?? '',
  }));
  const defaulted = DEFAULTED.filter((name) => !(name in result.fields)).map((name) => ({
    name,
    label: FIELDS[name].label,
    value: displayValue(name, BLANK_APPLICATION[name]),
    step: FIELDS[name].step,
  }));
  const missing = (result.missing_required ?? []).map((name) => ({ name, label: FIELDS[name]?.label ?? name, step: FIELDS[name]?.step ?? 1 }));
  return {
    data,
    filled,
    understood,
    defaulted,
    missing,
    ignored: result.ignored ?? [],
    dropped: (result.dropped ?? []).map((d) => ({ ...d, label: FIELDS[d.field]?.label ?? d.field })),
    notes: result.notes ?? [],
    firstGapStep: missing.length ? Math.min(...missing.map((m) => m.step)) : null,
  };
}
