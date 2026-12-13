/**
 * Phase 6 What-If Simulator & Counterfactual Explanation Client Helpers
 *
 * Provides request builders, response parsers, input validation, unit conversions,
 * and counterfactual-to-simulator mapping aligned with FastAPI Pydantic schemas.
 */

export const SENTINEL_DAYS_EMPLOYED = 365243;

// Same caps as the API (src/validation.py); the API refuses anything above them.
export const MAX_INCOME = 100_000_000;
export const MAX_CREDIT = 100_000_000;
export const MAX_GOODS_PRICE = 100_000_000;
export const MAX_ANNUITY = 10_000_000;
export const MAX_EMPLOYMENT_YEARS = 54;
const MIN_DAYS_EMPLOYED = -20000;
const tooBig = (label, cap) => `${label} can't be more than ${cap.toLocaleString('en-US')}.`;

/**
 * Check if the DAYS_EMPLOYED value represents the Home Credit sentinel
 * for pensioners, students, or applicants without an active employment tenure.
 * @param {number|string|null} days
 * @returns {boolean}
 */
export function isPensionerOrUnemployed(days) {
  return Number(days) === SENTINEL_DAYS_EMPLOYED;
}

/**
 * Convert negative DAYS_EMPLOYED to positive years.
 * Returns null if sentinel 365243 or missing, so UI can display special status.
 * @param {number|null} days
 * @returns {number|null}
 */
export function daysEmployedToYears(days) {
  if (days == null || Number(days) === SENTINEL_DAYS_EMPLOYED) return null;
  if (Number(days) > 0) return null;
  return Number(Math.max(0, -days / 365.25).toFixed(1));
}

/**
 * Convert positive employment years to negative DAYS_EMPLOYED for model input.
 * If isPensioner is true, returns the exact sentinel 365243.
 * @param {number|string|null} years
 * @param {boolean} isPensioner
 * @returns {number}
 */
export function yearsToDaysEmployed(years, isPensioner = false) {
  if (isPensioner) return SENTINEL_DAYS_EMPLOYED;
  if (years == null || years === '' || isNaN(years) || Number(years) <= 0) return 0;
  return -Math.round(Number(years) * 365.25);
}

/**
 * Convert negative DAYS_LAST_PHONE_CHANGE to positive years.
 * @param {number|null} days
 * @returns {number}
 */
export function daysPhoneToYears(days) {
  if (days == null || days === '' || isNaN(days)) return 0.0;
  return Number(Math.max(0, -days / 365.25).toFixed(1));
}

/**
 * Convert positive years since phone change to negative DAYS_LAST_PHONE_CHANGE.
 * @param {number|string|null} years
 * @returns {number}
 */
export function yearsToDaysPhone(years) {
  if (years == null || years === '' || isNaN(years) || Number(years) <= 0) return 0;
  return -Math.round(Number(years) * 365.25);
}

/**
 * Validate What-If scenario inputs against actionable domain bounds.
 * @param {object} inputs
 * @returns {string|null} Error message or null if valid.
 */
export function validateWhatIfInputs({ credit, income, annuity, empYears, goodsPrice }) {
  if (credit !== '' && credit !== undefined && Number(credit) <= 0) {
    return 'Loan credit amount must be greater than zero.';
  }
  if (income !== '' && income !== undefined && Number(income) <= 0) {
    return 'Annual income must be greater than zero.';
  }
  if (annuity !== '' && annuity !== undefined && Number(annuity) < 0) {
    return 'Annual loan annuity payment must be non-negative.';
  }
  if (empYears !== '' && empYears !== undefined && Number(empYears) < 0) {
    return 'Employment years must be non-negative.';
  }
  if (goodsPrice !== '' && goodsPrice !== undefined && Number(goodsPrice) < 0) {
    return 'Price of goods must be non-negative.';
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
    const origYears = (formData.DAYS_EMPLOYED && formData.DAYS_EMPLOYED !== SENTINEL_DAYS_EMPLOYED)
      ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25)
      : 0;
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
 * Calculate dynamic What-If slider ranges anchored to baseline applicant values.
 * Ensures sliders span reasonable actionable intervals while keeping inputs precise.
 */
export function getSliderBounds(origValues) {
  const origCredit = Number(origValues.AMT_CREDIT) || 500000;
  const origIncome = Number(origValues.AMT_INCOME_TOTAL) || 150000;
  const origAnnuity = Number(origValues.AMT_ANNUITY) || (origCredit * 0.05);
  const origYears = (origValues.DAYS_EMPLOYED && Number(origValues.DAYS_EMPLOYED) !== SENTINEL_DAYS_EMPLOYED && Number(origValues.DAYS_EMPLOYED) <= 0)
    ? Math.max(0, -Number(origValues.DAYS_EMPLOYED) / 365.25)
    : 0;
  const origGoods = Number(origValues.AMT_GOODS_PRICE) || origCredit;

  return {
    credit: {
      min: Math.max(10000, Math.round((origCredit * 0.25) / 5000) * 5000),
      max: Math.max(100000, Math.round((origCredit * 1.75) / 5000) * 5000),
      step: 5000,
    },
    income: {
      min: Math.max(10000, Math.round((origIncome * 0.5) / 5000) * 5000),
      max: Math.max(50000, Math.round((origIncome * 2.0) / 5000) * 5000),
      step: 5000,
    },
    annuity: {
      min: 0,
      max: Math.max(10000, Math.round((origAnnuity * 2.0) / 1000) * 1000),
      step: 1000,
    },
    empYears: {
      min: 0,
      max: Math.max(20, Math.ceil(origYears + 10)),
      step: 0.5,
    },
    goodsPrice: {
      min: 0,
      max: Math.max(50000, Math.round((origGoods * 2.0) / 5000) * 5000),
      step: 5000,
    },
  };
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

/**
 * Validate multi-step assessment form fields per step.
 * Returns an object with field-level error messages.
 */
export function validateStep(step, formData) {
  const errors = {};
  if (step === 1) {
    if (formData.CNT_FAM_MEMBERS != null && Number(formData.CNT_FAM_MEMBERS) < 1) {
      errors.CNT_FAM_MEMBERS = 'Household size must be at least 1 person.';
    }
    if (formData.CNT_CHILDREN != null && Number(formData.CNT_CHILDREN) < 0) {
      errors.CNT_CHILDREN = 'Number of children cannot be negative.';
    }
    if (
      formData.CNT_CHILDREN != null &&
      formData.CNT_FAM_MEMBERS != null &&
      !errors.CNT_CHILDREN &&
      Number(formData.CNT_CHILDREN) >= Number(formData.CNT_FAM_MEMBERS)
    ) {
      errors.CNT_CHILDREN = "Children can't be more than household size minus one.";
    }
    if (formData.DAYS_LAST_PHONE_CHANGE != null && Number(formData.DAYS_LAST_PHONE_CHANGE) > 0) {
      errors.DAYS_LAST_PHONE_CHANGE = 'Phone change date cannot be in the future.';
    }
  } else if (step === 2) {
    if (!formData.AMT_INCOME_TOTAL || Number(formData.AMT_INCOME_TOTAL) <= 0) {
      errors.AMT_INCOME_TOTAL = 'Annual income must be greater than zero.';
    } else if (Number(formData.AMT_INCOME_TOTAL) > MAX_INCOME) {
      errors.AMT_INCOME_TOTAL = tooBig('Annual income', MAX_INCOME);
    }
    if (formData.NAME_INCOME_TYPE === null) {
      errors.NAME_INCOME_TYPE = 'Choose the income type.';
    }
    if (formData.DAYS_EMPLOYED === null) {
      errors.DAYS_EMPLOYED = 'Enter the employment length, or mark not employed.';
    }
    if (
      formData.DAYS_EMPLOYED != null &&
      Number(formData.DAYS_EMPLOYED) > 0 &&
      Number(formData.DAYS_EMPLOYED) !== SENTINEL_DAYS_EMPLOYED
    ) {
      errors.DAYS_EMPLOYED = 'Employment tenure must be valid (or marked as Pensioner / Not employed).';
    } else if (formData.DAYS_EMPLOYED != null && Number(formData.DAYS_EMPLOYED) < MIN_DAYS_EMPLOYED) {
      errors.DAYS_EMPLOYED = `Employment length can't be more than ${MAX_EMPLOYMENT_YEARS} years.`;
    }
  } else if (step === 3) {
    if (formData.NAME_CONTRACT_TYPE === null) {
      errors.NAME_CONTRACT_TYPE = 'Choose the contract type.';
    }
    if (!formData.AMT_CREDIT || Number(formData.AMT_CREDIT) <= 0) {
      errors.AMT_CREDIT = 'Requested loan amount must be greater than zero.';
    } else if (Number(formData.AMT_CREDIT) > MAX_CREDIT) {
      errors.AMT_CREDIT = tooBig('Requested loan amount', MAX_CREDIT);
    }
    if (formData.AMT_ANNUITY != null && Number(formData.AMT_ANNUITY) < 0) {
      errors.AMT_ANNUITY = 'Annual loan annuity payment must be non-negative.';
    } else if (formData.AMT_ANNUITY != null && Number(formData.AMT_ANNUITY) > MAX_ANNUITY) {
      errors.AMT_ANNUITY = tooBig('Annual loan annuity payment', MAX_ANNUITY);
    }
    if (formData.AMT_GOODS_PRICE != null && Number(formData.AMT_GOODS_PRICE) < 0) {
      errors.AMT_GOODS_PRICE = 'Price of goods must be non-negative.';
    } else if (formData.AMT_GOODS_PRICE != null && Number(formData.AMT_GOODS_PRICE) > MAX_GOODS_PRICE) {
      errors.AMT_GOODS_PRICE = tooBig('Price of goods', MAX_GOODS_PRICE);
    }
  }
  return errors;
}

/**
 * Format a number into currency string.
 */
export function formatCurrency(amount) {
  if (amount == null || isNaN(amount)) return '$0';
  return `$${Number(amount).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
}
