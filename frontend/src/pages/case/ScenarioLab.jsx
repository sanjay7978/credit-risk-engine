import { useEffect, useMemo, useRef, useState } from 'react';

import { counterfactual, simulate } from '../../api/client';
import Button from '../../design/components/Button';
import Card from '../../design/components/Card';
import InlineAlert from '../../design/components/InlineAlert';
import SegmentedControl from '../../design/components/SegmentedControl';
import Slider from '../../design/components/Slider';
import ScenarioDelta from '../../design/viz/ScenarioDelta';
import { isNotEmployed } from '../../lib/applicant';
import { labelForFeature } from '../../lib/featureLabels';
import { formatAmount, formatPct } from '../../lib/format';
import { decisionMeta } from '../../lib/policy';
import { rememberPolicy } from '../../lib/policyCache';
import { baselineInputs, inputsFromCounterfactual, inputsFromTerms, toDeltaChanges } from '../../lib/scenario';
import { buildSimulatePayload, getSliderBounds } from '../../lib/applicantInputs';

const DEBOUNCE_MS = 350;

export default function ScenarioLab({ applicant, baseline, thresholds, policyVersion, demoSignal = 0, loadTerms = null }) {
  const base = useMemo(() => baselineInputs(applicant), [applicant]);
  const bounds = useMemo(() => getSliderBounds(applicant), [applicant]);
  const notEmployed = isNotEmployed(applicant);
  const [inputs, setInputs] = useState(base);
  const [result, setResult] = useState(null);
  const [pendingKey, setPendingKey] = useState(null);
  const [simError, setSimError] = useState(null);

  const [target, setTarget] = useState(baseline.decision === 'REJECT' ? 'MANUAL_REVIEW' : 'APPROVE');
  const [cf, setCf] = useState({ status: 'idle' });
  const [cfApplied, setCfApplied] = useState(false);
  const [loaded, setLoaded] = useState(null);

  const payload = useMemo(() => buildSimulatePayload(applicant, inputs), [applicant, inputs]);
  const key = JSON.stringify(payload.modifications);
  const dirty = Object.keys(payload.modifications).length > 0;
  const abortRef = useRef(null);

  useEffect(() => {
    if (!dirty) return undefined;
    const timer = setTimeout(async () => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setPendingKey(key);
      try {
        const data = await simulate(payload, { signal: controller.signal });
        rememberPolicy(data.policy);
        setResult({ key, data });
        setSimError(null);
      } catch (error) {
        if (error?.name !== 'AbortError') setSimError(error.message);
      } finally {
        setPendingKey((current) => (current === key ? null : current));
      }
    }, DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [dirty, key, payload]);

  useEffect(() => () => abortRef.current?.abort(), []);

  // Terms picked on the risk map: only the loan changes (amount, its payment, goods price capped
  // at the amount, as the map scores it), so the scenario reproduces that cell's PD.
  // Starts unseen, so a pick made while the lab was still loading is applied once it mounts.
  const [seenTerms, setSeenTerms] = useState(null);
  if (loadTerms !== seenTerms) {
    setSeenTerms(loadTerms);
    if (loadTerms) {
      setInputs(loadTerms.asSubmitted ? base : { ...base, ...inputsFromTerms(base, loadTerms) });
      setCfApplied(false);
      setLoaded(loadTerms.asSubmitted ? null : loadTerms);
    }
  }

  // Guided tour: search for the smallest change that improves the decision and load it, so the
  // sliders move on their own. Runs each time the tour reaches this section (demoSignal).
  useEffect(() => {
    if (!demoSignal) return undefined;
    let cancelled = false;
    counterfactual({ applicant, target_decision: baseline.decision === 'REJECT' ? 'MANUAL_REVIEW' : 'APPROVE' })
      .then((data) => {
        if (cancelled) return;
        rememberPolicy(data.policy);
        setCf({ status: 'done', data });
        if (data.status === 'scenario_found') {
          setInputs(inputsFromCounterfactual(base, data.changes));
          setCfApplied(true);
        }
      })
      .catch(() => {}); // the demo is optional: the sliders stay where they are
    return () => { cancelled = true; };
  }, [demoSignal, applicant, base, baseline.decision]);

  const current = dirty && result?.key === key ? result.data : null;
  const pending = dirty && (pendingKey !== null || result?.key !== key);

  const update = (field) => (value) => {
    setCfApplied(false);
    setLoaded(null);
    setInputs((prev) => ({ ...prev, [field]: value }));
  };

  const findCounterfactual = async () => {
    setCf({ status: 'loading' });
    try {
      const data = await counterfactual({ applicant, target_decision: target });
      rememberPolicy(data.policy);
      setCf({ status: 'done', data });
    } catch (error) {
      setCf({ status: 'error', message: error.message });
    }
  };

  const loadCounterfactual = () => {
    setLoaded(null);
    setInputs(inputsFromCounterfactual(base, cf.data.changes));
    setCfApplied(true);
  };

  const targetOptions = [
    { value: 'APPROVE', label: 'Approve' },
    { value: 'MANUAL_REVIEW', label: 'Manual review' },
  ];
  const alreadyThere =
    (target === 'APPROVE' && baseline.decision === 'APPROVE') ||
    (target === 'MANUAL_REVIEW' && baseline.decision !== 'REJECT');

  return (
    <Card
      as="section"
      id="scenario-lab"
      className="scenario-lab"
      eyebrow="Scenario lab"
      title="How would the estimate respond to different inputs?"
      subtitle="Scenarios run through the same pipeline and policy but are never written to the audit ledger."
      actions={dirty && <Button size="sm" variant="ghost" icon="refresh" onClick={() => { setInputs(base); setCfApplied(false); setLoaded(null); }}>Reset</Button>}
    >
      <div className="lab">
        <div className="lab__controls">
          <fieldset className="lab__group">
            <legend className="lab__group-title">Loan</legend>
          <Slider label="Credit amount" value={inputs.credit} {...bounds.credit} onChange={update('credit')} format={formatAmount} />
          <Slider
            label="Monthly repayment"
            value={inputs.annuity === '' ? 0 : inputs.annuity}
            {...bounds.annuity}
            onChange={update('annuity')}
            format={(v) => (inputs.annuity === '' ? 'Not provided' : formatAmount(v))}
            disabled={inputs.annuity === ''}
          />
          <Slider
            label="Goods price"
            value={inputs.goodsPrice === '' ? 0 : inputs.goodsPrice}
            {...bounds.goodsPrice}
            onChange={update('goodsPrice')}
            format={(v) => (inputs.goodsPrice === '' ? 'Not provided' : formatAmount(v))}
            disabled={inputs.goodsPrice === ''}
          />
          </fieldset>
          <fieldset className="lab__group">
            <legend className="lab__group-title">Applicant</legend>
          <Slider label="Annual income" value={inputs.income} {...bounds.income} onChange={update('income')} format={formatAmount} />
          <Slider
            label="Employment length"
            value={inputs.empYears === '' ? 0 : inputs.empYears}
            {...bounds.empYears}
            onChange={update('empYears')}
            format={(v) => `${Number(v).toFixed(1)} yrs`}
            disabled={notEmployed}
            hint={notEmployed ? 'Recorded as not employed / pensioner; employment length is not adjustable.' : undefined}
          />

          </fieldset>

          <div className="lab__cf">
            <div className="ds-eyebrow">Nearest scenario search</div>
            <p className="lab__cf-text">Search a fixed grid of loan, income, annuity and tenure changes for the smallest one that reaches a target decision.</p>
            <div className="lab__cf-row">
              <SegmentedControl size="sm" label="Target decision" value={target} onChange={(v) => { setTarget(v); setCf({ status: 'idle' }); }} options={targetOptions} />
              <Button size="sm" onClick={findCounterfactual} loading={cf.status === 'loading'} disabled={alreadyThere}>Search</Button>
            </div>
            {alreadyThere && <p className="ds-field__hint">The current decision already meets this target.</p>}
            {cf.status === 'error' && <InlineAlert tone="error" title="Search failed">{cf.message}</InlineAlert>}
            {cf.status === 'done' && cf.data.status === 'no_feasible_scenario' && (
              <InlineAlert tone="info" title="No scenario found">None of the searched changes reaches {decisionMeta(target).label.toLowerCase()} for this application.</InlineAlert>
            )}
            {cf.status === 'done' && cf.data.status === 'already_in_target_tier' && (
              <InlineAlert tone="info" title="Already in target">The current decision already meets this target.</InlineAlert>
            )}
            {cf.status === 'done' && cf.data.status === 'scenario_found' && (
              <div className="lab__cf-result">
                <div className="lab__cf-summary">
                  <span>{formatPct(cf.data.current.pd)} → <strong>{formatPct(cf.data.counterfactual.pd)}</strong></span>
                  <span className="lab__cf-changes">
                    {cf.data.changes.map((c) => `${labelForFeature(c.feature)} ${c.pct_change > 0 ? '+' : '−'}${Math.abs(c.pct_change)}%`).join(' · ')}
                  </span>
                </div>
                <Button size="sm" variant={cfApplied ? 'ghost' : 'secondary'} onClick={loadCounterfactual} disabled={cfApplied}>
                  {cfApplied ? 'Loaded' : 'Load into scenario'}
                </Button>
                {cf.data.changes.some((c) => c.feature === 'AMT_CREDIT') && (
                  <p className="ds-field__hint lab__cf-note">As in the search, goods price is capped at the new credit amount.</p>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="lab__result" aria-live="polite" aria-busy={pending || undefined}>
          {loaded && dirty && (
            <p className="lab__loaded" data-testid="lab-loaded">From the risk map: {formatAmount(loaded.amount)} over {loaded.months} months, payment {formatAmount(loaded.payment)}.</p>
          )}
          {!dirty && (
            <div className="lab__idle">
              <p className="lab__idle-title">Adjust an input to run a scenario</p>
              <p className="lab__idle-text">
                Baseline: {formatPct(baseline.pd)} · {decisionMeta(baseline.decision).label}. Results appear here and update as you move the sliders.
              </p>
            </div>
          )}
          {dirty && simError && !pending && <InlineAlert tone="error" title="Scenario failed">{simError}</InlineAlert>}
          {dirty && current && (
            <div className={`lab__delta ${pending ? 'is-pending' : ''}`}>
              <ScenarioDelta
                baseline={{ pd: current.original.pd, decision: current.original.decision }}
                scenario={{ pd: current.scenario.pd, decision: current.scenario.decision }}
                thresholds={current.policy?.thresholds ?? thresholds}
                policyVersion={current.policy?.policy_version ?? policyVersion}
                changes={toDeltaChanges(current.changes)}
              />
            </div>
          )}
          {dirty && !current && !simError && <div className="lab__loading" role="status">Running scenario…</div>}
        </div>
      </div>
    </Card>
  );
}
