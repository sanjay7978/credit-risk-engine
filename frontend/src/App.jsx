import React, { useState, useEffect } from 'react';
import { DEFAULT_PRESETS } from './presets';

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

  // Sync What-If inputs when assessment is updated
  useEffect(() => {
    if (assessment) {
      setWhatIfCredit(formData.AMT_CREDIT ?? '');
      setWhatIfIncome(formData.AMT_INCOME_TOTAL ?? '');
      setWhatIfAnnuity(formData.AMT_ANNUITY ?? '');
      const empYears = formData.DAYS_EMPLOYED ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25) : 0;
      setWhatIfEmpYears(Number(empYears.toFixed(2)));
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

    // Client-side validation for actionable bounds
    if (whatIfCredit !== '' && Number(whatIfCredit) <= 0) {
      setSimError('Loan credit (AMT_CREDIT) must be greater than zero.');
      setSimLoading(false);
      return;
    }
    if (whatIfIncome !== '' && Number(whatIfIncome) <= 0) {
      setSimError('Annual income (AMT_INCOME_TOTAL) must be greater than zero.');
      setSimLoading(false);
      return;
    }
    if (whatIfAnnuity !== '' && Number(whatIfAnnuity) < 0) {
      setSimError('Loan annuity (AMT_ANNUITY) must be non-negative.');
      setSimLoading(false);
      return;
    }
    if (whatIfEmpYears !== '' && Number(whatIfEmpYears) < 0) {
      setSimError('Employment years must be non-negative.');
      setSimLoading(false);
      return;
    }
    if (whatIfGoodsPrice !== '' && Number(whatIfGoodsPrice) < 0) {
      setSimError('Goods price (AMT_GOODS_PRICE) must be non-negative.');
      setSimLoading(false);
      return;
    }

    try {
      const modifications = {};
      if (whatIfCredit !== '' && Number(whatIfCredit) !== formData.AMT_CREDIT) {
        modifications.AMT_CREDIT = Number(whatIfCredit);
      }
      if (whatIfIncome !== '' && Number(whatIfIncome) !== formData.AMT_INCOME_TOTAL) {
        modifications.AMT_INCOME_TOTAL = Number(whatIfIncome);
      }
      if (whatIfAnnuity !== '' && Number(whatIfAnnuity) !== formData.AMT_ANNUITY) {
        modifications.AMT_ANNUITY = Number(whatIfAnnuity);
      }
      if (whatIfGoodsPrice !== '' && Number(whatIfGoodsPrice) !== formData.AMT_GOODS_PRICE) {
        modifications.AMT_GOODS_PRICE = Number(whatIfGoodsPrice);
      }
      if (whatIfEmpYears !== '') {
        const origYears = formData.DAYS_EMPLOYED ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25) : 0;
        if (Math.abs(Number(whatIfEmpYears) - origYears) > 0.01) {
          modifications.employment_years = Number(whatIfEmpYears);
        }
      }

      const response = await fetch(`${API_BASE_URL}/assess/simulate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          applicant: formData,
          modifications: modifications,
        }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        let errorMsg = `Simulation failed (${response.status})`;
        if (errData.detail) {
          if (Array.isArray(errData.detail)) {
            errorMsg = errData.detail.map((d) => (d.msg ? d.msg : JSON.stringify(d))).join(', ');
          } else {
            errorMsg = errData.detail;
          }
        }
        throw new Error(errorMsg);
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
    const empYears = formData.DAYS_EMPLOYED ? Math.max(0, -formData.DAYS_EMPLOYED / 365.25) : 0;
    setWhatIfEmpYears(Number(empYears.toFixed(2)));
    setWhatIfGoodsPrice(formData.AMT_GOODS_PRICE ?? '');
    setSimResult(null);
    setSimError(null);
  };

  const handleFindCounterfactual = async () => {
    if (!assessment) return;
    setCfLoading(true);
    setCfError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/assess/counterfactual`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          applicant: formData,
          target_decision: cfTarget,
        }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        let errorMsg = `Counterfactual search failed (${response.status})`;
        if (errData.detail) {
          if (Array.isArray(errData.detail)) {
            errorMsg = errData.detail.map((d) => (d.msg ? d.msg : JSON.stringify(d))).join(', ');
          } else {
            errorMsg = errData.detail;
          }
        }
        throw new Error(errorMsg);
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

    const modifications = {};
    for (const item of cfResult.changes) {
      if (item.feature === 'AMT_CREDIT') {
        setWhatIfCredit(item.new_value);
        modifications.AMT_CREDIT = Number(item.new_value);
      } else if (item.feature === 'AMT_INCOME_TOTAL') {
        setWhatIfIncome(item.new_value);
        modifications.AMT_INCOME_TOTAL = Number(item.new_value);
      } else if (item.feature === 'AMT_ANNUITY') {
        setWhatIfAnnuity(item.new_value);
        modifications.AMT_ANNUITY = Number(item.new_value);
      } else if (item.feature === 'AMT_GOODS_PRICE') {
        setWhatIfGoodsPrice(item.new_value);
        modifications.AMT_GOODS_PRICE = Number(item.new_value);
      } else if (item.feature === 'employment_years') {
        setWhatIfEmpYears(Number(item.new_value));
        modifications.employment_years = Number(item.new_value);
      } else if (item.feature === 'DAYS_EMPLOYED') {
        const empY = item.new_value ? Math.max(0, -item.new_value / 365.25) : 0;
        setWhatIfEmpYears(Number(empY.toFixed(2)));
        modifications.DAYS_EMPLOYED = Number(item.new_value);
      }
    }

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
          throw new Error(errData.detail || `Simulation failed (${res.status})`);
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

  const handleInputChange = (e) => {
    const { name, value, type } = e.target;
    setActivePreset('custom');
    setFormData((prev) => ({
      ...prev,
      [name]: type === 'number' ? (value === '' ? null : parseFloat(value)) : value,
    }));
  };

  const handleSelectPreset = (presetKey) => {
    setActivePreset(presetKey);
    setFormData(DEFAULT_PRESETS[presetKey].data);
    setError(null);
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
        throw new Error(errData.detail || `Server returned ${response.status}: ${response.statusText}`);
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
            {/* Left Column: Applicant Input Form */}
            <div className="form-panel">
              <form onSubmit={handleSubmit} id="applicant-form">
                {/* Financial Details */}
                <div className="form-section">
                  <h2 className="section-title">1. Financial Information</h2>
                  <div className="form-grid">
                    <div className="form-group">
                      <label htmlFor="AMT_INCOME_TOTAL">Total Annual Income ($)</label>
                      <input
                        type="number"
                        id="AMT_INCOME_TOTAL"
                        name="AMT_INCOME_TOTAL"
                        value={formData.AMT_INCOME_TOTAL ?? ''}
                        onChange={handleInputChange}
                        required
                        min="0"
                        step="any"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="AMT_CREDIT">Credit Amount Requested ($)</label>
                      <input
                        type="number"
                        id="AMT_CREDIT"
                        name="AMT_CREDIT"
                        value={formData.AMT_CREDIT ?? ''}
                        onChange={handleInputChange}
                        required
                        min="0"
                        step="any"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="AMT_ANNUITY">Annual Annuity Payment ($)</label>
                      <input
                        type="number"
                        id="AMT_ANNUITY"
                        name="AMT_ANNUITY"
                        value={formData.AMT_ANNUITY ?? ''}
                        onChange={handleInputChange}
                        min="0"
                        step="any"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="AMT_GOODS_PRICE">Price of Goods ($)</label>
                      <input
                        type="number"
                        id="AMT_GOODS_PRICE"
                        name="AMT_GOODS_PRICE"
                        value={formData.AMT_GOODS_PRICE ?? ''}
                        onChange={handleInputChange}
                        min="0"
                        step="any"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="NAME_CONTRACT_TYPE">Contract Type</label>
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

                {/* Employment Details */}
                <div className="form-section">
                  <h2 className="section-title">2. Employment & Occupation</h2>
                  <div className="form-grid">
                    <div className="form-group">
                      <label htmlFor="NAME_INCOME_TYPE">Income Type</label>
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
                      <label htmlFor="OCCUPATION_TYPE">Occupation Type</label>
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
                      <label htmlFor="DAYS_EMPLOYED">Days Employed (negative count)</label>
                      <input
                        type="number"
                        id="DAYS_EMPLOYED"
                        name="DAYS_EMPLOYED"
                        value={formData.DAYS_EMPLOYED ?? ''}
                        onChange={handleInputChange}
                        required
                        step="any"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="ORGANIZATION_TYPE">Organization Category</label>
                      <input
                        type="text"
                        id="ORGANIZATION_TYPE"
                        name="ORGANIZATION_TYPE"
                        value={formData.ORGANIZATION_TYPE ?? ''}
                        onChange={handleInputChange}
                      />
                    </div>
                  </div>
                </div>

                {/* Demographics & Housing */}
                <div className="form-section">
                  <h2 className="section-title">3. Demographics & Housing</h2>
                  <div className="form-grid">
                    <div className="form-group">
                      <label htmlFor="CNT_FAM_MEMBERS">Family Members Count</label>
                      <input
                        type="number"
                        id="CNT_FAM_MEMBERS"
                        name="CNT_FAM_MEMBERS"
                        value={formData.CNT_FAM_MEMBERS ?? ''}
                        onChange={handleInputChange}
                        min="1"
                        step="1"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="CNT_CHILDREN">Number of Children</label>
                      <input
                        type="number"
                        id="CNT_CHILDREN"
                        name="CNT_CHILDREN"
                        value={formData.CNT_CHILDREN ?? 0}
                        onChange={handleInputChange}
                        min="0"
                        step="1"
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="FLAG_OWN_CAR">Owns a Car</label>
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
                      <label htmlFor="FLAG_OWN_REALTY">Owns Real Estate</label>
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
                      <label htmlFor="NAME_HOUSING_TYPE">Housing Situation</label>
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
                      <label htmlFor="DAYS_LAST_PHONE_CHANGE">Days Since Phone Change</label>
                      <input
                        type="number"
                        id="DAYS_LAST_PHONE_CHANGE"
                        name="DAYS_LAST_PHONE_CHANGE"
                        value={formData.DAYS_LAST_PHONE_CHANGE ?? 0}
                        onChange={handleInputChange}
                        max="0"
                        step="any"
                      />
                    </div>
                  </div>
                </div>

                <button type="submit" className="btn-submit" id="assess-btn" disabled={loading}>
                  {loading ? 'Calculating TreeSHAP & Logging Audit...' : 'Run Credit Risk Assessment'}
                </button>
              </form>
            </div>

            {/* Right Column: Results Dashboard */}
            <div className="results-panel">
              {!assessment && !loading && (
                <div className="card empty-state">
                  <div className="empty-icon">📊</div>
                  <h3>No Assessment Yet</h3>
                  <p>Select a preset profile above or edit the applicant parameters, then click Run Credit Risk Assessment.</p>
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

                  <div className="whatif-form-grid">
                    <div className="whatif-field">
                      <label htmlFor="whatif-credit">
                        Loan Credit (AMT_CREDIT)
                        <span className="orig-ref">Original: ${Number(formData.AMT_CREDIT).toLocaleString()}</span>
                      </label>
                      <input
                        type="number"
                        id="whatif-credit"
                        value={whatIfCredit}
                        onChange={(e) => setWhatIfCredit(e.target.value)}
                        step="5000"
                      />
                    </div>

                    <div className="whatif-field">
                      <label htmlFor="whatif-income">
                        Annual Income (AMT_INCOME_TOTAL)
                        <span className="orig-ref">Original: ${Number(formData.AMT_INCOME_TOTAL).toLocaleString()}</span>
                      </label>
                      <input
                        type="number"
                        id="whatif-income"
                        value={whatIfIncome}
                        onChange={(e) => setWhatIfIncome(e.target.value)}
                        step="5000"
                      />
                    </div>

                    <div className="whatif-field">
                      <label htmlFor="whatif-annuity">
                        Loan Annuity (AMT_ANNUITY)
                        <span className="orig-ref">Original: ${Number(formData.AMT_ANNUITY).toLocaleString()}</span>
                      </label>
                      <input
                        type="number"
                        id="whatif-annuity"
                        value={whatIfAnnuity}
                        onChange={(e) => setWhatIfAnnuity(e.target.value)}
                        step="1000"
                      />
                    </div>

                    <div className="whatif-field">
                      <label htmlFor="whatif-emp-years">
                        Employment Duration (Years)
                        <span className="orig-ref">
                          Original: {formData.DAYS_EMPLOYED ? (Math.max(0, -formData.DAYS_EMPLOYED / 365.25)).toFixed(1) : '0.0'} yrs
                        </span>
                      </label>
                      <input
                        type="number"
                        id="whatif-emp-years"
                        value={whatIfEmpYears}
                        onChange={(e) => setWhatIfEmpYears(e.target.value)}
                        step="0.5"
                        min="0"
                      />
                    </div>

                    <div className="whatif-field">
                      <label htmlFor="whatif-goods">
                        Goods Price (AMT_GOODS_PRICE)
                        <span className="orig-ref">
                          Original: {formData.AMT_GOODS_PRICE ? `$${Number(formData.AMT_GOODS_PRICE).toLocaleString()}` : 'N/A'}
                        </span>
                      </label>
                      <input
                        type="number"
                        id="whatif-goods"
                        value={whatIfGoodsPrice}
                        onChange={(e) => setWhatIfGoodsPrice(e.target.value)}
                        step="5000"
                      />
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
                            return (
                              <span className={`delta-chip ${delta <= 0 ? 'delta-good' : 'delta-bad'}`}>
                                {delta <= 0 ? '' : '+'}{(delta * 100).toFixed(2)}% PD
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
                        const origCredit = Number(formData.AMT_CREDIT);
                        const origIncome = Number(formData.AMT_INCOME_TOTAL);
                        const origAnnuity = Number(formData.AMT_ANNUITY);
                        const origGoods = formData.AMT_GOODS_PRICE ? Number(formData.AMT_GOODS_PRICE) : null;

                        const scenCredit = whatIfCredit !== '' ? Number(whatIfCredit) : origCredit;
                        const scenIncome = whatIfIncome !== '' ? Number(whatIfIncome) : origIncome;
                        const scenAnnuity = whatIfAnnuity !== '' ? Number(whatIfAnnuity) : origAnnuity;
                        const scenGoods = whatIfGoodsPrice !== '' ? Number(whatIfGoodsPrice) : origGoods;

                        const origCreditToIncome = origIncome > 0 ? (origCredit / origIncome).toFixed(2) : 'N/A';
                        const scenCreditToIncome = scenIncome > 0 ? (scenCredit / scenIncome).toFixed(2) : 'N/A';

                        const origAnnuityToIncome = origIncome > 0 ? ((origAnnuity / origIncome) * 100).toFixed(1) : 'N/A';
                        const scenAnnuityToIncome = scenIncome > 0 ? ((scenAnnuity / scenIncome) * 100).toFixed(1) : 'N/A';

                        const origGoodsToCredit = origCredit > 0 && origGoods !== null ? (origGoods / origCredit).toFixed(2) : 'N/A';
                        const scenGoodsToCredit = scenCredit > 0 && scenGoods !== null ? (scenGoods / scenCredit).toFixed(2) : 'N/A';

                        return (
                          <div className="sim-ratios-box">
                            <div className="ratios-title">Derived Feature Ratios</div>
                            <div className="ratios-grid">
                              <div className="ratio-item">
                                <span className="ratio-name">Credit / Income:</span>
                                <span className="ratio-val">
                                  {origCreditToIncome}x → <strong>{scenCreditToIncome}x</strong>
                                </span>
                              </div>
                              <div className="ratio-item">
                                <span className="ratio-name">Annuity / Income:</span>
                                <span className="ratio-val">
                                  {origAnnuityToIncome}% → <strong>{scenAnnuityToIncome}%</strong>
                                </span>
                              </div>
                              <div className="ratio-item">
                                <span className="ratio-name">Goods / Credit:</span>
                                <span className="ratio-val">
                                  {origGoodsToCredit} → <strong>{scenGoodsToCredit}</strong>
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
                                          : `$${Number(item.original_value).toLocaleString()}`}
                                      </td>
                                      <td className="col-val">
                                        <strong>
                                          {item.feature === 'DAYS_EMPLOYED'
                                            ? `${(-item.new_value / 365.25).toFixed(1)} yrs`
                                            : item.feature === 'employment_years'
                                            ? `${Number(item.new_value).toFixed(1)} yrs`
                                            : `$${Number(item.new_value).toLocaleString()}`}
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
                    <span className="snapshot-val">${selectedRecord.applicant_data?.AMT_INCOME_TOTAL?.toLocaleString()}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Credit:</span>
                    <span className="snapshot-val">${selectedRecord.applicant_data?.AMT_CREDIT?.toLocaleString()}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Annuity:</span>
                    <span className="snapshot-val">${selectedRecord.applicant_data?.AMT_ANNUITY?.toLocaleString()}</span>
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
                    <span className="snapshot-label">Days Employed:</span>
                    <span className="snapshot-val">{selectedRecord.applicant_data?.DAYS_EMPLOYED}</span>
                  </div>
                  <div className="snapshot-field">
                    <span className="snapshot-label">Family Members:</span>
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
