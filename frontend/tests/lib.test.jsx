import { describe, expect, it, vi } from 'vitest';

import { ApiError, getHistory, resolveApiBaseUrl } from '../src/api/client';
import { applicantSections, submittedDocuments } from '../src/lib/applicant';
import { normalizeChampion } from '../src/lib/champion';
import { describeAssessError } from '../src/lib/errors';
import { describeDriver } from '../src/lib/featureLabels';
import { HISTORY_KEYS, formatHistoryValue, fromFormValue, noRecordsHistory, providedHistory, toFormValue, validateHistory } from '../src/lib/history';
import { recallPolicy, rememberPolicy } from '../src/lib/policyCache';
import { baselineInputs, inputsFromCounterfactual, toDeltaChanges } from '../src/lib/scenario';
import { parseServerTime } from '../src/lib/time';
import { buildSimulatePayload } from '../src/lib/applicantInputs';
import { DEFAULT_PRESETS } from '../src/presets';

describe('scenario inputs', () => {
  it.each(Object.keys(DEFAULT_PRESETS))('%s: untouched sliders produce no modifications', (key) => {
    const applicant = DEFAULT_PRESETS[key].data;
    expect(buildSimulatePayload(applicant, baselineInputs(applicant)).modifications).toEqual({});
  });

  it('excludes missing and not-adjustable inputs instead of sending 0', () => {
    const applicant = { ...DEFAULT_PRESETS.medium_risk.data, AMT_ANNUITY: null, DAYS_EMPLOYED: 365243 };
    const base = baselineInputs(applicant);
    expect(base.annuity).toBe('');
    expect(base.empYears).toBe('');
    expect(buildSimulatePayload(applicant, base).modifications).toEqual({});
  });

  it('applies the counterfactual goods-price cap when credit is lowered', () => {
    const base = { credit: 500000, income: 200000, annuity: 25000, goodsPrice: 480000, empYears: 3 };
    const next = inputsFromCounterfactual(base, [{ feature: 'AMT_CREDIT', new_value: 400000 }]);
    expect(next).toMatchObject({ credit: 400000, goodsPrice: 400000, annuity: 25000 });
    const untouched = inputsFromCounterfactual({ ...base, goodsPrice: 300000 }, [{ feature: 'AMT_CREDIT', new_value: 400000 }]);
    expect(untouched.goodsPrice).toBe(300000);
  });

  it('normalizes simulate changes and derives percentage change', () => {
    expect(toDeltaChanges([{ feature: 'AMT_CREDIT', original_value: 400000, scenario_value: 300000 }])).toEqual([
      { feature: 'AMT_CREDIT', original_value: 400000, new_value: 300000, pct_change: -25 },
    ]);
  });
});

describe('API base URL', () => {
  it('defaults to the local engine and turns a bare deployed host into its public URL', () => {
    expect(resolveApiBaseUrl(undefined)).toBe('http://localhost:8000');
    expect(resolveApiBaseUrl('')).toBe('http://localhost:8000');
    expect(resolveApiBaseUrl('credit-risk-api.onrender.com')).toBe('https://credit-risk-api.onrender.com');
    // Render's blueprint `host` property is the bare service name.
    expect(resolveApiBaseUrl('credit-risk-api-u9u7')).toBe('https://credit-risk-api-u9u7.onrender.com');
    expect(resolveApiBaseUrl('https://api.example.com/')).toBe('https://api.example.com');
    expect(resolveApiBaseUrl('http://localhost:8001')).toBe('http://localhost:8001');
  });
});

describe('server time', () => {
  it('reads offset-less timestamps as UTC (backend always records UTC)', () => {
    expect(parseServerTime('2026-09-30T19:17:00').toISOString()).toBe('2026-09-30T19:17:00.000Z');
    expect(parseServerTime('2026-09-30T19:17:00+00:00').toISOString()).toBe('2026-09-30T19:17:00.000Z');
    expect(parseServerTime('2026-09-30T19:17:00Z').toISOString()).toBe('2026-09-30T19:17:00.000Z');
    expect(parseServerTime('not a date')).toBeNull();
  });
});

describe('policy cache', () => {
  it('only recalls thresholds for the exact policy version the API returned', () => {
    rememberPolicy({ policy_version: 'p1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } });
    expect(recallPolicy('p1')).toEqual({ policy_version: 'p1', thresholds: { approve_threshold: 0.1, review_threshold: 0.2 } });
    expect(recallPolicy('p2')).toBeNull();
  });
});

describe('applicant display', () => {
  it('labels missing values instead of inventing them', () => {
    const rows = applicantSections({ AMT_INCOME_TOTAL: 225000, DAYS_EMPLOYED: 365243, OWN_CAR_AGE: null }).flatMap((s) => s.rows);
    expect(rows.find((r) => r.key === 'AMT_INCOME_TOTAL').value).toBe('225,000');
    expect(rows.find((r) => r.key === 'DAYS_EMPLOYED').value).toBe('Not employed / pensioner');
    expect(rows.find((r) => r.key === 'OWN_CAR_AGE')).toMatchObject({ value: 'Not provided', missing: true });
    expect(submittedDocuments({ FLAG_DOCUMENT_3: 1, FLAG_DOCUMENT_12: 1, FLAG_DOCUMENT_5: 0 })).toEqual(['Document 3', 'Document 12']);
  });
});

describe('champion normalization', () => {
  it('handles the registry record and the filesystem fallback', () => {
    expect(normalizeChampion({ status: 'champion_active_unregistered_db', bundle_id: 'b', bundle_hash: 'h', manifest: { model_version: 'v1' } }))
      .toMatchObject({ source: 'filesystem', bundleId: 'b', manifest: { model_version: 'v1' }, gates: null });
    const gates = { auc: { gate_name: 'auc', passed: true } };
    expect(normalizeChampion({ status: 'champion_active_unregistered_db', bundle_id: 'b', bundle_hash: 'h', gate_evaluation_results: gates }))
      .toMatchObject({ source: 'filesystem', gates });
    expect(normalizeChampion({ bundle_id: 'b', bundle_hash: 'h', status: 'champion', manifest_metadata: {}, gate_evaluation_results: { all_passed: true } }))
      .toMatchObject({ source: 'registry', gates: { all_passed: true } });
  });
});

describe('assess error messages', () => {
  it('distinguishes not-recorded, outcome-unknown, unreachable and rejected', () => {
    expect(describeAssessError(new ApiError('db down', 503)).title).toBe('Decision not recorded');
    expect(describeAssessError(new ApiError('x', 0, null, { engineOnline: true })).title).toBe('Outcome unknown');
    expect(describeAssessError(new ApiError('x', 0)).title).toBe("Can't reach the decision engine");
    expect(describeAssessError(new ApiError('AMT_CREDIT: must be > 0', 422))).toMatchObject({ title: 'The engine rejected this application', text: 'AMT_CREDIT: must be > 0' });
  });
});

describe('api client', () => {
  it('reports an opaque failure as engine-online when /health still answers', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      if (String(url).endsWith('/health')) return { ok: true, status: 200, json: async () => ({ status: 'ok' }) };
      throw new TypeError('Failed to fetch');
    }));
    const error = await getHistory().catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.engineOnline).toBe(true);
    expect(error.unreachable).toBe(false);
  });

  it('reports unreachable when /health also fails', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
    const error = await getHistory().catch((e) => e);
    expect(error.unreachable).toBe(true);
  });

  it('builds paginated, filtered history queries', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ items: [], total_count: 0 }) }));
    vi.stubGlobal('fetch', fetchMock);
    await getHistory({ decision: 'REJECT', limit: 25, offset: 50 });
    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost:8000/history?limit=25&offset=50&decision=REJECT');
  });
});

describe('ledger visual helpers', async () => {
  const { histogramBins, meterPosition, pdAxisMaxFor, sharedPolicyVersion } = await import('../src/lib/policy');

  it('bins by recorded decision without re-applying any policy', () => {
    const bins = histogramBins([
      { calibrated_pd: 0.044, decision: 'APPROVE' },
      { calibrated_pd: 0.0449, decision: 'APPROVE' },
      { calibrated_pd: 0.154, decision: 'MANUAL_REVIEW' },
      { calibrated_pd: 0.154, decision: 'APPROVE' }, // recorded under a different policy: kept as recorded
      { calibrated_pd: 0.49, decision: 'REJECT' },
    ], 0.01, 0.3);
    expect(bins).toHaveLength(30);
    expect(bins[4]).toMatchObject({ from: 0.04, to: 0.05, total: 2 });
    expect(bins[15].byDecision).toEqual({ APPROVE: 1, MANUAL_REVIEW: 1, REJECT: 0 });
    expect(bins[29].byDecision.REJECT).toBe(1);
    expect(histogramBins([], 0.01, 0.3).every((b) => b.total === 0)).toBe(true);
  });

  it('extends the axis to include every value', () => {
    expect(pdAxisMaxFor([0.1543])).toBe(0.3);
    expect(pdAxisMaxFor([0.492])).toBe(0.6);
  });

  it('reports a shared policy version only when every item has the same one', () => {
    expect(sharedPolicyVersion([{ policy_version: 'p1' }, { policy_version: 'p1' }])).toBe('p1');
    expect(sharedPolicyVersion([{ policy_version: 'p1' }, { policy_version: 'p0' }])).toBeNull();
    expect(sharedPolicyVersion([{ policy_version: 'p1' }, {}])).toBeNull();
    expect(sharedPolicyVersion([])).toBeNull();
  });

  it('clamps the meter visually and flags overflow', () => {
    expect(meterPosition(0.49, 0.3)).toEqual({ fraction: 1, overflow: true });
    expect(meterPosition(0.15, 0.3)).toEqual({ fraction: 0.5, overflow: false });
    expect(meterPosition(0.3, 0.3)).toEqual({ fraction: 1, overflow: false });
  });
});

describe('crystal sculpture data', async () => {
  const { bandForRing, crystalFor, describeCell, radiusForPd, sculptureSummary, LAYOUT } = await import('../src/studio/sculpture');
  const meta = {
    ring_width: 0.02, rings: 20, sectors: 24, max_count: 500, rows: 1000, bundle_id: 'champion-v1.0.0',
    thresholds: { approve_threshold: 0.1, review_threshold: 0.2 },
    decision_shares: { APPROVE: 0.7388, MANUAL_REVIEW: 0.2171, REJECT: 0.0442 },
  };

  it('assigns rings to policy bands exactly like the decision policy', () => {
    expect([0, 4, 5, 9, 10, 19].map((ring) => bandForRing(ring, meta))).toEqual(['APPROVE', 'APPROVE', 'MANUAL_REVIEW', 'MANUAL_REVIEW', 'REJECT', 'REJECT']);
  });

  it('places the threshold rings in the gaps between crystal rings', () => {
    const r10 = radiusForPd(0.1, meta);
    const lastApprove = crystalFor([4, 0, 10], meta);
    const firstReview = crystalFor([5, 0, 10], meta);
    const half = (LAYOUT.ringStep * LAYOUT.radialFill) / 2;
    expect(Math.hypot(lastApprove.x, lastApprove.z) + half).toBeLessThan(r10);
    expect(Math.hypot(firstReview.x, firstReview.z) - half).toBeGreaterThan(r10);
  });

  it('grows crystals with their count and describes them in plain language', () => {
    expect(crystalFor([2, 3, 400], meta).height).toBeGreaterThan(crystalFor([2, 3, 40], meta).height);
    expect(describeCell([2, 3, 400], meta).text).toBe('400 applications · PD 4%–6% · credit-to-income percentile 13–17');
    expect(describeCell([19, 0, 3], meta).pdRange).toBe('38% or more');
    expect(sculptureSummary(meta)).toMatch(/4\.4% beyond the 20% ring \(reject\)/);
  });
});

describe('credit history summary', () => {
  it('edits shares as percentages and sends fractions', () => {
    expect(toFormValue('inst_late_share', 0.25)).toBe(25);
    expect(fromFormValue('inst_late_share', 25)).toBe(0.25);
    expect(fromFormValue('bureau_loans', 3)).toBe(3);
    expect(fromFormValue('inst_late_share', null)).toBeNull();
  });

  it('validates against the API bounds and leaves empty fields alone', () => {
    expect(validateHistory({})).toEqual({});
    expect(validateHistory({ inst_late_share: 1.2, bureau_loans: 1.5, cc_max_days_past_due: -1 })).toEqual({
      inst_late_share: 'Must be at most 100%.',
      bureau_loans: 'Must be a whole number.',
      cc_max_days_past_due: 'Must be zero or more.',
    });
    expect(validateHistory({ bureau_loans: 1, bureau_active_loans: 2 }).bureau_active_loans).toMatch(/Cannot exceed/);
    expect(validateHistory({ cc_mean_utilisation: 1.4 })).toEqual({});
  });

  it('keeps "no records" distinct from "not provided"', () => {
    expect(noRecordsHistory()).toEqual({ bureau_loans: 0, bureau_active_loans: 0, prev_applications: 0 });
    expect(providedHistory({ bureau_loans: 0, inst_late_share: null, AMT_CREDIT: 1 })).toEqual({ bureau_loans: 0 });
    expect(HISTORY_KEYS).toHaveLength(15);
  });

  it('adds a credit history section to the record only when some was sent', () => {
    expect(applicantSections({ AMT_CREDIT: 1 }).map((s) => s.title)).not.toContain('Credit history');
    const history = applicantSections({ inst_late_share: 0.25 }).find((s) => s.title === 'Credit history');
    expect(history.rows.find((r) => r.key === 'inst_late_share').value).toBe('25%');
    expect(history.rows.find((r) => r.key === 'bureau_loans')).toMatchObject({ value: 'Not provided', missing: true });
  });

  it('labels history drivers with the submitted value', () => {
    expect(describeDriver({ feature: 'prev_refused_share', shap_value: 0.2, direction: 'increases_risk' }, { prev_refused_share: 0.5 }))
      .toMatchObject({ kind: 'raw', label: 'Share refused', value: '50%' });
    expect(formatHistoryValue('bureau_years_since_last_credit', 2.345)).toBe('2.3 yrs');
    expect(formatHistoryValue('bureau_overdue_amount', 12500)).toBe('12,500');
  });
});

describe('sample presets', () => {
  it('are the synthetic profiles the API serves, never dataset rows', async () => {
    const { readFileSync } = await import('node:fs');
    const backend = JSON.parse(readFileSync(`${process.cwd()}/../backend/presets.json`, 'utf8'));
    for (const [key, preset] of Object.entries(DEFAULT_PRESETS)) {
      expect(preset.data).toEqual(backend[key]);
      expect(preset.label).toMatch(/synthetic/);
      expect(preset.data.SK_ID_CURR).toBeGreaterThanOrEqual(900000);
    }
  });
});
