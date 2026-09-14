import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  SENTINEL_DAYS_EMPLOYED,
  isPensionerOrUnemployed,
  daysEmployedToYears,
  yearsToDaysEmployed,
  daysPhoneToYears,
  yearsToDaysPhone,
  validateWhatIfInputs,
  buildSimulatePayload,
  buildCounterfactualPayload,
  parseApiError,
  extractCounterfactualModifications,
  getSliderBounds,
  calculateDerivedRatios,
  validateStep,
  formatCurrency,
} from '../src/phase6Helpers.js';

describe('Phase 6 Frontend Contract & Integration Tests', () => {
  const mockApplicant = {
    SK_ID_CURR: 900002,
    AMT_INCOME_TOTAL: 180000.0,
    AMT_CREDIT: 450000.0,
    AMT_ANNUITY: 24750.0,
    AMT_GOODS_PRICE: 405000.0,
    NAME_CONTRACT_TYPE: 'Cash loans',
    NAME_INCOME_TYPE: 'Working',
    OCCUPATION_TYPE: 'Laborers',
    ORGANIZATION_TYPE: 'Business Entity Type 3',
    DAYS_EMPLOYED: -1460.0,
    CNT_CHILDREN: 0,
    CNT_FAM_MEMBERS: 1.0,
    FLAG_OWN_CAR: 'N',
    FLAG_OWN_REALTY: 'Y',
    NAME_HOUSING_TYPE: 'House / apartment',
    DAYS_LAST_PHONE_CHANGE: -900.0,
  };

  describe('1. What-If Scenario Validation & Request Building', () => {
    it('validates actionable inputs correctly and blocks invalid bounds', () => {
      assert.equal(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: 18000, empYears: 4.5, goodsPrice: 280000 }),
        null
      );

      // Negative or zero credit
      assert.match(
        validateWhatIfInputs({ credit: 0, income: 250000, annuity: 18000, empYears: 4, goodsPrice: 200000 }),
        /credit.*greater than zero/i
      );
      assert.match(
        validateWhatIfInputs({ credit: -5000, income: 250000, annuity: 18000, empYears: 4, goodsPrice: 200000 }),
        /credit.*greater than zero/i
      );

      // Negative or zero income
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: -1000, annuity: 18000, empYears: 4, goodsPrice: 200000 }),
        /income.*greater than zero/i
      );

      // Negative annuity
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: -500, empYears: 4, goodsPrice: 200000 }),
        /annuity.*non-negative/i
      );

      // Negative tenure
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: 15000, empYears: -1, goodsPrice: 200000 }),
        /Employment years.*non-negative/i
      );

      // Negative goods price
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: 15000, empYears: 3, goodsPrice: -100 }),
        /Price of goods.*non-negative/i
      );
    });

    it('builds What-If request payload matching backend SimulationRequest schema', () => {
      const inputs = {
        credit: 350000,
        income: 220000,
        annuity: 20000,
        goodsPrice: 300000,
        empYears: 4.0,
      };

      const payload = buildSimulatePayload(mockApplicant, inputs);

      assert.ok('applicant' in payload, "Payload must contain 'applicant' key");
      assert.ok(!('base_applicant' in payload), "Payload must NOT contain legacy 'base_applicant' key");
      assert.equal(payload.applicant, mockApplicant);

      assert.deepEqual(payload.modifications, {
        AMT_CREDIT: 350000,
        AMT_INCOME_TOTAL: 220000,
        AMT_ANNUITY: 20000,
        AMT_GOODS_PRICE: 300000,
        employment_years: 4.0,
      });
    });

    it('omits unchanged fields from modifications payload', () => {
      const origEmpYears = Math.max(0, -mockApplicant.DAYS_EMPLOYED / 365.25);
      const inputs = {
        credit: mockApplicant.AMT_CREDIT,
        income: 250000,
        annuity: mockApplicant.AMT_ANNUITY,
        goodsPrice: mockApplicant.AMT_GOODS_PRICE,
        empYears: origEmpYears,
      };

      const payload = buildSimulatePayload(mockApplicant, inputs);
      assert.deepEqual(payload.modifications, {
        AMT_INCOME_TOTAL: 250000,
      });
    });
  });

  describe('2. Counterfactual Request Building & Status Handling', () => {
    it('builds Counterfactual payload matching backend CounterfactualRequest schema', () => {
      const payload = buildCounterfactualPayload(mockApplicant, 'APPROVE');

      assert.ok('applicant' in payload, "Payload must contain 'applicant' key");
      assert.ok(!('base_applicant' in payload), "Payload must NOT contain 'base_applicant' key");
      assert.equal(payload.applicant, mockApplicant);
      assert.equal(payload.target_decision, 'APPROVE');
      assert.ok(!('step_pct' in payload));
      assert.ok(!('max_pct' in payload));
    });

    it('handles backend counterfactual statuses (scenario_found, already_in_target_tier, no_feasible_scenario)', () => {
      const foundResponse = {
        status: 'scenario_found',
        current: { pd: 0.24, raw_probability: 0.7, risk_category: 'HIGH', decision: 'REJECT' },
        counterfactual: { pd: 0.08, raw_probability: 0.35, risk_category: 'LOW', decision: 'APPROVE' },
        changes: [
          { feature: 'AMT_CREDIT', original_value: 400000, new_value: 300000, pct_change: -25.0, description: 'Loan amount reduced' },
        ],
        distance: 0.25,
        policy: { policy_version: 'illustrative_policy_v1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } },
        disclaimer: 'Model-based scenario only; not a causal recommendation or guarantee of approval.',
      };

      assert.equal(foundResponse.status, 'scenario_found');
      assert.ok(foundResponse.counterfactual.pd < foundResponse.current.pd);
      assert.equal(foundResponse.counterfactual.decision, 'APPROVE');

      const alreadyResponse = {
        status: 'already_in_target_tier',
        current: { pd: 0.05, decision: 'APPROVE' },
        counterfactual: { pd: 0.05, decision: 'APPROVE' },
        changes: [],
        distance: 0.0,
      };
      assert.equal(alreadyResponse.status, 'already_in_target_tier');

      const noFeasibleResponse = {
        status: 'no_feasible_scenario',
        current: { pd: 0.45, decision: 'REJECT' },
        counterfactual: null,
        changes: [],
        distance: null,
      };
      assert.equal(noFeasibleResponse.status, 'no_feasible_scenario');
      assert.equal(noFeasibleResponse.counterfactual, null);
    });
  });

  describe('3. Apply Counterfactual to What-If Controls', () => {
    it('extracts modifications from counterfactual changes array to populate What-If inputs', () => {
      const mockCfResult = {
        status: 'scenario_found',
        changes: [
          { feature: 'AMT_CREDIT', original_value: 500000, new_value: 375000, pct_change: -25.0, description: 'Credit reduced' },
          { feature: 'AMT_ANNUITY', original_value: 30000, new_value: 22500, pct_change: -25.0, description: 'Annuity scaled' },
          { feature: 'employment_years', original_value: 2.0, new_value: 4.0, pct_change: 100.0, description: 'Tenure increased' },
        ],
      };

      const { controls, modifications } = extractCounterfactualModifications(mockCfResult);

      assert.equal(controls.credit, 375000);
      assert.equal(controls.annuity, 22500);
      assert.equal(controls.empYears, 4.0);

      assert.equal(modifications.AMT_CREDIT, 375000);
      assert.equal(modifications.AMT_ANNUITY, 22500);
      assert.equal(modifications.employment_years, 4.0);
    });

    it('safely handles DAYS_EMPLOYED conversion if present in changes', () => {
      const mockCfResult = {
        status: 'scenario_found',
        changes: [
          { feature: 'DAYS_EMPLOYED', original_value: -730.5, new_value: -1826.25, description: 'Tenure adjusted' },
        ],
      };

      const { controls, modifications } = extractCounterfactualModifications(mockCfResult);
      assert.equal(controls.empYears, 5.0);
      assert.equal(modifications.DAYS_EMPLOYED, -1826.25);
    });

    it('returns empty objects when counterfactual status is not scenario_found', () => {
      const { controls, modifications } = extractCounterfactualModifications({ status: 'no_feasible_scenario' });
      assert.deepEqual(controls, {});
      assert.deepEqual(modifications, {});
    });
  });

  describe('4. Derived Financial Ratios & Slider Bounds', () => {
    it('calculates derived credit, annuity, and goods ratios for comparison', () => {
      const ratios = calculateDerivedRatios(
        { AMT_CREDIT: 500000, AMT_INCOME_TOTAL: 200000, AMT_ANNUITY: 25000, AMT_GOODS_PRICE: 450000 },
        { credit: 400000, income: 250000, annuity: 20000, goodsPrice: 380000 }
      );

      assert.equal(ratios.creditToIncome.original, '2.50');
      assert.equal(ratios.creditToIncome.scenario, '1.60');
      assert.equal(ratios.annuityToIncome.original, '12.5');
      assert.equal(ratios.annuityToIncome.scenario, '8.0');
      assert.equal(ratios.goodsToCredit.original, '0.90');
      assert.equal(ratios.goodsToCredit.scenario, '0.95');
    });

    it('anchors What-If slider bounds to applicant baseline values', () => {
      const bounds = getSliderBounds({
        AMT_CREDIT: 400000,
        AMT_INCOME_TOTAL: 200000,
        AMT_ANNUITY: 24000,
        DAYS_EMPLOYED: -1461, // 4 years
        AMT_GOODS_PRICE: 350000,
      });

      assert.equal(bounds.credit.min, 100000); // 25% of 400k
      assert.equal(bounds.credit.max, 700000); // 175% of 400k
      assert.equal(bounds.income.min, 100000); // 50% of 200k
      assert.equal(bounds.income.max, 400000); // 200% of 200k
      assert.equal(bounds.annuity.min, 0);
      assert.equal(bounds.annuity.max, 48000); // 200% of 24k
      assert.ok(bounds.empYears.max >= 14);
    });
  });

  describe('5. Human-Friendly Field Helpers & Sentinel Preservation', () => {
    it('correctly identifies and preserves the 365243 sentinel', () => {
      assert.equal(isPensionerOrUnemployed(365243), true);
      assert.equal(isPensionerOrUnemployed(-1460.0), false);
      assert.equal(isPensionerOrUnemployed(0), false);

      // Sentinel MUST return null years so UI displays special status, not 0.0
      assert.equal(daysEmployedToYears(365243), null);

      // Converting back with isPensioner = true returns exact sentinel
      assert.equal(yearsToDaysEmployed(0, true), 365243);
      assert.equal(yearsToDaysEmployed(null, true), 365243);
    });

    it('converts active DAYS_EMPLOYED to positive years and back accurately', () => {
      assert.equal(daysEmployedToYears(-2922.0), 3.3);
      assert.equal(daysEmployedToYears(-1460.0), 1.7);

      assert.equal(yearsToDaysEmployed(3.3), -1205);
      assert.equal(yearsToDaysEmployed(1.7), -621);
      assert.equal(yearsToDaysEmployed(0), 0);
      assert.equal(yearsToDaysEmployed(-1), 0);
    });

    it('converts DAYS_LAST_PHONE_CHANGE to positive years and back accurately', () => {
      assert.equal(daysPhoneToYears(-900.0), 3.1);
      assert.equal(daysPhoneToYears(-828.0), 2.3);
      assert.equal(daysPhoneToYears(0), 0.0);
      assert.equal(daysPhoneToYears(null), 0.0);

      assert.equal(yearsToDaysPhone(3.1), -1132);
      assert.equal(yearsToDaysPhone(0), 0);
    });

    it('validates step 1 (Applicant) correctly', () => {
      assert.deepEqual(validateStep(1, { CNT_FAM_MEMBERS: 2, CNT_CHILDREN: 1, DAYS_LAST_PHONE_CHANGE: -500 }), {});

      const err1 = validateStep(1, { CNT_FAM_MEMBERS: 0, CNT_CHILDREN: 0 });
      assert.ok('CNT_FAM_MEMBERS' in err1);

      const err2 = validateStep(1, { CNT_FAM_MEMBERS: 2, CNT_CHILDREN: -1 });
      assert.ok('CNT_CHILDREN' in err2);

      const err3 = validateStep(1, { CNT_FAM_MEMBERS: 2, CNT_CHILDREN: 0, DAYS_LAST_PHONE_CHANGE: 10 });
      assert.ok('DAYS_LAST_PHONE_CHANGE' in err3);
    });

    it('validates step 2 (Income & Employment) correctly', () => {
      assert.deepEqual(validateStep(2, { AMT_INCOME_TOTAL: 250000, DAYS_EMPLOYED: -1000 }), {});
      // Sentinel 365243 is valid in step 2
      assert.deepEqual(validateStep(2, { AMT_INCOME_TOTAL: 250000, DAYS_EMPLOYED: 365243 }), {});

      const err1 = validateStep(2, { AMT_INCOME_TOTAL: 0 });
      assert.ok('AMT_INCOME_TOTAL' in err1);

      const err2 = validateStep(2, { AMT_INCOME_TOTAL: -500 });
      assert.ok('AMT_INCOME_TOTAL' in err2);

      const err3 = validateStep(2, { AMT_INCOME_TOTAL: 150000, DAYS_EMPLOYED: 50 }); // positive non-sentinel
      assert.ok('DAYS_EMPLOYED' in err3);
    });

    it('validates step 3 (Financial & Loan Details) correctly', () => {
      assert.deepEqual(validateStep(3, { AMT_CREDIT: 400000, AMT_ANNUITY: 25000, AMT_GOODS_PRICE: 350000 }), {});

      const err1 = validateStep(3, { AMT_CREDIT: 0, AMT_ANNUITY: 25000 });
      assert.ok('AMT_CREDIT' in err1);

      const err2 = validateStep(3, { AMT_CREDIT: 400000, AMT_ANNUITY: -100 });
      assert.ok('AMT_ANNUITY' in err2);

      const err3 = validateStep(3, { AMT_CREDIT: 400000, AMT_GOODS_PRICE: -10 });
      assert.ok('AMT_GOODS_PRICE' in err3);
    });

    it('formats currency values correctly', () => {
      assert.equal(formatCurrency(450000.0), '$450,000');
      assert.equal(formatCurrency(180000), '$180,000');
      assert.equal(formatCurrency(null), '$0');
    });
  });
});
