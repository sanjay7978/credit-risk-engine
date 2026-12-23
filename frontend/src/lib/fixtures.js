/**
 * Engine fixtures, captured on 2026-12-23 from the local decision engine
 * (champion-v1.0.0, illustrative_policy_v2) by scripts/capture_engine_fixtures.py, which runs
 * assess_applicant() and find_counterfactual() on the three synthetic presets in src/presets.js.
 * These are real engine outputs. They are used only as labelled examples (styleguide, landing
 * page, the /demo waiting state) and must never be shown as live data. Do not edit by hand:
 * run the script again.
 */
export const ENGINE_FIXTURES = {
  "low_risk": {
    "model_version": "xgboost_calibrated_v1",
    "raw_probability": 0.49680981040000916,
    "pd": 0.08114327798032916,
    "risk_category": "LOW",
    "decision": "APPROVE",
    "reason_codes": [
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "increases_risk",
        "shap_value": 0.21565188467502594,
        "reason": "The goods price of the loan contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "increases_risk",
        "shap_value": 0.21562176942825317,
        "reason": "The goods-to-credit ratio contributed to higher predicted risk."
      },
      {
        "feature": "REGION_POPULATION_RELATIVE",
        "direction": "increases_risk",
        "shap_value": 0.11292701214551926,
        "reason": "The applicant's region population density contributed to higher predicted risk."
      },
      {
        "feature": "ORGANIZATION_TYPE_School",
        "direction": "decreases_risk",
        "shap_value": -0.1756237894296646,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "OCCUPATION_TYPE_Core staff",
        "direction": "decreases_risk",
        "shap_value": -0.14452184736728668,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "DAYS_LAST_PHONE_CHANGE",
        "direction": "decreases_risk",
        "shap_value": -0.1309632807970047,
        "reason": "Longer duration since last phone change contributed to lower predicted risk."
      }
    ],
    "principal_reasons": {
      "version": "principal_reasons_v1",
      "reasons": [
        {
          "code": "PR06",
          "group": "goods",
          "statement": "Price of goods financed relative to the credit amount",
          "contribution": 0.431274,
          "features": [
            "AMT_GOODS_PRICE",
            "goods_to_credit"
          ]
        },
        {
          "code": "PR05",
          "group": "repayment_amount",
          "statement": "Size of scheduled loan repayments",
          "contribution": 0.111408,
          "features": [
            "AMT_ANNUITY"
          ]
        },
        {
          "code": "PR04",
          "group": "credit_amount",
          "statement": "Amount of credit requested",
          "contribution": 0.052229,
          "features": [
            "AMT_CREDIT"
          ]
        },
        {
          "code": "PR15",
          "group": "vehicle",
          "statement": "Vehicle ownership",
          "contribution": 0.043363,
          "features": [
            "OWN_CAR_AGE",
            "FLAG_OWN_CAR_N",
            "FLAG_OWN_CAR_Y"
          ]
        }
      ],
      "excluded": [
        {
          "group": "region",
          "label": "Region population density",
          "rationale": "A geographic characteristic; not stated as a reason because of fair-lending sensitivity.",
          "contribution": 0.112927
        }
      ]
    },
    "policy_rules": [],
    "policy": {
      "policy_version": "illustrative_policy_v2",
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
    "raw_probability": 0.6253210306167603,
    "pd": 0.13742216037296848,
    "risk_category": "MEDIUM",
    "decision": "MANUAL_REVIEW",
    "reason_codes": [
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "increases_risk",
        "shap_value": 0.23531819880008698,
        "reason": "The goods price of the loan contributed to higher predicted risk."
      },
      {
        "feature": "employment_years",
        "direction": "increases_risk",
        "shap_value": 0.1317596733570099,
        "reason": "Shorter employment tenure contributed to higher predicted risk."
      },
      {
        "feature": "REGION_POPULATION_RELATIVE",
        "direction": "increases_risk",
        "shap_value": 0.10000347346067429,
        "reason": "The applicant's region population density contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "decreases_risk",
        "shap_value": -0.14109529554843903,
        "reason": "A higher goods-to-credit ratio contributed to lower predicted risk."
      },
      {
        "feature": "FLAG_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0658002644777298,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "FLAG_WORK_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.0654606968164444,
        "reason": "Presence of a verified work phone contributed to lower predicted risk."
      }
    ],
    "principal_reasons": {
      "version": "principal_reasons_v1",
      "reasons": [
        {
          "code": "PR07",
          "group": "employment",
          "statement": "Length of employment",
          "contribution": 0.13349,
          "features": [
            "employment_years",
            "employment_missing"
          ]
        },
        {
          "code": "PR08",
          "group": "income_type",
          "statement": "Type of income",
          "contribution": 0.096866,
          "features": [
            "NAME_INCOME_TYPE_Working",
            "NAME_INCOME_TYPE_Pensioner",
            "NAME_INCOME_TYPE_State servant"
          ]
        },
        {
          "code": "PR06",
          "group": "goods",
          "statement": "Price of goods financed relative to the credit amount",
          "contribution": 0.094223,
          "features": [
            "AMT_GOODS_PRICE"
          ]
        },
        {
          "code": "PR15",
          "group": "vehicle",
          "statement": "Vehicle ownership",
          "contribution": 0.041929,
          "features": [
            "OWN_CAR_AGE",
            "FLAG_OWN_CAR_N",
            "FLAG_OWN_CAR_Y"
          ]
        }
      ],
      "excluded": [
        {
          "group": "region",
          "label": "Region population density",
          "rationale": "A geographic characteristic; not stated as a reason because of fair-lending sensitivity.",
          "contribution": 0.100003
        },
        {
          "group": "documents",
          "label": "Document indicators",
          "rationale": "Document flags are unlabelled in the source data, so no specific reason can be stated.",
          "contribution": 0.05049
        }
      ]
    },
    "policy_rules": [],
    "policy": {
      "policy_version": "illustrative_policy_v2",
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
    "raw_probability": 0.7473277449607849,
    "pd": 0.23259719871928644,
    "risk_category": "HIGH",
    "decision": "REJECT",
    "reason_codes": [
      {
        "feature": "employment_years",
        "direction": "increases_risk",
        "shap_value": 0.28447332978248596,
        "reason": "Shorter employment tenure contributed to higher predicted risk."
      },
      {
        "feature": "AMT_ANNUITY",
        "direction": "increases_risk",
        "shap_value": 0.24063503742218018,
        "reason": "The applicant's loan annuity amount contributed to higher predicted risk."
      },
      {
        "feature": "goods_to_credit",
        "direction": "increases_risk",
        "shap_value": 0.20689991116523743,
        "reason": "The goods-to-credit ratio contributed to higher predicted risk."
      },
      {
        "feature": "AMT_GOODS_PRICE",
        "direction": "decreases_risk",
        "shap_value": -0.07354085892438889,
        "reason": "The goods price of the loan contributed to lower predicted risk."
      },
      {
        "feature": "FLAG_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.06843201816082001,
        "reason": "The model associated this feature with lower predicted risk."
      },
      {
        "feature": "FLAG_WORK_PHONE",
        "direction": "decreases_risk",
        "shap_value": -0.05700639635324478,
        "reason": "Presence of a verified work phone contributed to lower predicted risk."
      }
    ],
    "principal_reasons": {
      "version": "principal_reasons_v1",
      "reasons": [
        {
          "code": "PR07",
          "group": "employment",
          "statement": "Length of employment",
          "contribution": 0.287846,
          "features": [
            "employment_years",
            "employment_missing"
          ]
        },
        {
          "code": "PR05",
          "group": "repayment_amount",
          "statement": "Size of scheduled loan repayments",
          "contribution": 0.240635,
          "features": [
            "AMT_ANNUITY"
          ]
        },
        {
          "code": "PR06",
          "group": "goods",
          "statement": "Price of goods financed relative to the credit amount",
          "contribution": 0.133359,
          "features": [
            "goods_to_credit"
          ]
        },
        {
          "code": "PR08",
          "group": "income_type",
          "statement": "Type of income",
          "contribution": 0.079199,
          "features": [
            "NAME_INCOME_TYPE_Working",
            "NAME_INCOME_TYPE_Pensioner",
            "NAME_INCOME_TYPE_State servant"
          ]
        }
      ],
      "excluded": [
        {
          "group": "application_timing",
          "label": "Application timing and contact details",
          "rationale": "Application timing / contact metadata is not a credit reason.",
          "contribution": 0.169826
        },
        {
          "group": "region",
          "label": "Region population density",
          "rationale": "A geographic characteristic; not stated as a reason because of fair-lending sensitivity.",
          "contribution": 0.08588
        }
      ]
    },
    "policy_rules": [],
    "policy": {
      "policy_version": "illustrative_policy_v2",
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
      "policy_version": "illustrative_policy_v2",
      "thresholds": {
        "approve_threshold": 0.1,
        "review_threshold": 0.2
      }
    },
    "disclaimer": "Model-based scenario only; not a causal recommendation or guarantee of approval."
  }
};
