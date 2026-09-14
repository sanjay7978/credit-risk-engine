/**
 * Phase 6 What-If Simulator & Counterfactual Explanation Client Helpers
 *
 * Provides request builders, response parsers, input validation, and
 * counterfactual-to-simulator mapping aligned with FastAPI Pydantic schemas.
 */

/**
 * Validate What-If scenario inputs against actionable domain bounds.
 * @param {object} inputs
 * @returns {string|null} Error message or null if valid.
 */
export function validateWhatIfInputs({ credit, income, annuity, empYears, goodsPrice }) {
  if (credit !== '' && credit !== undefined && Number(credit) <= 0) {
    return 'Loan credit (AMT_CREDIT) must be greater than zero.';
  }
  if (income !== '' && income !== undefined && Number(income) <= 0) {
    return 'Annual income (AMT_INCOME_TOTAL) must be greater than zero.';
  }
  if (annuity !== '' && annuity !== undefined && Number(annuity) < 0) {
    return 'Loan annuity (AMT_ANNUITY) must be non-negative.';
  }
  if (empYears !== '' && empYears !== undefined && Number(empYears) < 0) {
    return 'Employment years must be non-negative.';
  }
  if (goodsPrice !== '' && goodsPrice !== undefined && Number(goodsPrice) < 0) {
    return 'Goods price (AMT_GOODS_PRICE) must be non-negative.';
  }
  return null;
}

/**
 * Build request payload for POST /assess/simulate.
 * Must match backend SimulationRequest: { applicant, modifications }.
 */
export function buildSimulatePayload(formData, whatIfInputs) {
  const modifications = {};
  if (whatIfInputs.credit !== '' && whatIfInputs.credit !== undefined && Number(whatIfInputs.credit) !== formData.AMT_CREDIT) {
    modifications.AMT_CREDIT = Number(whatIfInputs.credit);
  }
  if (whatIfInputs.income !== '' && whatIfInputs.income !== undefined && Number(whatIfInputs.income) !== formData.AMT_INCOME_TOTAL) {
    modifications.AMT_INCOME_TOTAL = Number(whatIfInputs.income);
  }
  if (whatIfInputs.annuity !== '' && whatIfInputs.annuity !== undefined && Number(whatIfInputs.annuity) !== formData.AMT_ANNUITY) {
    modifications.AMT_ANNUITY = Number(whatIfInputs.annuity);
  }
  if (whatIfInputs.goodsPrice !== '' && whatIfInputs.goodsPrice !== undefined && Number(whatIfInputs.goodsPrice) !== formData.AMT_GOODS_PRICE) {
    modifications.AMT_GOODS_PRICE = Number(whatIfInputs.goodsPrice);
  }
  if (whatIfInputs.empYears !== '' && whatIfInputs.empYears !== undefined) {
    const origYears = formData.DAYS_EMPLOYED ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25) : 0;
    if (Math.abs(Number(whatIfInputs.empYears) - origYears) > 0.01) {
      modifications.employment_years = Number(whatIfInputs.empYears);
    }
  }

  return {
    applicant: formData,
    modifications,
  };
}

/**
 * Build request payload for POST /assess/counterfactual.
 * Must match backend CounterfactualRequest: { applicant, target_decision }.
 */
export function buildCounterfactualPayload(formData, targetDecision) {
  return {
    applicant: formData,
    target_decision: targetDecision,
  };
}

/**
 * Format API error messages cleanly from FastAPI/Pydantic details.
 */
export function parseApiError(status, errData) {
  let errorMsg = `Request failed (${status})`;
  if (errData && errData.detail) {
    if (Array.isArray(errData.detail)) {
      errorMsg = errData.detail
        .map((d) => (d.msg ? (d.loc ? `${d.loc.join('.')}: ${d.msg}` : d.msg) : JSON.stringify(d)))
        .join(', ');
    } else {
      errorMsg = String(errData.detail);
    }
  }
  return errorMsg;
}

/**
 * Extract counterfactual changes and map them to What-If input controls and payload modifications.
 */
export function extractCounterfactualModifications(cfResult) {
  if (!cfResult || cfResult.status !== 'scenario_found' || !Array.isArray(cfResult.changes)) {
    return { controls: {}, modifications: {} };
  }

  const controls = {};
  const modifications = {};

  for (const item of cfResult.changes) {
    if (item.feature === 'AMT_CREDIT') {
      controls.credit = item.new_value;
      modifications.AMT_CREDIT = Number(item.new_value);
    } else if (item.feature === 'AMT_INCOME_TOTAL') {
      controls.income = item.new_value;
      modifications.AMT_INCOME_TOTAL = Number(item.new_value);
    } else if (item.feature === 'AMT_ANNUITY') {
      controls.annuity = item.new_value;
      modifications.AMT_ANNUITY = Number(item.new_value);
    } else if (item.feature === 'AMT_GOODS_PRICE') {
      controls.goodsPrice = item.new_value;
      modifications.AMT_GOODS_PRICE = Number(item.new_value);
    } else if (item.feature === 'employment_years') {
      controls.empYears = Number(item.new_value);
      modifications.employment_years = Number(item.new_value);
    } else if (item.feature === 'DAYS_EMPLOYED') {
      const empY = item.new_value ? Math.max(0, -item.new_value / 365.25) : 0;
      controls.empYears = Number(empY.toFixed(2));
      modifications.DAYS_EMPLOYED = Number(item.new_value);
    }
  }

  return { controls, modifications };
}

/**
 * Deterministically compute derived financial ratios for original and scenario values.
 */
export function calculateDerivedRatios(formData, whatIfInputs) {
  const origCredit = Number(formData.AMT_CREDIT);
  const origIncome = Number(formData.AMT_INCOME_TOTAL);
  const origAnnuity = Number(formData.AMT_ANNUITY);
  const origGoods = formData.AMT_GOODS_PRICE ? Number(formData.AMT_GOODS_PRICE) : null;

  const scenCredit = whatIfInputs.credit !== '' && whatIfInputs.credit !== undefined ? Number(whatIfInputs.credit) : origCredit;
  const scenIncome = whatIfInputs.income !== '' && whatIfInputs.income !== undefined ? Number(whatIfInputs.income) : origIncome;
  const scenAnnuity = whatIfInputs.annuity !== '' && whatIfInputs.annuity !== undefined ? Number(whatIfInputs.annuity) : origAnnuity;
  const scenGoods = whatIfInputs.goodsPrice !== '' && whatIfInputs.goodsPrice !== undefined ? Number(whatIfInputs.goodsPrice) : origGoods;

  return {
    creditToIncome: {
      original: origIncome > 0 ? (origCredit / origIncome).toFixed(2) : 'N/A',
      scenario: scenIncome > 0 ? (scenCredit / scenIncome).toFixed(2) : 'N/A',
    },
    annuityToIncome: {
      original: origIncome > 0 ? ((origAnnuity / origIncome) * 100).toFixed(1) : 'N/A',
      scenario: scenIncome > 0 ? ((scenAnnuity / scenIncome) * 100).toFixed(1) : 'N/A',
    },
    goodsToCredit: {
      original: origCredit > 0 && origGoods !== null ? (origGoods / origCredit).toFixed(2) : 'N/A',
      scenario: scenCredit > 0 && scenGoods !== null ? (scenGoods / scenCredit).toFixed(2) : 'N/A',
    },
  };
}
