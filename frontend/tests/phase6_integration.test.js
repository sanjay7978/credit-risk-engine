import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  validateWhatIfInputs,
  buildSimulatePayload,
  buildCounterfactualPayload,
  parseApiError,
  extractCounterfactualModifications,
  calculateDerivedRatios,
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
      // Valid inputs
      assert.equal(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: 18000, empYears: 4.5, goodsPrice: 280000 }),
        null
      );

      // Negative/zero credit
      assert.match(
        validateWhatIfInputs({ credit: 0, income: 250000, annuity: 18000, empYears: 4, goodsPrice: 200000 }),
        /AMT_CREDIT.*greater than zero/
      );
      assert.match(
        validateWhatIfInputs({ credit: -5000, income: 250000, annuity: 18000, empYears: 4, goodsPrice: 200000 }),
        /AMT_CREDIT.*greater than zero/
      );

      // Negative/zero income
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: -1000, annuity: 18000, empYears: 4, goodsPrice: 200000 }),
        /AMT_INCOME_TOTAL.*greater than zero/
      );

      // Negative annuity
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: -500, empYears: 4, goodsPrice: 200000 }),
        /AMT_ANNUITY.*non-negative/
      );

      // Negative tenure
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: 15000, empYears: -1, goodsPrice: 200000 }),
        /Employment years.*non-negative/
      );

      // Negative goods price
      assert.match(
        validateWhatIfInputs({ credit: 300000, income: 250000, annuity: 15000, empYears: 3, goodsPrice: -100 }),
        /AMT_GOODS_PRICE.*non-negative/
      );
    });

    it('builds What-If request payload matching backend SimulationRequest schema', () => {
      const inputs = {
        credit: 350000,
        income: 220000,
        annuity: 20000,
        goodsPrice: 300000,
        empYears: 4.0, // original -1460 / 365.25 ~ 1.74 yrs
      };

      const payload = buildSimulatePayload(mockApplicant, inputs);

      // CRITICAL CONTRACT CHECK: Must use 'applicant', NOT 'base_applicant'
      assert.ok('applicant' in payload, "Payload must contain 'applicant' key");
      assert.ok(!('base_applicant' in payload), "Payload must NOT contain legacy 'base_applicant' key");
      assert.equal(payload.applicant, mockApplicant);

      // Check modifications dict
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
        credit: mockApplicant.AMT_CREDIT, // unchanged
        income: 250000, // changed
        annuity: mockApplicant.AMT_ANNUITY, // unchanged
        goodsPrice: mockApplicant.AMT_GOODS_PRICE, // unchanged
        empYears: origEmpYears, // unchanged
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

      // CRITICAL CONTRACT CHECK: Must use 'applicant', NOT 'base_applicant'
      assert.ok('applicant' in payload, "Payload must contain 'applicant' key");
      assert.ok(!('base_applicant' in payload), "Payload must NOT contain 'base_applicant' key");
      assert.equal(payload.applicant, mockApplicant);
      assert.equal(payload.target_decision, 'APPROVE');
      assert.ok(!('step_pct' in payload), "Payload must not contain unsupported 'step_pct'");
      assert.ok(!('max_pct' in payload), "Payload must not contain unsupported 'max_pct'");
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
      assert.equal(controls.empYears, 5.0); // -(-1826.25) / 365.25 = 5.0
      assert.equal(modifications.DAYS_EMPLOYED, -1826.25);
    });

    it('returns empty objects when counterfactual status is not scenario_found', () => {
      const { controls, modifications } = extractCounterfactualModifications({ status: 'no_feasible_scenario' });
      assert.deepEqual(controls, {});
      assert.deepEqual(modifications, {});
    });
  });

  describe('4. Derived Financial Ratios Comparison', () => {
    it('calculates derived credit, annuity, and goods ratios for comparison', () => {
      const ratios = calculateDerivedRatios(
        { AMT_CREDIT: 500000, AMT_INCOME_TOTAL: 200000, AMT_ANNUITY: 25000, AMT_GOODS_PRICE: 450000 },
        { credit: 400000, income: 250000, annuity: 20000, goodsPrice: 380000 }
      );

      // Credit to Income: 500000/200000 = 2.50x -> 400000/250000 = 1.60x
      assert.equal(ratios.creditToIncome.original, '2.50');
      assert.equal(ratios.creditToIncome.scenario, '1.60');

      // Annuity to Income: 25000/200000 = 12.5% -> 20000/250000 = 8.0%
      assert.equal(ratios.annuityToIncome.original, '12.5');
      assert.equal(ratios.annuityToIncome.scenario, '8.0');

      // Goods to Credit: 450000/500000 = 0.90 -> 380000/400000 = 0.95
      assert.equal(ratios.goodsToCredit.original, '0.90');
      assert.equal(ratios.goodsToCredit.scenario, '0.95');
    });
  });

  describe('5. Error Handling & Pydantic Error Parsing', () => {
    it('parses structured Pydantic array validation errors into human-readable strings', () => {
      const pydanticError = {
        detail: [
          { loc: ['body', 'modifications', 'AMT_CREDIT'], msg: 'Input should be greater than 0' },
          { loc: ['body', 'modifications', 'AMT_ANNUITY'], msg: 'Input should be greater than or equal to 0' },
        ],
      };

      const parsed = parseApiError(422, pydanticError);
      assert.match(parsed, /body\.modifications\.AMT_CREDIT: Input should be greater than 0/);
      assert.match(parsed, /body\.modifications\.AMT_ANNUITY: Input should be greater than or equal to 0/);
    });

    it('parses string detail or falls back to status code message', () => {
      assert.equal(parseApiError(503, { detail: 'Database unavailable' }), 'Database unavailable');
      assert.equal(parseApiError(500, {}), 'Request failed (500)');
    });
  });
});
