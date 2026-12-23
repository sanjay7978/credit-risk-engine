import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';

import { assess } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import { CheckboxField, NumberField, SelectField } from '../design/components/Field';
import Icon from '../design/components/Icon';
import InlineAlert from '../design/components/InlineAlert';
import SegmentedControl from '../design/components/SegmentedControl';
import { applicantSections, submittedDocuments } from '../lib/applicant';
import { describeAssessError } from '../lib/errors';
import { formatAmount } from '../lib/format';
import { HISTORY_FIELDS, HISTORY_GROUPS, fromFormValue, noRecordsHistory, providedHistory, toFormValue, validateHistory } from '../lib/history';
import { rememberPolicy } from '../lib/policyCache';
import { scrollToId } from '../lib/scroll';
import DescribeBox from './intake/DescribeBox';
import SampleCards from './intake/SampleCards';
import { MODEL_CATEGORIES, ORGANIZATION_NOTE, categoryOptions } from '../lib/vocab';
import {
  MAX_ANNUITY,
  MAX_CREDIT,
  MAX_EMPLOYMENT_YEARS,
  MAX_GOODS_PRICE,
  MAX_INCOME,
  SENTINEL_DAYS_EMPLOYED,
  daysEmployedToYears,
  daysPhoneToYears,
  validateStep,
  yearsToDaysEmployed,
  yearsToDaysPhone,
} from '../lib/applicantInputs';
import { DEFAULT_PRESETS } from '../presets';
import './assess.css';

const STEPS = ['Applicant', 'Income & employment', 'Loan request', 'Credit history', 'Review'];
const HISTORY_STEP = 4;
const REVIEW_STEP = STEPS.length;

const SAMPLE_OPTIONS = [
  { value: 'low_risk', label: 'Sample A' },
  { value: 'medium_risk', label: 'Sample B' },
  { value: 'high_risk', label: 'Sample C' },
];

const YES_NO = [
  { value: 'Y', label: 'Yes' },
  { value: 'N', label: 'No' },
];

// Says whether the form still holds the chosen synthetic sample or has been edited.
function sampleSource(sampleKey, data, described) {
  if (described) return 'Filled from your description, then edited as you like. Anything not in the text is empty or a standard default.';
  const preset = DEFAULT_PRESETS[sampleKey];
  if (!preset) return 'Live summary of the inputs.';
  const edited = JSON.stringify(preset.data) !== JSON.stringify(data);
  return `Started from synthetic ${SAMPLE_OPTIONS.find((o) => o.value === sampleKey)?.label ?? 'sample'}${edited ? ', edited' : ''}.`;
}

function ratio(numerator, denominator) {
  const n = Number(numerator);
  const d = Number(denominator);
  return Number.isFinite(n) && Number.isFinite(d) && d > 0 ? n / d : null;
}

function Stepper({ current, onSelect }) {
  return (
    <div className="stepper-wrap">
      <div className="stepper-meta">
        <span className="stepper-meta__count">Step {current} of {STEPS.length}</span>
        <span className="stepper-meta__title">{STEPS[current - 1]}</span>
      </div>
      <div className="stepper-progress" aria-hidden="true">
        <span className="stepper-progress__fill" style={{ '--progress': (current - 1) / (STEPS.length - 1) }} />
      </div>
    <ol className="stepper" aria-label="Application steps">
      {STEPS.map((label, index) => {
        const step = index + 1;
        const state = step < current ? 'done' : step === current ? 'current' : 'todo';
        return (
          <li key={label} className={`stepper__item stepper__item--${state}`}>
            <button
              type="button"
              className="stepper__button"
              onClick={() => onSelect(step)}
              disabled={state === 'todo'}
              aria-current={state === 'current' ? 'step' : undefined}
            >
              <span className="stepper__index" aria-hidden="true">
                {state === 'done' ? <Icon name="check" size={12} strokeWidth={2.5} /> : step}
              </span>
              <span className="stepper__label">{label}</span>
            </button>
          </li>
        );
      })}
    </ol>
    </div>
  );
}

function DerivedRatios({ data }) {
  const rows = [
    ['Credit / income', ratio(data.AMT_CREDIT, data.AMT_INCOME_TOTAL), (v) => `${v.toFixed(2)}×`],
    ['Monthly repayment / annual income', ratio(data.AMT_ANNUITY, data.AMT_INCOME_TOTAL), (v) => `${(v * 100).toFixed(1)}%`],
    ['Goods / credit', ratio(data.AMT_GOODS_PRICE, data.AMT_CREDIT), (v) => `${v.toFixed(2)}×`],
  ];
  return (
    <dl className="kv kv--compact">
      {rows.map(([label, value, format]) => (
        <div key={label} className="kv__row">
          <dt>{label}</dt>
          <dd className="ds-num">{value === null ? '—' : format(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function CreditHistoryStep({ enabled, onToggle, history, onChange, onNoRecords, errors }) {
  return (
    <fieldset className="form-section">
      <legend className="form-section__title ds-visually-hidden">Credit history</legend>
      <p className="history-intro">
        Optional. A summary of the applicant&rsquo;s credit history, as a bureau or core banking system would supply it.
        The serving model does not read it; the challenger model scores it in shadow, and the decision is unchanged.
      </p>
      <CheckboxField
        label="No credit history available"
        checked={!enabled}
        onChange={(checked) => onToggle(!checked)}
        hint="Nothing is sent, and the challenger scores the application on its main fields alone."
      />
      {enabled && (
        <div className="history-form">
          <div className="history-form__tools">
            <p className="ds-field__hint">Leave a field empty when it is not known. A bureau check that found nothing on file is recorded as zero loans and applications.</p>
            <Button size="sm" variant="secondary" onClick={onNoRecords}>No records on file</Button>
          </div>
          {HISTORY_GROUPS.map((group) => (
            <section key={group.title} className="history-form__group" aria-label={group.title}>
              <h3 className="history-form__title">{group.title}</h3>
              <div className="form-grid">
                {group.fields.map((field) => (
                  <NumberField
                    key={field.key}
                    label={field.label}
                    value={toFormValue(field.key, history[field.key])}
                    onChange={(v) => onChange(field.key, fromFormValue(field.key, v))}
                    min={0}
                    max={field.max != null ? field.max * (field.scale ?? 1) : undefined}
                    step={field.step}
                    unit={field.unit}
                    hint={field.hint}
                    error={errors[field.key]}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </fieldset>
  );
}

export default function IntakePage() {
  const navigate = useNavigate();
  const [sample, setSample] = useState('medium_risk');
  const [data, setData] = useState(DEFAULT_PRESETS.medium_risk.data);
  const [step, setStep] = useState(1);
  const [errors, setErrors] = useState({});
  // null, 'form' or a sample key: only one scoring request runs at a time.
  const [scoring, setScoring] = useState(null);
  const inFlight = useRef(false);
  const [sampleFailure, setSampleFailure] = useState(null);
  const [failure, setFailure] = useState(null);
  const [historyOn, setHistoryOn] = useState(false);
  const [history, setHistory] = useState({});
  const [described, setDescribed] = useState(false);
  const [fromText, setFromText] = useState(() => new Set());
  const payload = historyOn ? { ...data, ...providedHistory(history) } : data;

  const { hash } = useLocation();

  // Deferred so it runs after the app's scroll-to-top on route change.
  useEffect(() => {
    if (hash !== '#own-details') return undefined;
    const timer = setTimeout(() => scrollToId('own-details', { updateHash: false }));
    return () => clearTimeout(timer);
  }, [hash]);

  const notEmployed = Number(data.DAYS_EMPLOYED) === SENTINEL_DAYS_EMPLOYED;
  const set = (key) => (value) => {
    setData((current) => ({ ...current, [key]: value }));
    setFromText((current) => {
      if (!current.has(key)) return current;
      const next = new Set(current);
      next.delete(key);
      return next;
    });
    setErrors((current) => {
      if (!current[key]) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  const setHistoryField = (key, value) => {
    setHistory((current) => ({ ...current, [key]: value }));
    setErrors((current) => {
      if (!current[key]) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  // Samples carry no credit history: it is not derived from the dataset rows.
  const loadSample = (key) => {
    setDescribed(false);
    setFromText(new Set());
    setSample(key);
    setData(DEFAULT_PRESETS[key].data);
    setHistoryOn(false);
    setHistory({});
    setErrors({});
    setFailure(null);
  };

  // A verified description replaces the form (never mixed into a sample); the person reviews it.
  const handleFilled = (summary) => {
    setData(summary.data);
    setFromText(new Set(summary.filled));
    setDescribed(true);
    setHistoryOn(false);
    setHistory({});
    setErrors({});
    setFailure(null);
    setStep(1);
  };

  const goToStep = (target) => {
    setErrors(validateStep(target, data));
    setStep(target);
  };

  const fromTextBadge = (key) => (fromText.has(key) ? 'From your text' : undefined);

  const next = () => {
    const found = step === HISTORY_STEP ? (historyOn ? validateHistory(history) : {}) : validateStep(step, data);
    setErrors(found);
    if (Object.keys(found).length === 0) setStep((s) => Math.min(REVIEW_STEP, s + 1));
  };

  const score = async (source, applicant, onFailure) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setScoring(source);
    setFailure(null);
    setSampleFailure(null);
    try {
      const result = await assess(applicant);
      rememberPolicy(result.policy);
      navigate(`/cases/${result.assessment_id}`, { state: { result, applicant } });
    } catch (error) {
      onFailure(describeAssessError(error));
      inFlight.current = false;
      setScoring(null);
    }
  };

  const scoreSample = (key) => score(key, DEFAULT_PRESETS[key].data, (found) => setSampleFailure({ key, ...found }));

  const submit = (event) => {
    event.preventDefault();
    // The stepper lets you jump to Review, so check the required steps here too.
    for (const required of [1, 2, 3]) {
      const found = validateStep(required, data);
      if (Object.keys(found).length) {
        setErrors(found);
        setStep(required);
        return;
      }
    }
    score('form', payload, setFailure);
  };

  const sections = applicantSections(payload);
  const documents = submittedDocuments(payload);
  const historyCount = Object.keys(providedHistory(payload)).length;

  return (
    <div className="page page--intake">
      <PageHeader
        title="Assess an applicant"
        description="See whether a loan application would be approved, sent for review or rejected. Every result is saved to a permanent record."
      />

      <SampleCards scoring={scoring} failure={sampleFailure} onScore={scoreSample} />

      <section className="assess-own" aria-labelledby="own-details">
      <div className="assess-own__header">
        <h2 className="assess-heading" id="own-details">Enter your own details</h2>
        <div className="sample-picker">
          <span className="sample-picker__label" id="sample-label">Start from</span>
          <SegmentedControl size="sm" label="Start from a synthetic sample" value={described ? '' : sample} onChange={loadSample} options={SAMPLE_OPTIONS} />
        </div>
      </div>

      <p className="page-note">
        {described
          ? 'The form was filled from your description. Edit any field before running the assessment, or pick a synthetic sample to start over.'
          : `The form starts from a synthetic sample (${DEFAULT_PRESETS[sample].description.toLowerCase()}). Edit any field before running the assessment.`}
      </p>

      <DescribeBox onFilled={handleFilled} onGoToStep={goToStep} />

      <div className="intake">
        <form className="intake__form" onSubmit={submit} noValidate>
          <Stepper current={step} onSelect={(s) => { setErrors({}); setStep(s); }} />

          <Card className="intake__card">
            {step === 1 && (
              <fieldset className="form-section">
                <legend className="form-section__title ds-visually-hidden">Applicant</legend>
                <div className="form-grid">
                  <NumberField label="Household size" badge={fromTextBadge('CNT_FAM_MEMBERS')} value={data.CNT_FAM_MEMBERS} onChange={set('CNT_FAM_MEMBERS')} min={1} step={1} error={errors.CNT_FAM_MEMBERS} hint="People living in the home, including the applicant." />
                  <NumberField label="Children" badge={fromTextBadge('CNT_CHILDREN')} value={data.CNT_CHILDREN} onChange={set('CNT_CHILDREN')} min={0} step={1} error={errors.CNT_CHILDREN} />
                  <SelectField label="Housing" badge={fromTextBadge('NAME_HOUSING_TYPE')} value={data.NAME_HOUSING_TYPE} onChange={set('NAME_HOUSING_TYPE')} options={MODEL_CATEGORIES.NAME_HOUSING_TYPE} />
                  <SelectField label="Accompanied by" value={data.NAME_TYPE_SUITE} onChange={set('NAME_TYPE_SUITE')} options={MODEL_CATEGORIES.NAME_TYPE_SUITE} placeholder="Not recorded" />
                  <SelectField label="Owns real estate" badge={fromTextBadge('FLAG_OWN_REALTY')} value={data.FLAG_OWN_REALTY} onChange={set('FLAG_OWN_REALTY')} options={YES_NO} />
                  <SelectField
                    label="Owns a car"
                    badge={fromTextBadge('FLAG_OWN_CAR')}
                    value={data.FLAG_OWN_CAR}
                    onChange={(value) => setData((current) => ({ ...current, FLAG_OWN_CAR: value, OWN_CAR_AGE: value === 'Y' ? current.OWN_CAR_AGE : null }))}
                    options={YES_NO}
                  />
                  {data.FLAG_OWN_CAR === 'Y' && (
                    <NumberField label="Car age" badge={fromTextBadge('OWN_CAR_AGE')} value={data.OWN_CAR_AGE} onChange={set('OWN_CAR_AGE')} min={0} step={1} unit="yrs" hint="Leave empty if unknown; the model imputes it." />
                  )}
                  <NumberField
                    label="Time since last phone change"
                    value={daysPhoneToYears(data.DAYS_LAST_PHONE_CHANGE)}
                    onChange={(v) => set('DAYS_LAST_PHONE_CHANGE')(yearsToDaysPhone(v))}
                    min={0}
                    step={0.1}
                    unit="yrs"
                    error={errors.DAYS_LAST_PHONE_CHANGE}
                  />
                </div>
              </fieldset>
            )}

            {step === 2 && (
              <fieldset className="form-section">
                <legend className="form-section__title ds-visually-hidden">Income & employment</legend>
                <div className="form-grid">
                  <NumberField label="Annual income" badge={fromTextBadge('AMT_INCOME_TOTAL')} value={data.AMT_INCOME_TOTAL} onChange={set('AMT_INCOME_TOTAL')} min={1} max={MAX_INCOME} step={1000} error={errors.AMT_INCOME_TOTAL} hint="Amounts are in a single currency, in whole units, with no symbol." />
                  <SelectField label="Income type" badge={fromTextBadge('NAME_INCOME_TYPE')} value={data.NAME_INCOME_TYPE} onChange={set('NAME_INCOME_TYPE')} options={MODEL_CATEGORIES.NAME_INCOME_TYPE} placeholder={data.NAME_INCOME_TYPE == null ? 'Choose the income type' : undefined} error={errors.NAME_INCOME_TYPE} />
                  <SelectField label="Occupation" badge={fromTextBadge('OCCUPATION_TYPE')} value={data.OCCUPATION_TYPE} onChange={set('OCCUPATION_TYPE')} options={categoryOptions('OCCUPATION_TYPE')} placeholder="Not recorded" />
                  <SelectField label="Employer type" badge={fromTextBadge('ORGANIZATION_TYPE')} value={data.ORGANIZATION_TYPE} onChange={set('ORGANIZATION_TYPE')} options={categoryOptions('ORGANIZATION_TYPE')} hint={ORGANIZATION_NOTE} />
                  <div className="ds-field--wide form-employment">
                    <CheckboxField
                      label="Not employed or pensioner"
                      checked={notEmployed}
                      onChange={(checked) => set('DAYS_EMPLOYED')(checked ? SENTINEL_DAYS_EMPLOYED : yearsToDaysEmployed(1))}
                      hint="Recorded with the dataset's sentinel value; the model treats employment length as missing."
                    />
                    {!notEmployed && (
                      <NumberField
                        label="Employment length"
                        badge={fromTextBadge('DAYS_EMPLOYED')}
                        value={daysEmployedToYears(data.DAYS_EMPLOYED)}
                        onChange={(v) => set('DAYS_EMPLOYED')(yearsToDaysEmployed(v))}
                        min={0}
                        max={MAX_EMPLOYMENT_YEARS}
                        step={0.1}
                        unit="yrs"
                        error={errors.DAYS_EMPLOYED}
                      />
                    )}
                  </div>
                </div>
              </fieldset>
            )}

            {step === 3 && (
              <fieldset className="form-section">
                <legend className="form-section__title ds-visually-hidden">Loan request</legend>
                <div className="form-grid">
                  <SelectField label="Contract type" badge={fromTextBadge('NAME_CONTRACT_TYPE')} value={data.NAME_CONTRACT_TYPE} onChange={set('NAME_CONTRACT_TYPE')} options={MODEL_CATEGORIES.NAME_CONTRACT_TYPE} placeholder={data.NAME_CONTRACT_TYPE == null ? 'Choose the contract type' : undefined} error={errors.NAME_CONTRACT_TYPE} />
                  <NumberField label="Credit amount" badge={fromTextBadge('AMT_CREDIT')} value={data.AMT_CREDIT} onChange={set('AMT_CREDIT')} min={1} max={MAX_CREDIT} step={1000} error={errors.AMT_CREDIT} />
                  <NumberField label="Monthly repayment" badge={fromTextBadge('AMT_ANNUITY')} value={data.AMT_ANNUITY} onChange={set('AMT_ANNUITY')} min={0} max={MAX_ANNUITY} step={100} error={errors.AMT_ANNUITY} hint="The regular payment due each month (not the yearly total)." />
                  <NumberField label="Goods price" badge={fromTextBadge('AMT_GOODS_PRICE')} value={data.AMT_GOODS_PRICE} onChange={set('AMT_GOODS_PRICE')} min={0} max={MAX_GOODS_PRICE} step={1000} error={errors.AMT_GOODS_PRICE} hint="Price of goods financed, if any." />
                </div>
              </fieldset>
            )}

            {step === HISTORY_STEP && (
              <CreditHistoryStep
                enabled={historyOn}
                onToggle={(on) => { setHistoryOn(on); setErrors({}); }}
                history={history}
                onChange={setHistoryField}
                onNoRecords={() => { setHistory(noRecordsHistory()); setErrors({}); }}
                errors={errors}
              />
            )}

            {step === REVIEW_STEP && (
              <div className="form-section">
                <h3 className="form-section__title">Review</h3>
                <p className="form-section__lead">These are the exact inputs sent to the model.</p>
                <div className="review">
                  {sections.map((section, index) => (
                    <section key={section.title} className="review__section">
                      <header className="review__header">
                        <h3>{section.title}</h3>
                        {(index < 3 || section.title === 'Credit history') && (
                          <button type="button" className="link-button" onClick={() => setStep(index < 3 ? index + 1 : HISTORY_STEP)}>Edit</button>
                        )}
                      </header>
                      <dl className="kv">
                        {section.rows.map((row) => (
                          <div key={row.key} className="kv__row">
                            <dt>{row.label}</dt>
                            <dd className={row.missing ? 'is-missing' : 'ds-num'}>{row.value}</dd>
                          </div>
                        ))}
                      </dl>
                    </section>
                  ))}
                  {historyCount === 0 && (
                    <section className="review__section">
                      <header className="review__header">
                        <h3>Credit history</h3>
                        <button type="button" className="link-button" onClick={() => setStep(HISTORY_STEP)}>Edit</button>
                      </header>
                      <p className="review__text">Not provided</p>
                    </section>
                  )}
                  <section className="review__section">
                    <header className="review__header"><h3>Documents</h3></header>
                    <p className="review__text">{documents.length ? documents.join(', ') : 'None submitted'}</p>
                  </section>
                </div>
              </div>
            )}

            {step === REVIEW_STEP && !failure && (
              <div className="run-note">
                <div className="ds-eyebrow">When you run it</div>
                <p>
                  The inputs are validated, scored by the serving model, calibrated into a probability of default and
                  checked against the decision policy. The result, its explanation and the component versions are
                  written to the audit ledger, and you land on the recorded case. The challenger model then scores the
                  same inputs in shadow; its result is recorded alongside but never used for the decision.
                </p>
              </div>
            )}

            {failure && (
              <InlineAlert tone="error" title={failure.title} className="intake__alert">
                {failure.text}
                {failure.detail && (
                  <details className="alert-detail">
                    <summary>Engine response</summary>
                    <code>{failure.detail}</code>
                  </details>
                )}
              </InlineAlert>
            )}

            <div className="form-actions">
              {step > 1 ? (
                <Button variant="ghost" icon="chevronLeft" onClick={() => { setErrors({}); setStep((s) => s - 1); }}>Back</Button>
              ) : <span />}
              {step < REVIEW_STEP ? (
                <Button key="continue" variant="primary" onClick={next}>Continue</Button>
              ) : (
                <Button key="run" variant="primary" type="submit" loading={scoring === 'form'} disabled={scoring !== null}>Run assessment</Button>
              )}
            </div>
          </Card>
        </form>

        <aside className="intake__summary" aria-label="Application summary">
          <Card title="Application summary" subtitle={sampleSource(sample, data, described)}>
            <dl className="kv kv--compact">
              <div className="kv__row"><dt>Income</dt><dd className="ds-num">{formatAmount(data.AMT_INCOME_TOTAL) ?? '—'}</dd></div>
              <div className="kv__row"><dt>Credit</dt><dd className="ds-num">{formatAmount(data.AMT_CREDIT) ?? '—'}</dd></div>
              <div className="kv__row"><dt>Monthly repayment</dt><dd className="ds-num">{formatAmount(data.AMT_ANNUITY) ?? '—'}</dd></div>
              <div className="kv__row"><dt>Employment</dt><dd>{notEmployed ? 'Not employed / pensioner' : `${daysEmployedToYears(data.DAYS_EMPLOYED) ?? 0} yrs`}</dd></div>
              <div className="kv__row"><dt>Credit history</dt><dd>{historyCount ? `${historyCount} of ${HISTORY_FIELDS.length} fields` : 'Not provided'}</dd></div>
            </dl>
            <div className="intake__derived">
              <div className="ds-eyebrow">Derived</div>
              <DerivedRatios data={data} />
              <p className="ds-field__hint">Computed with the same ratios the model's feature pipeline uses.</p>
            </div>
          </Card>
        </aside>
      </div>
      </section>
    </div>
  );
}
