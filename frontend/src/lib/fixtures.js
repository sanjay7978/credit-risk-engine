/**
 * Engine fixtures, captured on 2026-10-11 from the local decision engine
 * (champion-v1.0.0) by running assess_applicant() and find_counterfactual() on the three
 * synthetic presets in src/presets.js. These are real engine outputs. They are used only as
 * labelled examples (styleguide, landing page) and must never be shown as live data.
 */
export const ENGINE_FIXTURES = {
  "low_risk": {
    "model_version": "xgboost_calibrated_v1",
    "raw_probability": 0.4968,
    "pd": 0.0811,
    "risk_category": "LOW",
    "decision": "APPROVE",
    "reason_codes": [
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "increases_risk",
        "shap_value": 0.2157,
        "reason": "The goods price of the loan contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "increases_risk",
        "shap_value": 0.2156,
        "reason": "The goods-to-credit ratio contributed to higher predicted risk."
      },
      {
        "feature": "REGION_POPULATION_RELATIVE",
        "direction": "increases_risk",
        "shap_value": 0.1129,
        "reason": "The applicant's region population density contributed to higher predicted risk."
      },
      {
        "feature": "ORGANIZATION_TYPE_School",
        "direction": "decreases_risk",
        "shap_value": -0.1756,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "OCCUPATION_TYPE_Core staff",
        "direction": "decreases_risk",
        "shap_value": -0.1445,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "DAYS_LAST_PHONE_CHANGE",
        "direction": "decreases_risk",
        "shap_value": -0.131,
        "reason": "Longer duration since last phone change contributed to lower predicted risk."
      }
    ],
    "policy": {
      "policy_version": "illustrative_policy_v1",
      "thresholds": {
        "approve_threshold": 0.1,
        "review_threshold": 0.2
      }
    },
    "bundle_id": "champion-v1.0.0",
    "bundle_hash": "6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270",
    "bundle_model_version": "v1.0.0",
    "calibration_version": "platt_v1.0.0",
    "feature_pipeline_version": "features_v1.0.0"
  },
  "medium_risk": {
    "model_version": "xgboost_calibrated_v1",
    "raw_probability": 0.6253,
    "pd": 0.1374,
    "risk_category": "MEDIUM",
    "decision": "MANUAL_REVIEW",
    "reason_codes": [
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "increases_risk",
        "shap_value": 0.2353,
        "reason": "The goods price of the loan contributed to higher predicted risk."
      },
      {
        "feature": "employment_years",
        "direction": "increases_risk",
        "shap_value": 0.1318,
        "reason": "Shorter employment tenure contributed to higher predicted risk."
      },
      {
        "feature": "REGION_POPULATION_RELATIVE",
        "direction": "increases_risk",
        "shap_value": 0.1,
        "reason": "The applicant's region population density contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "decreases_risk",
        "shap_value": -0.1411,
        "reason": "A higher goods-to-credit ratio contributed to lower predicted risk."
      },
      {
        "feature": "FLAG_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0658,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "FLAG_WORK_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0655,
        "reason": "Presence of a verified work phone contributed to lower predicted risk."
      }
    ],
    "policy": {
      "policy_version": "illustrative_policy_v1",
      "thresholds": {
        "approve_threshold": 0.1,
        "review_threshold": 0.2
      }
    },
    "bundle_id": "champion-v1.0.0",
    "bundle_hash": "6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270",
    "bundle_model_version": "v1.0.0",
    "calibration_version": "platt_v1.0.0",
    "feature_pipeline_version": "features_v1.0.0"
  },
  "high_risk": {
    "model_version": "xgboost_calibrated_v1",
    "raw_probability": 0.7473,
    "pd": 0.2326,
    "risk_category": "HIGH",
    "decision": "REJECT",
    "reason_codes": [
      {
        "feature": "employment_years",
        "direction": "increases_risk",
        "shap_value": 0.2845,
        "reason": "Shorter employment tenure contributed to higher predicted risk."
      },
      {
        "feature": "AMT_ANNUITY",
        "direction": "increases_risk",
        "shap_value": 0.2406,
        "reason": "The applicant's loan annuity amount contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "increases_risk",
        "shap_value": 0.2069,
        "reason": "The goods-to-credit ratio contributed to higher predicted risk."
      },
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "decreases_risk",
        "shap_value": -0.0735,
        "reason": "The goods price of the loan contributed to lower predicted risk."
      },
      {
        "feature": "FLAG_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0684,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "FLAG_WORK_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.057,
        "reason": "Presence of a verified work phone contributed to lower predicted risk."
      }
    ],
    "policy": {
      "policy_version": "illustrative_policy_v1",
      "thresholds": {
        "approve_threshold": 0.1,
        "review_threshold": 0.2
      }
    },
    "bundle_id": "champion-v1.0.0",
    "bundle_hash": "6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270",
    "bundle_model_version": "v1.0.0",
    "calibration_version": "platt_v1.0.0",
    "feature_pipeline_version": "features_v1.0.0"
  },
  "medium_risk_counterfactual": {
    "status": "scenario_found",
    "current": {
      "pd": 0.1374,
      "raw_probability": 0.6253,
      "risk_category": "MEDIUM",
      "decision": "MANUAL_REVIEW"
    },
    "counterfactual": {
      "pd": 0.0941,
      "raw_probability": 0.5328,
      "risk_category": "LOW",
      "decision": "APPROVE"
    },
    "changes": [
      {
        "feature": "AMT_CREDIT",
        "original_value": 450000.0,
        "new_value": 292500.0,
        "pct_change": -35.0,
        "description": "Loan amount adjusted to $292,500 (-35.0%)"
      },
      {
        "feature": "AMT_ANNUITY",
        "original_value": 24750.0,
        "new_value": 16087.5,
        "pct_change": -35.0,
        "description": "Payment annuity scaled to $16,088 (-35.0%)"
      }
    ],
    "distance": 0.35,
    "policy": {
      "policy_version": "illustrative_policy_v1",
      "thresholds": {
        "approve_threshold": 0.1,
        "review_threshold": 0.2
      }
    },
    "disclaimer": "Model-based scenario only; not a causal recommendation or guarantee of approval."
  }
};
