import React, { useState, useEffect } from 'react';
import { DEFAULT_PRESETS } from './presets';

const API_BASE_URL = 'http://localhost:8000';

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
