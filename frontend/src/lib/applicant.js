/**
 * Display model for a submitted application (the audit record's applicant_data).
 * Every row reads a real submitted field; missing values say so instead of guessing.
 */

import { formatAmount } from './format';
import { categoryLabel } from './vocab';
import { historySections } from './history';

const SENTINEL_DAYS_EMPLOYED = 365243;
const NOT_PROVIDED = 'Not provided';

const yesNo = (v) => (v === 'Y' || Number(v) === 1 ? 'Yes' : v === 'N' || Number(v) === 0 ? 'No' : String(v));
const years = (days) => `${(Math.abs(Number(days)) / 365.25).toFixed(1)} yrs`;

const SECTIONS = [
  {
    title: 'Household',
    rows: [
      ['Household size', 'CNT_FAM_MEMBERS', (v) => String(Number(v))],
      ['Children', 'CNT_CHILDREN', (v) => String(Number(v))],
      ['Housing', 'NAME_HOUSING_TYPE'],
      ['Owns real estate', 'FLAG_OWN_REALTY', yesNo],
      ['Owns a car', 'FLAG_OWN_CAR', yesNo],
      ['Car age', 'OWN_CAR_AGE', (v) => `${Number(v)} yrs`],
      ['Accompanied by', 'NAME_TYPE_SUITE'],
    ],
  },
  {
    title: 'Income & employment',
    rows: [
      ['Annual income', 'AMT_INCOME_TOTAL', formatAmount],
      ['Income type', 'NAME_INCOME_TYPE'],
      ['Occupation', 'OCCUPATION_TYPE', categoryLabel],
      ['Employer type', 'ORGANIZATION_TYPE', categoryLabel],
      [
        'Employment length',
        'DAYS_EMPLOYED',
        (v) => (Number(v) === SENTINEL_DAYS_EMPLOYED ? 'Not employed / pensioner' : years(v)),
      ],
    ],
  },
  {
    title: 'Loan',
    rows: [
      ['Contract type', 'NAME_CONTRACT_TYPE'],
      ['Credit amount', 'AMT_CREDIT', formatAmount],
      ['Monthly repayment', 'AMT_ANNUITY', formatAmount],
      ['Goods price', 'AMT_GOODS_PRICE', formatAmount],
      ['Application', 'WEEKDAY_APPR_PROCESS_START', (v, a) => `${String(v).charAt(0)}${String(v).slice(1).toLowerCase()}${a.HOUR_APPR_PROCESS_START != null ? `, ${String(a.HOUR_APPR_PROCESS_START).padStart(2, '0')}:00` : ''}`],
    ],
  },
  {
    title: 'Contact & bureau',
    rows: [
      ['Last phone change', 'DAYS_LAST_PHONE_CHANGE', (v) => (Number(v) === 0 ? 'Same day' : `${Math.abs(Number(v))} days before application`)],
      ['Employer phone', 'FLAG_EMP_PHONE', yesNo],
      ['Work phone', 'FLAG_WORK_PHONE', yesNo],
      ['Home phone', 'FLAG_PHONE', yesNo],
      ['Email', 'FLAG_EMAIL', yesNo],
      ['Bureau enquiries, last year', 'AMT_REQ_CREDIT_BUREAU_YEAR', (v) => String(Number(v))],
      ['Bureau enquiries, last quarter', 'AMT_REQ_CREDIT_BUREAU_QRT', (v) => String(Number(v))],
      ['Region population (relative)', 'REGION_POPULATION_RELATIVE', (v) => Number(v).toPrecision(3)],
    ],
  },
];

function isMissing(v) {
  return v === null || v === undefined || v === '';
}

export function applicantSections(applicant = {}) {
  const sections = SECTIONS.map((section) => ({
    title: section.title,
    rows: section.rows.map(([label, key, format]) => {
      const raw = applicant[key];
      return {
        key,
        label,
        value: isMissing(raw) ? NOT_PROVIDED : format ? format(raw, applicant) : String(raw),
        missing: isMissing(raw),
      };
    }),
  }));
  return [...sections, ...historySections(applicant)];
}

/** Documents submitted (FLAG_DOCUMENT_n = 1), e.g. ["Document 3"]. */
export function submittedDocuments(applicant = {}) {
  return Object.keys(applicant)
    .filter((key) => key.startsWith('FLAG_DOCUMENT_') && Number(applicant[key]) === 1)
    .map((key) => `Document ${key.replace('FLAG_DOCUMENT_', '')}`)
    .sort((a, b) => Number(a.split(' ')[1]) - Number(b.split(' ')[1]));
}

export function isNotEmployed(applicant = {}) {
  return Number(applicant.DAYS_EMPLOYED) === SENTINEL_DAYS_EMPLOYED;
}
