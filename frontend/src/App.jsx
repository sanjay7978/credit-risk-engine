import React, { useState, useEffect } from 'react';
import { DEFAULT_PRESETS } from './presets';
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
} from './phase6Helpers';

const API_BASE_URL = 'http://localhost:8000';

function PolicyBoundaryBar({ currentPd, simulatedPd = null, cfPd = null }) {
  const MAX_DISPLAY_PD = 0.40;
  const currentPct = Math.min(98, Math.max(2, (currentPd / MAX_DISPLAY_PD) * 100));
  const simPct = simulatedPd !== null ? Math.min(98, Math.max(2, (simulatedPd / MAX_DISPLAY_PD) * 100)) : null;
  const cfPct = cfPd !== null ? Math.min(98, Math.max(2, (cfPd / MAX_DISPLAY_PD) * 100)) : null;

  return (
    <div className="policy-boundary-wrapper" id="policy-boundary-visualizer">
      <div className="boundary-header">
        <span className="boundary-title">Decision Policy Calibration & Risk Boundaries</span>
        <span className="boundary-subtitle">Approve &lt; 10% | Review 10%–20% | Reject &gt; 20%</span>
      </div>

      <div className="boundary-track-container">
        <div className="boundary-track">
          <div className="boundary-segment seg-approve" style={{ width: '25%' }}>
            <span className="segment-label">APPROVE</span>
          </div>
          <div className="boundary-segment seg-review" style={{ width: '25%' }}>
            <span className="segment-label">MANUAL REVIEW</span>
          </div>
          <div className="boundary-segment seg-reject" style={{ width: '50%' }}>
            <span className="segment-label">REJECT</span>
          </div>

          {/* Current Calibrated PD Pin */}
          <div
            className="pd-pin pin-current"
            style={{ left: `${currentPct}%` }}
            id="pin-current-pd"
            title={`Current Calibrated PD: ${(currentPd * 100).toFixed(2)}%`}
          >
            <div className="pin-badge">Current {(currentPd * 100).toFixed(1)}%</div>
            <div className="pin-line" />
            <div className="pin-dot" />
          </div>

          {/* Simulated PD Pin (if active) */}
          {simPct !== null && (
            <div
              className={`pd-pin pin-simulated ${simulatedPd <= currentPd ? 'improved' : 'worsened'}`}
              style={{ left: `${simPct}%` }}
              id="pin-simulated-pd"
              title={`Simulated Calibrated PD: ${(simulatedPd * 100).toFixed(2)}%`}
            >
              <div className="pin-badge">Simulated {(simulatedPd * 100).toFixed(1)}%</div>
              <div className="pin-line" />
              <div className="pin-dot" />
            </div>
          )}

          {/* Counterfactual Scenario Pin (if active and no sim active) */}
          {cfPct !== null && simPct === null && (
            <div
              className="pd-pin pin-counterfactual"
              style={{ left: `${cfPct}%` }}
              id="pin-counterfactual-pd"
              title={`Target Scenario PD: ${(cfPd * 100).toFixed(2)}%`}
            >
              <div className="pin-badge">Scenario {(cfPd * 100).toFixed(1)}%</div>
              <div className="pin-line" />
              <div className="pin-dot" />
            </div>
          )}
        </div>
      </div>

      <div className="boundary-legend">
        <div className="legend-item">
          <span className="legend-swatch swatch-approve" />
          <span>&lt; 10% Auto-Approve</span>
        </div>
        <div className="legend-item">
          <span className="legend-swatch swatch-review" />
          <span>10% – 20% Underwriter Review</span>
        </div>
        <div className="legend-item">
          <span className="legend-swatch swatch-reject" />
          <span>&gt; 20% Adverse Policy Decision</span>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [activeTab, setActiveTab] = useState('assess'); // 'assess' | 'history'
  const [formData, setFormData] = useState(DEFAULT_PRESETS.medium_risk.data);
  const [activePreset, setActivePreset] = useState('medium_risk');
  const [assessment, setAssessment] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Multi-Step Assessment Form State
  const [currentStep, setCurrentStep] = useState(1);
  const [stepErrors, setStepErrors] = useState({});
  const [isPensioner, setIsPensioner] = useState(
    DEFAULT_PRESETS.medium_risk.data.DAYS_EMPLOYED === SENTINEL_DAYS_EMPLOYED
  );
  const [employmentYears, setEmploymentYears] = useState(
    daysEmployedToYears(DEFAULT_PRESETS.medium_risk.data.DAYS_EMPLOYED) ?? ''
  );
  const [phoneYears, setPhoneYears] = useState(
    daysPhoneToYears(DEFAULT_PRESETS.medium_risk.data.DAYS_LAST_PHONE_CHANGE) ?? ''
  );

  // History State
  const [historyItems, setHistoryItems] = useState([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyFilter, setHistoryFilter] = useState('');
  const [historyLoading, setHistoryLoading] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  // Phase 6 What-If Simulation State
  const [whatIfCredit, setWhatIfCredit] = useState('');
  const [whatIfIncome, setWhatIfIncome] = useState('');
  const [whatIfAnnuity, setWhatIfAnnuity] = useState('');
  const [whatIfEmpYears, setWhatIfEmpYears] = useState('');
  const [whatIfGoodsPrice, setWhatIfGoodsPrice] = useState('');
  const [simResult, setSimResult] = useState(null);
  const [simLoading, setSimLoading] = useState(false);
  const [simError, setSimError] = useState(null);

  // Phase 6 Counterfactual Search State
  const [cfTarget, setCfTarget] = useState('APPROVE');
  const [cfResult, setCfResult] = useState(null);
  const [cfLoading, setCfLoading] = useState(false);
  const [cfError, setCfError] = useState(null);

  // Dynamic slider bounds anchored to current applicant data
  const sliderBounds = getSliderBounds(formData);

  // Sync What-If inputs when assessment is updated
  useEffect(() => {
    if (assessment) {
      setWhatIfCredit(formData.AMT_CREDIT ?? '');
      setWhatIfIncome(formData.AMT_INCOME_TOTAL ?? '');
      setWhatIfAnnuity(formData.AMT_ANNUITY ?? '');
      const empY = (formData.DAYS_EMPLOYED && formData.DAYS_EMPLOYED !== SENTINEL_DAYS_EMPLOYED)
        ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25)
        : 0;
      setWhatIfEmpYears(Number(empY.toFixed(2)));
      setWhatIfGoodsPrice(formData.AMT_GOODS_PRICE ?? '');
      setSimResult(null);
      setCfResult(null);
      setSimError(null);
      setCfError(null);

      // Default target tier
      if (assessment.decision === 'REJECT') {
        setCfTarget('MANUAL_REVIEW');
      } else {
        setCfTarget('APPROVE');
      }
    }
  }, [assessment]);

  const handleSimulate = async () => {
    if (!assessment) return;
    setSimLoading(true);
    setSimError(null);

    const validationErr = validateWhatIfInputs({
      credit: whatIfCredit,
      income: whatIfIncome,
      annuity: whatIfAnnuity,
      empYears: whatIfEmpYears,
      goodsPrice: whatIfGoodsPrice,
    });

    if (validationErr) {
      setSimError(validationErr);
      setSimLoading(false);
      return;
    }

    try {
      const payload = buildSimulatePayload(formData, {
        credit: whatIfCredit,
        income: whatIfIncome,
        annuity: whatIfAnnuity,
        empYears: whatIfEmpYears,
        goodsPrice: whatIfGoodsPrice,
      });

      const response = await fetch(`${API_BASE_URL}/assess/simulate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(parseApiError(response.status, errData));
      }

      const data = await response.json();
      setSimResult(data);
    } catch (err) {
      setSimError(err.message || 'Simulation error');
    } finally {
      setSimLoading(false);
    }
  };

  const handleResetWhatIf = () => {
    setWhatIfCredit(formData.AMT_CREDIT ?? '');
    setWhatIfIncome(formData.AMT_INCOME_TOTAL ?? '');
    setWhatIfAnnuity(formData.AMT_ANNUITY ?? '');
    const empY = (formData.DAYS_EMPLOYED && formData.DAYS_EMPLOYED !== SENTINEL_DAYS_EMPLOYED)
      ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25)
      : 0;
    setWhatIfEmpYears(Number(empY.toFixed(2)));
    setWhatIfGoodsPrice(formData.AMT_GOODS_PRICE ?? '');
    setSimResult(null);
    setSimError(null);
  };

  const handleFindCounterfactual = async () => {
    if (!assessment) return;
    setCfLoading(true);
    setCfError(null);
    try {
      const payload = buildCounterfactualPayload(formData, cfTarget);
      const response = await fetch(`${API_BASE_URL}/assess/counterfactual`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(parseApiError(response.status, errData));
      }

      const data = await response.json();
      setCfResult(data);
    } catch (err) {
      setCfError(err.message || 'Counterfactual search error');
    } finally {
      setCfLoading(false);
    }
  };

  const handleApplyCounterfactual = () => {
    if (!cfResult || cfResult.status !== 'scenario_found' || !cfResult.changes) return;

    const { controls, modifications } = extractCounterfactualModifications(cfResult);

    if (controls.credit !== undefined) setWhatIfCredit(controls.credit);
    if (controls.income !== undefined) setWhatIfIncome(controls.income);
    if (controls.annuity !== undefined) setWhatIfAnnuity(controls.annuity);
    if (controls.goodsPrice !== undefined) setWhatIfGoodsPrice(controls.goodsPrice);
    if (controls.empYears !== undefined) setWhatIfEmpYears(controls.empYears);

    setSimLoading(true);
    setSimError(null);
    fetch(`${API_BASE_URL}/assess/simulate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ applicant: formData, modifications }),
    })
      .then(async (res) => {
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(parseApiError(res.status, errData));
        }
        return res.json();
      })
      .then((data) => setSimResult(data))
      .catch((err) => setSimError(err.message || 'Simulation error'))
      .finally(() => setSimLoading(false));
  };

  const fetchHistory = async (decisionFilter = '') => {
    setHistoryLoading(true);
    try {
      let url = `${API_BASE_URL}/history?limit=30`;
      if (decisionFilter) {
        url += `&decision=${encodeURIComponent(decisionFilter)}`;
      }
      const response = await fetch(url);
      if (!response.ok) {
        throw new Error(`Failed to load history (${response.status})`);
      }
      const data = await response.json();
      setHistoryItems(data.items || []);
      setHistoryTotal(data.total_count || 0);
    } catch (err) {
      console.error('History fetch error:', err);
    } finally {
      setHistoryLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'history') {
      fetchHistory(historyFilter);
    }
  }, [activeTab, historyFilter]);

  const handleInspect = async (assessmentId) => {
    setDetailLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/history/${assessmentId}`);
      if (!response.ok) {
        throw new Error(`Failed to fetch detail for ${assessmentId}`);
      }
      const data = await response.json();
      setSelectedRecord(data);
    } catch (err) {
      alert(`Could not load audit details: ${err.message}`);
    } finally {
      setDetailLoading(false);
    }
  };

  // Form Field Change Handlers
  const handleInputChange = (e) => {
    const { name, value, type } = e.target;
    setActivePreset('custom');
    setFormData((prev) => ({
      ...prev,
      [name]: type === 'number' ? (value === '' ? null : parseFloat(value)) : value,
    }));
    if (stepErrors[name]) {
      setStepErrors((prev) => {
        const next = { ...prev };
        delete next[name];
        return next;
      });
    }
  };

  const handleEmploymentYearsChange = (e) => {
    const val = e.target.value;
    setActivePreset('custom');
    setEmploymentYears(val);
    if (isPensioner) return;
    if (val === '' || val == null) {
      setFormData((prev) => ({ ...prev, DAYS_EMPLOYED: 0 }));
    } else {
      const parsed = parseFloat(val);
      setFormData((prev) => ({
        ...prev,
        DAYS_EMPLOYED: yearsToDaysEmployed(parsed, false),
      }));
    }
    if (stepErrors.DAYS_EMPLOYED) {
      setStepErrors((prev) => {
        const next = { ...prev };
        delete next.DAYS_EMPLOYED;
        return next;
      });
    }
  };

  const handlePensionerToggle = (e) => {
    const checked = e.target.checked;
    setActivePreset('custom');
    setIsPensioner(checked);
    if (checked) {
      setEmploymentYears('');
      setFormData((prev) => ({ ...prev, DAYS_EMPLOYED: SENTINEL_DAYS_EMPLOYED }));
    } else {
      setEmploymentYears('1.0');
      setFormData((prev) => ({ ...prev, DAYS_EMPLOYED: yearsToDaysEmployed(1.0, false) }));
    }
    if (stepErrors.DAYS_EMPLOYED) {
      setStepErrors((prev) => {
        const next = { ...prev };
        delete next.DAYS_EMPLOYED;
        return next;
      });
    }
  };

  const handlePhoneYearsChange = (e) => {
    const val = e.target.value;
    setActivePreset('custom');
    setPhoneYears(val);
    if (val === '' || val == null) {
      setFormData((prev) => ({ ...prev, DAYS_LAST_PHONE_CHANGE: 0 }));
    } else {
      const parsed = parseFloat(val);
      setFormData((prev) => ({
        ...prev,
        DAYS_LAST_PHONE_CHANGE: yearsToDaysPhone(parsed),
      }));
    }
    if (stepErrors.DAYS_LAST_PHONE_CHANGE) {
      setStepErrors((prev) => {
        const next = { ...prev };
        delete next.DAYS_LAST_PHONE_CHANGE;
        return next;
      });
    }
  };

  const handleSelectPreset = (presetKey) => {
    setActivePreset(presetKey);
    const data = DEFAULT_PRESETS[presetKey].data;
    setFormData(data);
    const pensioner = data.DAYS_EMPLOYED === SENTINEL_DAYS_EMPLOYED;
    setIsPensioner(pensioner);
    setEmploymentYears(pensioner ? '' : (daysEmployedToYears(data.DAYS_EMPLOYED) ?? ''));
    setPhoneYears(daysPhoneToYears(data.DAYS_LAST_PHONE_CHANGE) ?? '0.0');
    setError(null);
    setStepErrors({});
  };

  // Step Navigation Handlers
  const handleNextStep = () => {
    const errors = validateStep(currentStep, formData);
    if (Object.keys(errors).length > 0) {
      setStepErrors(errors);
      return;
    }
    setStepErrors({});
    setCurrentStep((prev) => Math.min(4, prev + 1));
  };

  const handlePrevStep = () => {
    setStepErrors({});
    setCurrentStep((prev) => Math.max(1, prev - 1));
  };

  const handleJumpToStep = (stepNumber) => {
    setStepErrors({});
    setCurrentStep(stepNumber);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      const response = await fetch(`${API_BASE_URL}/assess`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formData),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(parseApiError(response.status, errData));
      }

      const data = await response.json();
      setAssessment(data);
    } catch (err) {
      setError(err.message || 'Failed to connect to decision engine backend');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app-container">
      {/* Header */}
      <header className="header">
        <div className="header-top">
          <h1>Explainable Credit Risk & Loan Default Decision Engine</h1>
          <div className="header-badge">
            <span className="status-dot"></span>
            <span>API Online (PostgreSQL Audited)</span>
          </div>
        </div>
        <p className="header-desc">
          Origination-time Probability of Default (PD) estimation, TreeSHAP non-causal reason codes, and policy decisioning with immutable audit logging.
        </p>

        {/* Navigation Tabs */}
        <div className="nav-tabs" role="tablist">
          <button
            type="button"
            className={`nav-tab ${activeTab === 'assess' ? 'active' : ''}`}
            onClick={() => setActiveTab('assess')}
            id="tab-new-assessment"
          >
            New Assessment
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === 'history' ? 'active' : ''}`}
            onClick={() => setActiveTab('history')}
            id="tab-audit-history"
          >
            Audit History Ledger {historyTotal > 0 && <span className="tab-badge">{historyTotal}</span>}
          </button>
        </div>
      </header>

      {/* TAB 1: NEW ASSESSMENT */}
      {activeTab === 'assess' && (
        <>
          {/* Dataset Presets Bar */}
          <div className="presets-card">
            <span className="presets-label">Authentic Dataset Profiles:</span>
            <div className="presets-buttons">
              <button
                type="button"
                id="preset-low"
                className={`btn-preset ${activePreset === 'low_risk' ? 'active' : ''}`}
                onClick={() => handleSelectPreset('low_risk')}
              >
                {DEFAULT_PRESETS.low_risk.label}
              </button>
              <button
                type="button"
                id="preset-medium"
                className={`btn-preset ${activePreset === 'medium_risk' ? 'active' : ''}`}
                onClick={() => handleSelectPreset('medium_risk')}
              >
                {DEFAULT_PRESETS.medium_risk.label}
              </button>
              <button
                type="button"
                id="preset-high"
                className={`btn-preset ${activePreset === 'high_risk' ? 'active' : ''}`}
                onClick={() => handleSelectPreset('high_risk')}
              >
                {DEFAULT_PRESETS.high_risk.label}
              </button>
            </div>
          </div>

          {error && <div className="error-alert" id="error-alert">{error}</div>}

          <div className="main-grid">
            {/* Left Column: Multi-Step Assessment Form */}
            <div className="form-panel">
              {/* Stepper Progress Bar */}
              <div className="stepper-nav" role="navigation" aria-label="Assessment Form Progress">
                <button
                  type="button"
                  className={`step-pill ${currentStep === 1 ? 'active' : ''} ${currentStep > 1 ? 'completed' : ''}`}
                  onClick={() => handleJumpToStep(1)}
                  id="step-tab-1"
                >
                  <span className="step-circle">{currentStep > 1 ? '✓' : '1'}</span>
                  <span className="step-label">Applicant</span>
                </button>
                <div className={`step-connector ${currentStep > 1 ? 'completed' : ''}`} />

                <button
                  type="button"
                  className={`step-pill ${currentStep === 2 ? 'active' : ''} ${currentStep > 2 ? 'completed' : ''}`}
                  onClick={() => currentStep > 2 && handleJumpToStep(2)}
                  id="step-tab-2"
                >
                  <span className="step-circle">{currentStep > 2 ? '✓' : '2'}</span>
                  <span className="step-label">Income & Work</span>
                </button>
                <div className={`step-connector ${currentStep > 2 ? 'completed' : ''}`} />

                <button
                  type="button"
                  className={`step-pill ${currentStep === 3 ? 'active' : ''} ${currentStep > 3 ? 'completed' : ''}`}
                  onClick={() => currentStep > 3 && handleJumpToStep(3)}
                  id="step-tab-3"
                >
                  <span className="step-circle">{currentStep > 3 ? '✓' : '3'}</span>
                  <span className="step-label">Loan Details</span>
                </button>
                <div className={`step-connector ${currentStep > 3 ? 'completed' : ''}`} />

                <button
                  type="button"
                  className={`step-pill ${currentStep === 4 ? 'active' : ''}`}
                  onClick={() => currentStep >= 4 && handleJumpToStep(4)}
                  id="step-tab-4"
                >
                  <span className="step-circle">4</span>
                  <span className="step-label">Review</span>
                </button>
              </div>

              <form onSubmit={handleSubmit} id="applicant-form">
                {/* STEP 1: Applicant Demographics & Assets */}
                {currentStep === 1 && (
                  <div className="form-section">
                    <h2 className="section-title">Step 1 — Applicant Background & Demographics</h2>
                    <p className="section-subtitle">Household structure, asset ownership, and contact history.</p>

                    <div className="form-grid">
                      <div className="form-group">
                        <label htmlFor="CNT_FAM_MEMBERS">
                          Household Size
                          <span className="field-hint">Total members living in home (min 1)</span>
                        </label>
                        <input
                          type="number"
                          id="CNT_FAM_MEMBERS"
                          name="CNT_FAM_MEMBERS"
                          value={formData.CNT_FAM_MEMBERS ?? ''}
                          onChange={handleInputChange}
                          min="1"
                          step="1"
                          required
                          className={stepErrors.CNT_FAM_MEMBERS ? 'input-error' : ''}
                        />
                        {stepErrors.CNT_FAM_MEMBERS && <span className="field-error">{stepErrors.CNT_FAM_MEMBERS}</span>}
                      </div>

                      <div className="form-group">
                        <label htmlFor="CNT_CHILDREN">
                          Number of Children
                          <span className="field-hint">Total dependent children</span>
                        </label>
                        <input
                          type="number"
                          id="CNT_CHILDREN"
                          name="CNT_CHILDREN"
                          value={formData.CNT_CHILDREN ?? 0}
                          onChange={handleInputChange}
                          min="0"
                          step="1"
                          className={stepErrors.CNT_CHILDREN ? 'input-error' : ''}
                        />
                        {stepErrors.CNT_CHILDREN && <span className="field-error">{stepErrors.CNT_CHILDREN}</span>}
                      </div>

                      <div className="form-group">
                        <label htmlFor="FLAG_OWN_CAR">
                          Vehicle Ownership
                          <span className="field-hint">Do you own a motor vehicle?</span>
                        </label>
                        <select
                          id="FLAG_OWN_CAR"
                          name="FLAG_OWN_CAR"
                          value={formData.FLAG_OWN_CAR}
                          onChange={handleInputChange}
                        >
                          <option value="N">No (N)</option>
                          <option value="Y">Yes (Y)</option>
                        </select>
                      </div>

                      <div className="form-group">
                        <label htmlFor="FLAG_OWN_REALTY">
                          Real Estate Ownership
                          <span className="field-hint">Do you own residential or commercial property?</span>
                        </label>
                        <select
                          id="FLAG_OWN_REALTY"
                          name="FLAG_OWN_REALTY"
                          value={formData.FLAG_OWN_REALTY}
                          onChange={handleInputChange}
                        >
                          <option value="Y">Yes (Y)</option>
                          <option value="N">No (N)</option>
                        </select>
                      </div>

                      <div className="form-group">
                        <label htmlFor="NAME_HOUSING_TYPE">
                          Housing Situation
                          <span className="field-hint">Primary residential living arrangement</span>
                        </label>
                        <select
                          id="NAME_HOUSING_TYPE"
                          name="NAME_HOUSING_TYPE"
                          value={formData.NAME_HOUSING_TYPE}
                          onChange={handleInputChange}
                        >
                          <option value="House / apartment">House / apartment</option>
                          <option value="With parents">With parents</option>
                          <option value="Municipal apartment">Municipal apartment</option>
                          <option value="Rented apartment">Rented apartment</option>
                        </select>
                      </div>

                      <div className="form-group">
                        <label htmlFor="DAYS_LAST_PHONE_CHANGE_YEARS">
                          Phone Number History (Years Ago)
                          <span className="field-hint">How many years since primary phone number was changed</span>
                        </label>
                        <input
                          type="number"
                          id="DAYS_LAST_PHONE_CHANGE_YEARS"
                          name="DAYS_LAST_PHONE_CHANGE_YEARS"
                          value={phoneYears}
                          onChange={handlePhoneYearsChange}
                          min="0"
                          step="0.1"
                          placeholder="e.g. 3.1"
                          className={stepErrors.DAYS_LAST_PHONE_CHANGE ? 'input-error' : ''}
                        />
                        {stepErrors.DAYS_LAST_PHONE_CHANGE && <span className="field-error">{stepErrors.DAYS_LAST_PHONE_CHANGE}</span>}
                      </div>
                    </div>
                  </div>
                )}

                {/* STEP 2: Income & Employment */}
                {currentStep === 2 && (
                  <div className="form-section">
                    <h2 className="section-title">Step 2 — Income & Employment</h2>
                    <p className="section-subtitle">Applicant income streams, employment duration, and profession.</p>

                    <div className="form-grid">
                      <div className="form-group">
                        <label htmlFor="AMT_INCOME_TOTAL">
                          Total Annual Income ($)
                          <span className="field-hint">Total gross yearly earnings before taxes</span>
                        </label>
                        <input
                          type="number"
                          id="AMT_INCOME_TOTAL"
                          name="AMT_INCOME_TOTAL"
                          value={formData.AMT_INCOME_TOTAL ?? ''}
                          onChange={handleInputChange}
                          required
                          min="1"
                          step="any"
                          className={stepErrors.AMT_INCOME_TOTAL ? 'input-error' : ''}
                        />
                        {stepErrors.AMT_INCOME_TOTAL && <span className="field-error">{stepErrors.AMT_INCOME_TOTAL}</span>}
                      </div>

                      <div className="form-group">
                        <label htmlFor="NAME_INCOME_TYPE">
                          Income Source / Category
                          <span className="field-hint">Primary origin of financial earnings</span>
                        </label>
                        <select
                          id="NAME_INCOME_TYPE"
                          name="NAME_INCOME_TYPE"
                          value={formData.NAME_INCOME_TYPE}
                          onChange={handleInputChange}
                        >
                          <option value="Working">Working</option>
                          <option value="Commercial associate">Commercial associate</option>
                          <option value="State servant">State servant</option>
                          <option value="Pensioner">Pensioner</option>
                          <option value="Student">Student</option>
                          <option value="Unemployed">Unemployed</option>
                        </select>
                      </div>

                      <div className="form-group">
                        <label htmlFor="OCCUPATION_TYPE">
                          Occupation
                          <span className="field-hint">Role category at primary workplace</span>
                        </label>
                        <select
                          id="OCCUPATION_TYPE"
                          name="OCCUPATION_TYPE"
                          value={formData.OCCUPATION_TYPE ?? ''}
                          onChange={handleInputChange}
                        >
                          <option value="">(Not specified / missing)</option>
                          <option value="Laborers">Laborers</option>
                          <option value="Core staff">Core staff</option>
                          <option value="Accountants">Accountants</option>
                          <option value="Managers">Managers</option>
                          <option value="Drivers">Drivers</option>
                          <option value="High skill tech staff">High skill tech staff</option>
                          <option value="Security staff">Security staff</option>
                        </select>
                      </div>

                      <div className="form-group">
                        <label htmlFor="ORGANIZATION_TYPE">
                          Employer / Organization Category
                          <span className="field-hint">Industry or company type of employer</span>
                        </label>
                        <input
                          type="text"
                          id="ORGANIZATION_TYPE"
                          name="ORGANIZATION_TYPE"
                          value={formData.ORGANIZATION_TYPE ?? ''}
                          onChange={handleInputChange}
                        />
                      </div>

                      {/* Employment Duration with Sentinel 365243 Awareness */}
                      <div className="form-group full-width">
                        <div className="pensioner-toggle-row">
                          <label className="checkbox-label" htmlFor="chk-pensioner">
                            <input
                              type="checkbox"
                              id="chk-pensioner"
                              checked={isPensioner}
                              onChange={handlePensionerToggle}
                            />
                            <span>Applicant is a Pensioner / Not actively employed</span>
                          </label>
                          {isPensioner && (
                            <span className="badge-sentinel-status">
                              Record Code: 365243 (Pensioner / Special Status)
                            </span>
                          )}
                        </div>

                        {!isPensioner ? (
                          <div style={{ marginTop: '8px' }}>
                            <label htmlFor="DAYS_EMPLOYED_YEARS">
                              Employment Duration (Years)
                              <span className="field-hint">Continuous tenure at current employer</span>
                            </label>
                            <input
                              type="number"
                              id="DAYS_EMPLOYED_YEARS"
                              name="DAYS_EMPLOYED_YEARS"
                              value={employmentYears}
                              onChange={handleEmploymentYearsChange}
                              min="0"
                              step="0.1"
                              placeholder="e.g. 2.5"
                              className={stepErrors.DAYS_EMPLOYED ? 'input-error' : ''}
                            />
                            {stepErrors.DAYS_EMPLOYED && <span className="field-error">{stepErrors.DAYS_EMPLOYED}</span>}
                          </div>
                        ) : (
                          <div className="pensioner-info-box">
                            ℹ️ Applicant is registered as a pensioner or not actively employed. Model pipeline preserves missing-employment indicator.
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                )}

                {/* STEP 3: Financial & Loan Details */}
                {currentStep === 3 && (
                  <div className="form-section">
                    <h2 className="section-title">Step 3 — Financial & Loan Details</h2>
                    <p className="section-subtitle">Requested loan principal, annual annuity obligation, and financing purpose.</p>

                    <div className="form-grid">
                      <div className="form-group">
                        <label htmlFor="AMT_CREDIT">
                          Loan Amount Requested ($)
                          <span className="field-hint">Total principal credit amount applied for</span>
                        </label>
                        <input
                          type="number"
                          id="AMT_CREDIT"
                          name="AMT_CREDIT"
                          value={formData.AMT_CREDIT ?? ''}
                          onChange={handleInputChange}
                          required
                          min="1"
                          step="any"
                          className={stepErrors.AMT_CREDIT ? 'input-error' : ''}
                        />
                        {stepErrors.AMT_CREDIT && <span className="field-error">{stepErrors.AMT_CREDIT}</span>}
                      </div>

                      <div className="form-group">
                        <label htmlFor="AMT_ANNUITY">
                          Annual Loan Annuity ($)
                          <span className="field-hint">Scheduled annual loan installment payment (not monthly EMI)</span>
                        </label>
                        <input
                          type="number"
                          id="AMT_ANNUITY"
                          name="AMT_ANNUITY"
                          value={formData.AMT_ANNUITY ?? ''}
                          onChange={handleInputChange}
                          min="0"
                          step="any"
                          className={stepErrors.AMT_ANNUITY ? 'input-error' : ''}
                        />
                        {stepErrors.AMT_ANNUITY && <span className="field-error">{stepErrors.AMT_ANNUITY}</span>}
                      </div>

                      <div className="form-group">
                        <label htmlFor="AMT_GOODS_PRICE">
                          Price of Goods ($)
                          <span className="field-hint">Value of goods financed by the credit, if applicable</span>
                        </label>
                        <input
                          type="number"
                          id="AMT_GOODS_PRICE"
                          name="AMT_GOODS_PRICE"
                          value={formData.AMT_GOODS_PRICE ?? ''}
                          onChange={handleInputChange}
                          min="0"
                          step="any"
                          className={stepErrors.AMT_GOODS_PRICE ? 'input-error' : ''}
                        />
                        {stepErrors.AMT_GOODS_PRICE && <span className="field-error">{stepErrors.AMT_GOODS_PRICE}</span>}
                      </div>

                      <div className="form-group">
                        <label htmlFor="NAME_CONTRACT_TYPE">
                          Contract Type
                          <span className="field-hint">Structure of loan agreement</span>
                        </label>
                        <select
                          id="NAME_CONTRACT_TYPE"
                          name="NAME_CONTRACT_TYPE"
                          value={formData.NAME_CONTRACT_TYPE}
                          onChange={handleInputChange}
                        >
                          <option value="Cash loans">Cash loans</option>
                          <option value="Revolving loans">Revolving loans</option>
                        </select>
                      </div>
                    </div>
                  </div>
                )}

                {/* STEP 4: Review Summary Card */}
                {currentStep === 4 && (
                  <div className="form-section">
                    <h2 className="section-title">Step 4 — Review & Verify Application</h2>
                    <p className="section-subtitle">
                      Verify entered parameters before submitting to the calibrated decision pipeline.
                    </p>

                    <div className="review-card">
                      {/* Section 1 Review */}
                      <div className="review-step-block">
                        <div className="review-header-row">
                          <span className="review-step-title">1. Applicant Background</span>
                          <button
                            type="button"
                            className="btn-edit-step"
                            onClick={() => handleJumpToStep(1)}
                          >
                            ✎ Edit
                          </button>
                        </div>
                        <div className="review-data-grid">
                          <div className="review-item">
                            <span className="review-label">Household Size:</span>
                            <span className="review-val">{formData.CNT_FAM_MEMBERS ?? 1} people</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Children:</span>
                            <span className="review-val">{formData.CNT_CHILDREN ?? 0}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Vehicle Ownership:</span>
                            <span className="review-val">{formData.FLAG_OWN_CAR === 'Y' ? 'Yes' : 'No'}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Real Estate:</span>
                            <span className="review-val">{formData.FLAG_OWN_REALTY === 'Y' ? 'Yes' : 'No'}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Housing Situation:</span>
                            <span className="review-val">{formData.NAME_HOUSING_TYPE}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Phone Age:</span>
                            <span className="review-val">
                              {formData.DAYS_LAST_PHONE_CHANGE === 0 ? 'Recently (0 yrs)' : `${daysPhoneToYears(formData.DAYS_LAST_PHONE_CHANGE)} yrs ago`}
                            </span>
                          </div>
                        </div>
                      </div>

                      {/* Section 2 Review */}
                      <div className="review-step-block">
                        <div className="review-header-row">
                          <span className="review-step-title">2. Income & Employment</span>
                          <button
                            type="button"
                            className="btn-edit-step"
                            onClick={() => handleJumpToStep(2)}
                          >
                            ✎ Edit
                          </button>
                        </div>
                        <div className="review-data-grid">
                          <div className="review-item">
                            <span className="review-label">Total Annual Income:</span>
                            <span className="review-val font-highlight">{formatCurrency(formData.AMT_INCOME_TOTAL)}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Income Source:</span>
                            <span className="review-val">{formData.NAME_INCOME_TYPE}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Occupation:</span>
                            <span className="review-val">{formData.OCCUPATION_TYPE || '(Not specified)'}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Employment Status:</span>
                            <span className="review-val">
                              {formData.DAYS_EMPLOYED === SENTINEL_DAYS_EMPLOYED
                                ? 'Pensioner / Not employed (Special Status)'
                                : `${daysEmployedToYears(formData.DAYS_EMPLOYED)} years tenure`}
                            </span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Employer Category:</span>
                            <span className="review-val">{formData.ORGANIZATION_TYPE || '(Not specified)'}</span>
                          </div>
                        </div>
                      </div>

                      {/* Section 3 Review */}
                      <div className="review-step-block">
                        <div className="review-header-row">
                          <span className="review-step-title">3. Financial & Loan Details</span>
                          <button
                            type="button"
                            className="btn-edit-step"
                            onClick={() => handleJumpToStep(3)}
                          >
                            ✎ Edit
                          </button>
                        </div>
                        <div className="review-data-grid">
                          <div className="review-item">
                            <span className="review-label">Loan Amount Requested:</span>
                            <span className="review-val font-highlight">{formatCurrency(formData.AMT_CREDIT)}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Annual Loan Annuity:</span>
                            <span className="review-val">{formatCurrency(formData.AMT_ANNUITY)}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Price of Goods:</span>
                            <span className="review-val">{formData.AMT_GOODS_PRICE ? formatCurrency(formData.AMT_GOODS_PRICE) : 'N/A'}</span>
                          </div>
                          <div className="review-item">
                            <span className="review-label">Contract Type:</span>
                            <span className="review-val">{formData.NAME_CONTRACT_TYPE}</span>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                {/* Form Navigation Controls */}
                <div className="step-nav-footer">
                  {currentStep > 1 && (
                    <button
                      type="button"
                      className="btn-back"
                      id="btn-step-back"
                      onClick={handlePrevStep}
                    >
                      ← Back
                    </button>
                  )}

                  {currentStep < 4 && (
                    <button
                      type="button"
                      className="btn-continue"
                      id="btn-step-continue"
                      onClick={handleNextStep}
                    >
                      Continue →
                    </button>
                  )}

                  {currentStep === 4 && (
                    <button
                      type="submit"
                      className="btn-submit"
                      id="assess-btn"
                      disabled={loading}
                    >
                      {loading ? 'Calculating TreeSHAP & Logging Audit...' : 'Assess Credit Risk'}
                    </button>
                  )}
                </div>
              </form>
            </div>

            {/* Right Column: Results Dashboard */}
            <div className="results-panel">
              {!assessment && !loading && (
                <div className="card empty-state">
                  <div className="empty-icon">📊</div>
                  <h3>No Assessment Yet</h3>
                  <p>Step through the multi-step form on the left, then click Assess Credit Risk on the final Review step.</p>
                </div>
              )}

              {assessment && (
                <>
                  <div className="card" id="results-card">
                    {/* Decision Callout Banner */}
                    <div className={`decision-banner ${assessment.decision}`} id="decision-banner">
                      <div>
                        <div className="decision-label">Lending Decision</div>
                        <div className="decision-val" id="decision-val">{assessment.decision.replace('_', ' ')}</div>
                      </div>
                      <div className={`risk-badge ${assessment.risk_category}`} id="risk-category-badge">
                        {assessment.risk_category} Risk
                      </div>
                    </div>

                    {/* Audit Record Identifier */}
                    {assessment.assessment_id && (
                      <div className="audit-ref-tag">
                        <span>Audit ID:</span>
                        <code>{assessment.assessment_id}</code>
                      </div>
                    )}

                    {/* Numerical Metrics */}
                    <div className="metrics-row">
                      <div className="metric-box">
                        <div className="metric-box-title">Calibrated PD</div>
                        <div className="metric-box-val" id="calibrated-pd">
                          {(assessment.pd * 100).toFixed(2)}%
                        </div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-box-title">Raw Model Score</div>
                        <div className="metric-box-val" id="raw-probability">
                          {(assessment.raw_probability * 100).toFixed(2)}%
                        </div>
                      </div>
                    </div>

                    {/* Decision Policy Boundary Visualizer */}
                    <PolicyBoundaryBar
                      currentPd={assessment.pd}
                      simulatedPd={simResult?.scenario?.pd ?? null}
                      cfPd={cfResult?.counterfactual?.pd ?? null}
                    />

                    {/* Non-Causal Reason Codes */}
                    <div className="reasons-section">
                      <div className="reasons-title">
                        <span>Model Attribution Drivers</span>
                        <span className="reasons-sub">TreeSHAP Explanations</span>
                      </div>
                      <div className="reasons-list" id="reason-codes-list">
                        {assessment.reason_codes.map((code, idx) => (
                          <div className="reason-item" key={idx}>
                            <div className={`reason-indicator ${code.direction}`}>
                              {code.direction === 'increases_risk' ? '+' : '−'}
                            </div>
                            <div>
                              <div className="reason-text">{code.reason}</div>
                              <div className="reason-feature">
                                Feature: {code.feature} (SHAP: {code.shap_value > 0 ? `+${code.shap_value.toFixed(4)}` : code.shap_value.toFixed(4)})
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Policy & Governance Metadata */}
                    <div className="meta-footer">
                      <div className="meta-row">
                        <span>Model Pipeline:</span>
                        <span style={{ fontFamily: 'var(--font-mono)' }}>{assessment.model_version}</span>
                      </div>
                      <div className="meta-row">
                        <span>Policy Rule:</span>
                        <span style={{ fontFamily: 'var(--font-mono)' }}>{assessment.policy.policy_version}</span>
                      </div>
                      <div className="meta-row">
                        <span>Policy Bounds:</span>
                        <span>
                          Approve &lt; {(assessment.policy.thresholds.approve_threshold * 100).toFixed(0)}%, 
                          Review &lt; {(assessment.policy.thresholds.review_threshold * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="meta-disclaimer">
                        ⚠️ Risk thresholds shown are illustrative project policy settings and are not official lending or regulatory thresholds.
                      </div>
                    </div>
                  </div>

                  {/* What-If Simulator Card */}
                  <div className="card whatif-card" id="what-if-card">
                    <div className="card-header-row">
                      <div>
                        <h3 className="card-heading">🎛️ What-If Scenario Simulator</h3>
                        <p className="card-subheading">Simulate applicant modifications without altering production records</p>
                      </div>
                      <span className="badge-no-audit">🔒 In-Memory (No Audit Log)</span>
                    </div>

                    {/* Hypothetical Notice Banner */}
                    <div className="whatif-hypothetical-notice" id="whatif-hypothetical-notice">
                      <span className="notice-icon">💡</span>
                      <div>
                        <strong>Hypothetical Scenario Notice:</strong> This is a hypothetical simulation. It does not change the applicant's actual information or write to the audit ledger.
                      </div>
                    </div>

                    <div className="whatif-form-grid">
                      {/* Control 1: Loan Amount */}
                      <div className="whatif-field">
                        <div className="whatif-field-header">
                          <label htmlFor="whatif-credit">Loan Amount ($)</label>
                          <span className="orig-ref">Current: {formatCurrency(formData.AMT_CREDIT)}</span>
                        </div>
                        <div className="whatif-dual-control">
                          <input
                            type="number"
                            id="whatif-credit"
                            value={whatIfCredit}
                            onChange={(e) => setWhatIfCredit(e.target.value)}
                            step="5000"
                            min="1"
                            className="whatif-number-input"
                          />
                          <input
                            type="range"
                            min={sliderBounds.credit.min}
                            max={sliderBounds.credit.max}
                            step={sliderBounds.credit.step}
                            value={Math.min(sliderBounds.credit.max, Math.max(sliderBounds.credit.min, Number(whatIfCredit) || sliderBounds.credit.min))}
                            onChange={(e) => setWhatIfCredit(e.target.value)}
                            className="whatif-slider"
                          />
                        </div>
                      </div>

                      {/* Control 2: Annual Income */}
                      <div className="whatif-field">
                        <div className="whatif-field-header">
                          <label htmlFor="whatif-income">Annual Income ($)</label>
                          <span className="orig-ref">Current: {formatCurrency(formData.AMT_INCOME_TOTAL)}</span>
                        </div>
                        <div className="whatif-dual-control">
                          <input
                            type="number"
                            id="whatif-income"
                            value={whatIfIncome}
                            onChange={(e) => setWhatIfIncome(e.target.value)}
                            step="5000"
                            min="1"
                            className="whatif-number-input"
                          />
                          <input
                            type="range"
                            min={sliderBounds.income.min}
                            max={sliderBounds.income.max}
                            step={sliderBounds.income.step}
                            value={Math.min(sliderBounds.income.max, Math.max(sliderBounds.income.min, Number(whatIfIncome) || sliderBounds.income.min))}
                            onChange={(e) => setWhatIfIncome(e.target.value)}
                            className="whatif-slider"
                          />
                        </div>
                      </div>

                      {/* Control 3: Annual Loan Annuity */}
                      <div className="whatif-field">
                        <div className="whatif-field-header">
                          <label htmlFor="whatif-annuity">Annual Loan Annuity ($)</label>
                          <span className="orig-ref">Current: {formatCurrency(formData.AMT_ANNUITY)}</span>
                        </div>
                        <div className="whatif-dual-control">
                          <input
                            type="number"
                            id="whatif-annuity"
                            value={whatIfAnnuity}
                            onChange={(e) => setWhatIfAnnuity(e.target.value)}
                            step="1000"
                            min="0"
                            className="whatif-number-input"
                          />
                          <input
                            type="range"
                            min={sliderBounds.annuity.min}
                            max={sliderBounds.annuity.max}
                            step={sliderBounds.annuity.step}
                            value={Math.min(sliderBounds.annuity.max, Math.max(sliderBounds.annuity.min, Number(whatIfAnnuity) || 0))}
                            onChange={(e) => setWhatIfAnnuity(e.target.value)}
                            className="whatif-slider"
                          />
                        </div>
                      </div>

                      {/* Control 4: Employment Duration */}
                      <div className="whatif-field">
                        <div className="whatif-field-header">
                          <label htmlFor="whatif-emp-years">Employment Duration (Years)</label>
                          <span className="orig-ref">
                            Current: {formData.DAYS_EMPLOYED === SENTINEL_DAYS_EMPLOYED ? 'Pensioner' : `${(formData.DAYS_EMPLOYED ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25) : 0).toFixed(1)} yrs`}
                          </span>
                        </div>
                        <div className="whatif-dual-control">
                          <input
                            type="number"
                            id="whatif-emp-years"
                            value={whatIfEmpYears}
                            onChange={(e) => setWhatIfEmpYears(e.target.value)}
                            step="0.5"
                            min="0"
                            className="whatif-number-input"
                          />
                          <input
                            type="range"
                            min={sliderBounds.empYears.min}
                            max={sliderBounds.empYears.max}
                            step={sliderBounds.empYears.step}
                            value={Math.min(sliderBounds.empYears.max, Math.max(sliderBounds.empYears.min, Number(whatIfEmpYears) || 0))}
                            onChange={(e) => setWhatIfEmpYears(e.target.value)}
                            className="whatif-slider"
                          />
                        </div>
                      </div>

                      {/* Control 5: Price of Goods */}
                      <div className="whatif-field">
                        <div className="whatif-field-header">
                          <label htmlFor="whatif-goods">Price of Goods ($)</label>
                          <span className="orig-ref">
                            Current: {formData.AMT_GOODS_PRICE ? formatCurrency(formData.AMT_GOODS_PRICE) : 'N/A'}
                          </span>
                        </div>
                        <div className="whatif-dual-control">
                          <input
                            type="number"
                            id="whatif-goods"
                            value={whatIfGoodsPrice}
                            onChange={(e) => setWhatIfGoodsPrice(e.target.value)}
                            step="5000"
                            min="0"
                            className="whatif-number-input"
                          />
                          <input
                            type="range"
                            min={sliderBounds.goodsPrice.min}
                            max={sliderBounds.goodsPrice.max}
                            step={sliderBounds.goodsPrice.step}
                            value={Math.min(sliderBounds.goodsPrice.max, Math.max(sliderBounds.goodsPrice.min, Number(whatIfGoodsPrice) || 0))}
                            onChange={(e) => setWhatIfGoodsPrice(e.target.value)}
                            className="whatif-slider"
                          />
                        </div>
                      </div>
                    </div>

                    <div className="whatif-actions">
                      <button
                        type="button"
                        className="btn-simulate"
                        id="btn-simulate"
                        onClick={handleSimulate}
                        disabled={simLoading}
                      >
                        {simLoading ? 'Simulating Pipeline...' : '⚡ Simulate Scenario'}
                      </button>
                      <button
                        type="button"
                        className="btn-reset-whatif"
                        id="btn-reset-whatif"
                        onClick={handleResetWhatIf}
                        disabled={simLoading}
                      >
                        ↺ Reset Parameters
                      </button>
                    </div>

                    {simError && <div className="sim-error-alert">{simError}</div>}

                    {simResult && (
                      <div className="sim-results-panel" id="sim-results-panel">
                        {/* Threshold Crossing Banner */}
                        {simResult.threshold_crossed && (
                          <div className={`threshold-crossing-banner ${simResult.scenario?.decision}`} id="threshold-crossing-banner">
                            <span className="crossing-icon">⚡</span>
                            <div>
                              <div className="crossing-title">Policy Threshold Crossed!</div>
                              <div className="crossing-detail">{simResult.decision_change}</div>
                            </div>
                          </div>
                        )}

                        {/* Comparison Metrics */}
                        <div className="sim-metrics-grid">
                          <div className="sim-metric-card">
                            <span className="sim-metric-label">Calibrated PD</span>
                            <div className="sim-metric-compare">
                              <span className="val-old">{(simResult.original.pd * 100).toFixed(2)}%</span>
                              <span className="val-arrow">→</span>
                              <span className="val-new">{(simResult.scenario.pd * 100).toFixed(2)}%</span>
                            </div>
                            {(() => {
                              const delta = simResult.scenario.pd - simResult.original.pd;
                              const deltaPctPoints = (delta * 100).toFixed(2);
                              return (
                                <span className={`delta-chip ${delta <= 0 ? 'delta-good' : 'delta-bad'}`}>
                                  {delta <= 0 ? '' : '+'}{deltaPctPoints} percentage points
                                </span>
                              );
                            })()}
                          </div>

                          <div className="sim-metric-card">
                            <span className="sim-metric-label">Decision Outcome</span>
                            <div className="sim-metric-compare">
                              <span className="val-old">{simResult.original.decision.replace('_', ' ')}</span>
                              <span className="val-arrow">→</span>
                              <span className={`val-new dec-${simResult.scenario.decision.toLowerCase()}`}>
                                {simResult.scenario.decision.replace('_', ' ')}
                              </span>
                            </div>
                            <span className={`delta-chip ${simResult.threshold_crossed ? 'delta-changed' : 'delta-unchanged'}`}>
                              {simResult.threshold_crossed ? 'Tier Shifted' : 'Unchanged'}
                            </span>
                          </div>
                        </div>

                        {/* Modified Parameters List */}
                        {simResult.changes && simResult.changes.length > 0 && (
                          <div className="sim-changes-box">
                            <div className="ratios-title">Modified Parameters</div>
                            <div className="changes-list">
                              {simResult.changes.map((ch, idx) => (
                                <div className="change-item" key={idx} style={{ padding: '4px 0', fontSize: '0.85rem' }}>
                                  <code>{ch.feature}</code>: {ch.description || `${ch.original_value} → ${ch.scenario_value}`}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Derived Feature Ratios Comparison */}
                        {(() => {
                          const derived = calculateDerivedRatios(formData, {
                            credit: whatIfCredit,
                            income: whatIfIncome,
                            annuity: whatIfAnnuity,
                            goodsPrice: whatIfGoodsPrice,
                          });

                          return (
                            <div className="sim-ratios-box">
                              <div className="ratios-title">Derived Feature Ratios</div>
                              <div className="ratios-grid">
                                <div className="ratio-item">
                                  <span className="ratio-name">Credit / Income:</span>
                                  <span className="ratio-val">
                                    {derived.creditToIncome.original}x → <strong>{derived.creditToIncome.scenario}x</strong>
                                  </span>
                                </div>
                                <div className="ratio-item">
                                  <span className="ratio-name">Annuity / Income:</span>
                                  <span className="ratio-val">
                                    {derived.annuityToIncome.original}% → <strong>{derived.annuityToIncome.scenario}%</strong>
                                  </span>
                                </div>
                                <div className="ratio-item">
                                  <span className="ratio-name">Goods / Credit:</span>
                                  <span className="ratio-val">
                                    {derived.goodsToCredit.original} → <strong>{derived.goodsToCredit.scenario}</strong>
                                  </span>
                                </div>
                              </div>
                            </div>
                          );
                        })()}

                        {/* Disclaimer */}
                        {simResult.disclaimer && (
                          <div style={{ marginTop: '12px', fontSize: '0.8rem', color: '#64748b' }}>
                            ℹ️ {simResult.disclaimer}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Counterfactual Scenario Search Card */}
                  <div className="card counterfactual-card" id="counterfactual-card">
                    <div className="card-header-row">
                      <div>
                        <h3 className="card-heading">🧭 Model-Based Counterfactual Analysis</h3>
                        <p className="card-subheading">
                          Deterministic grid search for minimal actionable adjustments to achieve a target policy tier.
                        </p>
                      </div>
                      <span className="badge-cf-scope">±35% Actionable Bounds</span>
                    </div>

                    {/* Target Selection */}
                    <div className="cf-target-row">
                      <span className="cf-target-label">Target Decision:</span>
                      <div className="cf-target-options">
                        <button
                          type="button"
                          className={`btn-cf-tier ${cfTarget === 'APPROVE' ? 'active' : ''}`}
                          id="cf-target-approve"
                          onClick={() => setCfTarget('APPROVE')}
                        >
                          APPROVE (&lt;10% PD)
                        </button>
                        <button
                          type="button"
                          className={`btn-cf-tier ${cfTarget === 'MANUAL_REVIEW' ? 'active' : ''}`}
                          id="cf-target-review"
                          onClick={() => setCfTarget('MANUAL_REVIEW')}
                        >
                          MANUAL REVIEW (&lt;20% PD)
                        </button>
                      </div>

                      <button
                        type="button"
                        className="btn-find-cf"
                        id="btn-find-cf"
                        onClick={handleFindCounterfactual}
                        disabled={cfLoading}
                      >
                        {cfLoading ? 'Searching Actionable Grid...' : '🔍 Find Potential Scenario'}
                      </button>
                    </div>

                    {cfError && <div className="cf-error-alert">{cfError}</div>}

                    {cfResult && (
                      <div className="cf-results-box" id="cf-results-box">
                        {/* Status: Already in target tier */}
                        {cfResult.status === 'already_in_target_tier' && (
                          <div className="cf-status-info">
                            ℹ️ Applicant is already classified as <strong>{cfResult.current?.decision ? cfResult.current.decision.replace('_', ' ') : 'qualifying'}</strong>. No counterfactual search needed.
                          </div>
                        )}

                        {/* Status: No feasible scenario within bounds */}
                        {cfResult.status === 'no_feasible_scenario' && (
                          <div className="cf-status-warning">
                            ⚠️ No feasible scenario found within actionable bounds (±35% variation across credit, income, annuity, employment).
                          </div>
                        )}

                        {/* Status: Feasible Scenario Found */}
                        {cfResult.status === 'scenario_found' && cfResult.counterfactual && (
                          <div className="cf-feasible-content">
                            <div className="cf-feasible-header">
                              <div className="cf-outcome-summary">
                                <span className="cf-feasible-tag">✓ Feasible Scenario Identified</span>
                                <div className="cf-pd-shift">
                                  <span>Calibrated PD: {(cfResult.current.pd * 100).toFixed(2)}%</span>
                                  <span className="cf-arrow">→</span>
                                  <strong className="cf-target-pd">{(cfResult.counterfactual.pd * 100).toFixed(2)}%</strong>
                                  <span className={`cf-target-badge dec-${cfResult.counterfactual.decision.toLowerCase()}`}>
                                    {cfResult.counterfactual.decision.replace('_', ' ')}
                                  </span>
                                </div>
                              </div>
                              <div className="cf-stats-chips">
                                <span className="cf-stat-chip">Distance D: {cfResult.distance != null ? cfResult.distance.toFixed(3) : '0.000'}</span>
                                <span className="cf-stat-chip">{cfResult.changes?.length || 0} parameter changes</span>
                              </div>
                            </div>

                            {/* Potential Model-Based Scenario Changes */}
                            <div className="cf-changes-section">
                              <h4 className="cf-changes-title">Potential model-based scenario changes</h4>
                              <div className="cf-changes-table-wrapper">
                                <table className="cf-changes-table">
                                  <thead>
                                    <tr>
                                      <th>Feature</th>
                                      <th>Original Value</th>
                                      <th>Scenario Value</th>
                                      <th>Relative Change</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {cfResult.changes && cfResult.changes.map((item, idx) => (
                                      <tr key={idx}>
                                        <td className="col-feat">
                                          <code>{item.feature}</code>
                                        </td>
                                        <td className="col-val">
                                          {item.feature === 'DAYS_EMPLOYED'
                                            ? `${(-item.original_value / 365.25).toFixed(1)} yrs`
                                            : item.feature === 'employment_years'
                                            ? `${Number(item.original_value).toFixed(1)} yrs`
                                            : formatCurrency(item.original_value)}
                                        </td>
                                        <td className="col-val">
                                          <strong>
                                            {item.feature === 'DAYS_EMPLOYED'
                                              ? `${(-item.new_value / 365.25).toFixed(1)} yrs`
                                              : item.feature === 'employment_years'
                                              ? `${Number(item.new_value).toFixed(1)} yrs`
                                              : formatCurrency(item.new_value)}
                                          </strong>
                                        </td>
                                        <td>
                                          <span className={`change-pct-pill ${item.pct_change != null && item.pct_change < 0 ? 'pct-down' : 'pct-up'}`}>
                                            {item.pct_change != null ? `${item.pct_change > 0 ? '+' : ''}${item.pct_change.toFixed(1)}%` : 'N/A'}
                                          </span>
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>

                              <button
                                type="button"
                                className="btn-apply-cf"
                                id="btn-apply-cf"
                                onClick={handleApplyCounterfactual}
                              >
                                📥 Apply Scenario to What-If Simulator
                              </button>
                            </div>
                          </div>
                        )}

                        {/* Mandatory Disclaimer */}
                        <div className="cf-disclaimer-banner" id="cf-disclaimer-banner">
                          <span className="disclaimer-icon">⚠️</span>
                          <span>
                            <strong>Disclaimer:</strong> {cfResult.disclaimer || "Model-based scenario only; not a causal recommendation or guarantee of approval."}
                          </span>
                        </div>
                      </div>
                    )}

                    {/* When no cfResult yet, show the disclaimer persistently */}
                    {!cfResult && (
                      <div className="cf-disclaimer-banner subtle">
                        <span className="disclaimer-icon">⚠️</span>
                        <span>
                          <strong>Notice:</strong> Model-based scenario only; not a causal recommendation or guarantee of approval.
                        </span>
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </>
      )}

      {/* TAB 2: AUDIT HISTORY LEDGER */}
      {activeTab === 'history' && (
        <div className="history-container">
          <div className="history-header">
            <div>
              <h2>Application Audit Ledger</h2>
              <p className="history-subtitle">
                Immutable audit trail of credit assessments persisted to PostgreSQL.
              </p>
            </div>
            <div className="history-actions">
              <select
                className="filter-select"
                value={historyFilter}
                onChange={(e) => setHistoryFilter(e.target.value)}
                id="filter-decision"
              >
                <option value="">All Decisions</option>
                <option value="APPROVE">Approve</option>
                <option value="MANUAL_REVIEW">Manual Review</option>
                <option value="REJECT">Reject</option>
              </select>
              <button
                type="button"
                className="btn-refresh"
                onClick={() => fetchHistory(historyFilter)}
                disabled={historyLoading}
              >
                {historyLoading ? 'Refreshing...' : '↻ Refresh Ledger'}
              </button>
            </div>
          </div>

          {historyLoading && <div className="loading-spinner">Loading audit records from database...</div>}

          {!historyLoading && historyItems.length === 0 && (
            <div className="card empty-state">
              <div className="empty-icon">🗂️</div>
              <h3>No Historical Records Found</h3>
              <p>Run a new assessment from the first tab to generate and persist audit records.</p>
            </div>
          )}

          {!historyLoading && historyItems.length > 0 && (
            <div className="table-wrapper">
              <table className="audit-table">
                <thead>
                  <tr>
                    <th>Assessment ID</th>
                    <th>Date / Time (UTC)</th>
                    <th>Calibrated PD</th>
                    <th>Risk Category</th>
                    <th>Decision</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {historyItems.map((item) => (
                    <tr key={item.assessment_id}>
                      <td className="col-id">
                        <code>{item.assessment_id.slice(0, 8)}...</code>
                      </td>
                      <td className="col-date">
                        {item.created_at ? new Date(item.created_at).toLocaleString() : 'N/A'}
                      </td>
                      <td className="col-pd">
                        {(item.calibrated_pd * 100).toFixed(2)}%
                      </td>
                      <td>
                        <span className={`badge-pill risk-${item.risk_category.toLowerCase()}`}>
                          {item.risk_category}
                        </span>
                      </td>
                      <td>
                        <span className={`badge-pill dec-${item.decision.toLowerCase()}`}>
                          {item.decision.replace('_', ' ')}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn-inspect"
                          onClick={() => handleInspect(item.assessment_id)}
                          disabled={detailLoading}
                        >
                          Inspect Record
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* INSPECT DETAIL MODAL */}
      {selectedRecord && (
        <div className="modal-overlay" onClick={() => setSelectedRecord(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <h3>Assessment Audit Snapshot</h3>
                <code className="modal-id">{selectedRecord.assessment_id}</code>
              </div>
              <button
                type="button"
                className="modal-close"
                onClick={() => setSelectedRecord(null)}
              >
                ✕
              </button>
            </div>

            <div className="modal-body">
              {/* Summary Bar */}
              <div className={`decision-banner ${selectedRecord.decision}`}>
                <div>
                  <div className="decision-label">Recorded Decision</div>
                  <div className="decision-val">{selectedRecord.decision.replace('_', ' ')}</div>
                </div>
                <div className={`risk-badge ${selectedRecord.risk_category}`}>
                  {selectedRecord.risk_category} Risk
                </div>
              </div>

              {/* Metrics */}
              <div className="metrics-row" style={{ marginTop: '16px' }}>
                <div className="metric-box">
                  <div className="metric-box-title">Calibrated PD</div>
                  <div className="metric-box-val">{(selectedRecord.calibrated_pd * 100).toFixed(2)}%</div>
                </div>
                <div className="metric-box">
                  <div className="metric-box-title">Raw Model Score</div>
                  <div className="metric-box-val">{(selectedRecord.raw_probability * 100).toFixed(2)}%</div>
                </div>
              </div>

              {/* TreeSHAP Reason Codes */}
              <div className="reasons-section">
                <div className="reasons-title">
                  <span>Persisted TreeSHAP Reason Codes</span>
                </div>
                <div className="reasons-list">
                  {selectedRecord.reason_codes && selectedRecord.reason_codes.map((code, idx) => (
                    <div className="reason-item" key={idx}>
                      <div className={`reason-indicator ${code.direction}`}>
                        {code.direction === 'increases_risk' ? '+' : '−'}
                      </div>
                      <div>
                        <div className="reason-text">{code.reason}</div>
                        <div className="reason-feature">
                          Feature: {code.feature} (SHAP: {code.shap_value > 0 ? `+${code.shap_value.toFixed(4)}` : code.shap_value.toFixed(4)})
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Snapshot of Applicant Data */}
              <div className="reasons-section">
                <div className="reasons-title">
                  <span>Applicant Input Snapshot</span>
                </div>
                <div className="snapshot-grid">
                  <div className="snapshot-field">
                    <span className="snapshot-label">Income:</span>
                    <span className="snapshot-val">{formatCurrency(selectedRecord.applicant_data?.AMT_INCOME_TOTAL)}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Credit:</span>
                    <span className="snapshot-val">{formatCurrency(selectedRecord.applicant_data?.AMT_CREDIT)}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Annuity:</span>
                    <span className="snapshot-val">{formatCurrency(selectedRecord.applicant_data?.AMT_ANNUITY)}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Contract:</span>
                    <span className="snapshot-val">{selectedRecord.applicant_data?.NAME_CONTRACT_TYPE}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Income Type:</span>
                    <span className="snapshot-val">{selectedRecord.applicant_data?.NAME_INCOME_TYPE}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Employment:</span>
                    <span className="snapshot-val">
                      {selectedRecord.applicant_data?.DAYS_EMPLOYED === SENTINEL_DAYS_EMPLOYED
                        ? 'Pensioner / Not employed'
                        : `${daysEmployedToYears(selectedRecord.applicant_data?.DAYS_EMPLOYED)} yrs`}
                    </span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Household Size:</span>
                    <span className="snapshot-val">{selectedRecord.applicant_data?.CNT_FAM_MEMBERS}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Car / Realty:</span>
                    <span className="snapshot-val">{selectedRecord.applicant_data?.FLAG_OWN_CAR} / {selectedRecord.applicant_data?.FLAG_OWN_REALTY}</span>
                  </div>
                </div>
              </div>

              {/* Audit Metadata */}
              <div className="meta-footer">
                <div className="meta-row">
                  <span>Timestamp:</span>
                  <span>{new Date(selectedRecord.created_at).toUTCString()}</span>
                </div>
                <div className="meta-row">
                  <span>Model Version:</span>
                  <code>{selectedRecord.model_version}</code>
                </div>
                <div className="meta-row">
                  <span>Policy Version:</span>
                  <code>{selectedRecord.policy_version}</code>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
