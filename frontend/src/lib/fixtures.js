/**
 * Engine fixtures, captured on 2026-10-01 from the local decision engine
 * (champion-v1.0.0) by running assess_applicant() and find_counterfactual() on the three
 * dataset presets in src/presets.js. These are real engine outputs. They are used only as
 * labelled examples (styleguide, landing page) and must never be shown as live data.
 */
export const ENGINE_FIXTURES = {
  "low_risk": {
    "model_version": "xgboost_calibrated_v1",
    "raw_probability": 0.3586,
    "pd": 0.0445,
    "risk_category": "LOW",
    "decision": "APPROVE",
    "reason_codes": [
      {
        "feature": "employment_years",
        "direction": "increases_risk",
        "shap_value": 0.1857,
        "reason": "Shorter employment tenure contributed to higher predicted risk."
      },
      {
        "feature": "AMT_ANNUITY",
        "direction": "increases_risk",
        "shap_value": 0.1737,
        "reason": "The applicant's loan annuity amount contributed to higher predicted risk."
      },
      {
        "feature": "FLAG_DOCUMENT_3",
        "direction": "increases_risk",
        "shap_value": 0.0266,
        "reason": "Document 3 filing status contributed to higher predicted risk."
      },
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "decreases_risk",
        "shap_value": -0.2997,
        "reason": "The goods price of the loan contributed to lower predicted risk."
      },
      {
        "feature": "ORGANIZATION_TYPE_School",
        "direction": "decreases_risk",
        "shap_value": -0.1617,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "OCCUPATION_TYPE_Core staff",
        "direction": "decreases_risk",
        "shap_value": -0.1241,
        "reason": "The model associated this feature with lower predicted risk."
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
    "raw_probability": 0.6531,
    "pd": 0.1543,
    "risk_category": "MEDIUM",
    "decision": "MANUAL_REVIEW",
    "reason_codes": [
      {
        "feature": "employment_years",
        "direction": "increases_risk",
        "shap_value": 0.2399,
        "reason": "Shorter employment tenure contributed to higher predicted risk."
      },
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "increases_risk",
        "shap_value": 0.2279,
        "reason": "The goods price of the loan contributed to higher predicted risk."
      },
      {
        "feature": "NAME_INCOME_TYPE_Working",
        "direction": "increases_risk",
        "shap_value": 0.0772,
        "reason": "Income type categorization as working contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "decreases_risk",
        "shap_value": -0.0745,
        "reason": "A higher goods-to-credit ratio contributed to lower predicted risk."
      },
      {
        "feature": "FLAG_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0674,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "FLAG_WORK_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0634,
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
    "raw_probability": 0.7294,
    "pd": 0.2145,
    "risk_category": "HIGH",
    "decision": "REJECT",
    "reason_codes": [
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "increases_risk",
        "shap_value": 0.2684,
        "reason": "The goods price of the loan contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "increases_risk",
        "shap_value": 0.2468,
        "reason": "The goods-to-credit ratio contributed to higher predicted risk."
      },
      {
        "feature": "employment_years",
        "direction": "increases_risk",
        "shap_value": 0.2004,
        "reason": "Shorter employment tenure contributed to higher predicted risk."
      },
      {
        "feature": "AMT_REQ_CREDIT_BUREAU_QRT",
        "direction": "decreases_risk",
        "shap_value": -0.1111,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "AMT_REQ_CREDIT_BUREAU_YEAR",
        "direction": "decreases_risk",
        "shap_value": -0.0866,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "FLAG_WORK_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0537,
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
      "pd": 0.1543,
      "raw_probability": 0.6531,
      "risk_category": "MEDIUM",
      "decision": "MANUAL_REVIEW"
    },
    "counterfactual": {
      "pd": 0.0921,
      "raw_probability": 0.5276,
      "risk_category": "LOW",
      "decision": "APPROVE"
    },
    "changes": [
      {
        "feature": "AMT_ANNUITY",
        "original_value": 24700.5,
        "new_value": 12350.25,
        "pct_change": -50,
        "description": "Annuity payment lowered to $12,350 (-50.0%)"
      }
    ],
    "distance": 0.45,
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
