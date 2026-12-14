/**
 * Scenario-lab input mapping. Values follow buildSimulatePayload's contract
 * (src/lib/applicantInputs.js): '' means "not adjustable / not sent", any other value is compared
 * with the submitted application to decide whether it is a modification.
 */

import { isNotEmployed } from './applicant';

const present = (v) => v !== null && v !== undefined && v !== '';

/** Slider starting values that exactly equal the submitted application (no phantom changes). */
export function baselineInputs(applicant) {
  return {
    credit: Number(applicant.AMT_CREDIT),
    income: Number(applicant.AMT_INCOME_TOTAL),
    annuity: present(applicant.AMT_ANNUITY) ? Number(applicant.AMT_ANNUITY) : '',
    goodsPrice: present(applicant.AMT_GOODS_PRICE) ? Number(applicant.AMT_GOODS_PRICE) : '',
    // Unrounded: buildSimulatePayload treats a > 0.01 yr difference as a change.
    empYears: isNotEmployed(applicant) || !present(applicant.DAYS_EMPLOYED)
      ? ''
      : Math.max(0, -Number(applicant.DAYS_EMPLOYED) / 365.25),
  };
}

/**
 * Inputs implied by a counterfactual result. The search caps goods price at the new credit
 * amount whenever it lowers credit (src/counterfactual.py) without listing that change, so
 * the same cap is applied here; otherwise replaying the scenario would not reproduce the
 * counterfactual's PD.
 */
export function inputsFromCounterfactual(base, changes) {
  const next = { ...base };
  for (const change of changes) {
    const value = Number(change.new_value);
    if (change.feature === 'AMT_CREDIT') {
      next.credit = value;
      if (base.goodsPrice !== '') next.goodsPrice = Math.min(base.goodsPrice, value);
    }
    if (change.feature === 'AMT_INCOME_TOTAL') next.income = value;
    if (change.feature === 'AMT_ANNUITY') next.annuity = value;
    if (change.feature === 'employment_years') next.empYears = value;
  }
  return next;
}

/**
 * Inputs for one risk-map cell: the amount, its payment, and the goods price capped at the
 * amount (src/pricing.py _terms_row), so the scenario scores exactly what the cell scored.
 */
export function inputsFromTerms(base, terms) {
  const amount = Number(terms.amount);
  return {
    credit: amount,
    annuity: Number(terms.payment),
    goodsPrice: base.goodsPrice === '' ? amount : Math.min(base.goodsPrice, amount),
  };
}

/** Normalize /assess/simulate changes for <ScenarioDelta>. */
export function toDeltaChanges(changes) {
  return changes.map((change) => {
    const from = Number(change.original_value);
    const to = Number(change.scenario_value ?? change.new_value);
    const pct = change.pct_change ?? (Number.isFinite(from) && from !== 0 ? ((to - from) / from) * 100 : null);
    return { feature: change.feature, original_value: from, new_value: to, pct_change: pct };
  });
}
