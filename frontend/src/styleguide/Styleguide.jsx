import { useState } from 'react';

import { DEFAULT_PRESETS } from '../presets';
import { formatAmount, formatPct, shortHash } from '../lib/format';
import Badge from '../design/components/Badge';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import CopyButton from '../design/components/CopyButton';
import DecisionPill from '../design/components/DecisionPill';
import Dialog from '../design/components/Dialog';
import SegmentedControl from '../design/components/SegmentedControl';
import Skeleton from '../design/components/Skeleton';
import Slider from '../design/components/Slider';
import Stat from '../design/components/Stat';
import StatTile from '../design/components/StatTile';
import StatusBadge, { StatusDot } from '../design/components/StatusBadge';
import SectionHeading from '../design/components/SectionHeading';
import { useSpotlight, useTilt } from '../design/hooks/usePointerEffects';
import ToastProvider from '../design/components/ToastProvider';
import Tooltip from '../design/components/Tooltip';
import { useToast } from '../design/components/toastContext';
import { useThemePreference } from '../design/hooks/useThemePreference';
import DecisionHero from '../design/viz/DecisionHero';
import DriverChart from '../design/viz/DriverChart';
import PdBandBar from '../design/viz/PdBandBar';
import ScenarioDelta from '../design/viz/ScenarioDelta';
import { ENGINE_FIXTURES } from '../lib/fixtures';

const PRESET_OPTIONS = [
  { value: 'low_risk', label: 'Low risk' },
  { value: 'medium_risk', label: 'Medium risk' },
  { value: 'high_risk', label: 'High risk' },
];

const THEME_OPTIONS = [
  { value: 'system', label: 'System', icon: 'monitor' },
  { value: 'light', label: 'Light', icon: 'sun' },
  { value: 'dark', label: 'Dark', icon: 'moon' },
];

const SWATCHES = [
  ['Surfaces', ['page', 'surface-1', 'surface-2', 'surface-3', 'border', 'border-strong']],
  ['Text', ['text-1', 'text-2', 'text-3']],
  ['Accent (interactive only)', ['accent', 'accent-hover', 'accent-text', 'accent-tint']],
  ['Decision', ['approve', 'approve-ink', 'approve-tint', 'review', 'review-ink', 'review-tint', 'reject', 'reject-ink', 'reject-tint']],
  ['Data', ['viz-adverse', 'viz-mitigating', 'viz-axis', 'viz-grid', 'viz-marker']],
];

const TYPE_SCALE = [
  ['48 · Display', 'var(--ds-text-48)', 600, '15.43%'],
  ['32 · Title', 'var(--ds-text-32)', 600, 'Case overview'],
  ['24 · Heading', 'var(--ds-text-24)', 600, 'Why the model assessed this risk'],
  ['20 · Subheading', 'var(--ds-text-20)', 600, 'Model-based scenario'],
  ['16 · Body strong', 'var(--ds-text-16)', 500, 'Manual review recommended by policy'],
  ['14 · Body', 'var(--ds-text-14)', 400, 'Calibrated probability of default from the champion bundle.'],
  ['13 · UI', 'var(--ds-text-13)', 500, 'Credit bureau enquiries (last quarter)'],
  ['12 · Caption', 'var(--ds-text-12)', 500, 'Log-odds contribution (uncalibrated model)'],
];

// What-if result observed from the running engine (/assess/simulate): synthetic medium preset
// with AMT_CREDIT 450,000 -> 300,000. Decision unchanged.
const WHATIF_NO_CROSSING = {
  baseline: { pd: 0.1374, decision: 'MANUAL_REVIEW' },
  scenario: { pd: 0.1283, decision: 'MANUAL_REVIEW' },
  changes: [{ feature: 'AMT_CREDIT', original_value: 450000, new_value: 300000, pct_change: -33.3 }],
};

// Synthetic, clearly labelled edge cases for the never-fabricate driver rules.
const SYNTHETIC_DRIVERS = {
  applicant: { ...DEFAULT_PRESETS.low_risk.data, NAME_INCOME_TYPE: 'Pensioner', OWN_CAR_AGE: null, OCCUPATION_TYPE: null },
  codes: [
    { feature: 'NAME_INCOME_TYPE_Working', direction: 'decreases_risk', shap_value: -0.081, reason: '' },
    { feature: 'OWN_CAR_AGE', direction: 'increases_risk', shap_value: 0.064, reason: '' },
    { feature: 'OCCUPATION_TYPE_Laborers', direction: 'increases_risk', shap_value: 0.042, reason: '' },
    { feature: 'credit_to_income', direction: 'increases_risk', shap_value: 0.118, reason: '' },
    { feature: 'SOME_UNKNOWN_FEATURE', direction: 'decreases_risk', shap_value: -0.021, reason: '' },
  ],
};

function Section({ id, eyebrow, title, description, children }) {
  return (
    <section id={id} className="sg-section" aria-labelledby={`${id}-title`}>
      <header className="sg-section__header">
        <div className="ds-eyebrow">{eyebrow}</div>
        <h2 id={`${id}-title`} className="sg-section__title">{title}</h2>
        {description && <p className="sg-section__description">{description}</p>}
      </header>
      {children}
    </section>
  );
}

function Foundations() {
  return (
    <>
      <div className="sg-grid sg-grid--swatches">
        {SWATCHES.map(([group, names]) => (
          <Card key={group} title={group}>
            <div className="sg-swatches">
              {names.map((name) => (
                <div key={name} className="sg-swatch">
                  <span className="sg-swatch__chip" style={{ background: `var(--ds-${name})` }} />
                  <code className="sg-swatch__name">--ds-{name}</code>
                </div>
              ))}
            </div>
          </Card>
        ))}
      </div>

      <Card title="Type scale" subtitle="Inter with optical sizing; tabular figures for every number that updates or aligns.">
        <div className="sg-type">
          {TYPE_SCALE.map(([name, size, weight, sample]) => (
            <div key={name} className="sg-type__row">
              <span className="sg-type__meta">{name}</span>
              <span className="sg-type__sample" style={{ fontSize: size, fontWeight: weight }}>{sample}</span>
            </div>
          ))}
          <div className="sg-type__row">
            <span className="sg-type__meta">Mono · IDs &amp; hashes</span>
            <code className="sg-type__mono">champion-v1.0.0 · 6638420e4c05…</code>
          </div>
        </div>
      </Card>

      <div className="sg-grid sg-grid--3">
        <Card title="Spacing" subtitle="4px base grid">
          <div className="sg-spacing">
            {[1, 2, 3, 4, 6, 8, 12, 16].map((n) => (
              <div key={n} className="sg-spacing__row">
                <code>{n * 4}px</code>
                <span className="sg-spacing__bar" style={{ width: `var(--ds-space-${n})` }} />
              </div>
            ))}
          </div>
        </Card>
        <Card title="Elevation & radius" subtitle="Dark mode relies on surface steps, not heavy shadow.">
          <div className="sg-elevation">
            {[1, 2, 3].map((n) => (
              <div key={n} className="sg-elevation__tile" style={{ boxShadow: `var(--ds-shadow-${n})` }}>
                <code>shadow-{n}</code>
              </div>
            ))}
          </div>
        </Card>
        <Card title="Motion" subtitle="Explains state changes; never delays information.">
          <ul className="sg-list">
            <li><code>fast 120ms</code> hover, press, color</li>
            <li><code>base 180ms</code> exits, toggles</li>
            <li><code>slow 240ms</code> dialogs, callouts, toasts</li>
            <li><code>data 420ms</code> number tween, marker travel</li>
            <li>All durations become 0 with <code>prefers-reduced-motion</code>.</li>
          </ul>
        </Card>
      </div>
    </>
  );
}

function DepthDemo() {
  const tilt = useTilt();
  const spot = useSpotlight();
  return (
    <div className="sg-grid sg-grid--2">
      <div className="ds-card ds-tilt sg-depth" {...tilt}>
        <div className="ds-card__body">
          <div className="ds-eyebrow">useTilt</div>
          <p className="sg-muted">Up to 3° perspective, decorative surfaces only. Off for touch and reduced motion.</p>
        </div>
      </div>
      <div className="ds-card ds-spotlight ds-card--interactive sg-depth" {...spot}>
        <div className="ds-card__body">
          <div className="ds-eyebrow">useSpotlight + interactive card</div>
          <p className="sg-muted">Soft highlight follows the cursor; 1px lift on hover.</p>
        </div>
      </div>
    </div>
  );
}

function ToastDemo() {
  const notify = useToast();
  return (
    <div className="sg-row">
      <Button size="sm" onClick={() => notify({ title: 'Assessment recorded', message: 'Audit ID 3f7ffd2a… saved to the ledger.', tone: 'success' })}>
        Success
      </Button>
      <Button size="sm" onClick={() => notify({ title: 'Scenario updated', message: 'Scenario PD recalculated.', tone: 'info' })}>
        Info
      </Button>
      <Button size="sm" onClick={() => notify({ title: 'Profile outside training range', message: 'Advisory only; PD unchanged.', tone: 'warning' })}>
        Warning
      </Button>
      <Button size="sm" onClick={() => notify({ title: 'Decision not recorded', message: 'Audit persistence failed. Retry before acting.', tone: 'error' })}>
        Error
      </Button>
    </div>
  );
}

function Components() {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [target, setTarget] = useState('APPROVE');
  const [credit, setCredit] = useState(406598);
  const [statKey, setStatKey] = useState(0);

  return (
    <div className="sg-grid sg-grid--2">
      <Card title="Buttons" subtitle="Primary for the one main action per view.">
        <div className="sg-stack">
          <div className="sg-row">
            <Button variant="primary" icon="arrowRight">Run assessment</Button>
            <Button>Secondary</Button>
            <Button variant="ghost">Ghost</Button>
          </div>
          <div className="sg-row">
            <Button variant="primary" size="sm">Small primary</Button>
            <Button size="sm" icon="copy">With icon</Button>
            <Button variant="primary" loading>Saving</Button>
            <Button disabled>Disabled</Button>
          </div>
        </div>
      </Card>

      <Card title="Decisions & badges" subtitle="Decisions always carry icon + label + color.">
        <div className="sg-stack">
          <div className="sg-row">
            <DecisionPill decision="APPROVE" />
            <DecisionPill decision="MANUAL_REVIEW" />
            <DecisionPill decision="REJECT" />
          </div>
          <div className="sg-row">
            <DecisionPill decision="APPROVE" size="lg" />
            <DecisionPill decision="MANUAL_REVIEW" size="lg" />
            <DecisionPill decision="REJECT" size="lg" />
          </div>
          <div className="sg-row">
            <Badge>Derived</Badge>
            <Badge tone="accent">illustrative_policy_v1</Badge>
            <Badge tone="approve" icon="check">Recorded</Badge>
            <Badge tone="review" icon="warning">Advisory</Badge>
            <Badge tone="reject" icon="close">Not recorded</Badge>
          </div>
        </div>
      </Card>

      <Card
        title="Stats"
        subtitle="Count-up for figures; screen readers get only the final value."
        actions={<Button size="sm" variant="ghost" onClick={() => setStatKey((k) => k + 1)}>Replay</Button>}
      >
        <div className="sg-row sg-row--spread" key={statKey}>
          <Stat label="Calibrated PD" value={0.1543} format={(v) => formatPct(v)} size="lg" />
          <Stat label="Credit amount" value={406598} format={(v) => formatAmount(v)} />
          <Stat label="Reason codes" value={6} format={(v) => String(Math.round(v))} caption="3 adverse · 3 mitigating" />
        </div>
      </Card>

      <Card title="Loading" subtitle="Skeletons mirror the final layout; the live label is announced.">
        <p className="ds-visually-hidden" role="status">Loading assessment…</p>
        <div className="sg-stack">
          <Skeleton width="40%" height={12} />
          <Skeleton width="55%" height={36} radius={8} />
          <Skeleton lines={3} height={10} />
        </div>
      </Card>

      <Card title="Controls" subtitle="Segmented control (radio group) and slider (native range).">
        <div className="sg-stack">
          <SegmentedControl
            label="Target decision"
            value={target}
            onChange={setTarget}
            options={[
              { value: 'APPROVE', label: 'Approve' },
              { value: 'MANUAL_REVIEW', label: 'Manual review' },
            ]}
          />
          <Slider
            label="Credit amount"
            value={credit}
            min={100000}
            max={800000}
            step={5000}
            onChange={setCredit}
            format={(v) => formatAmount(v)}
            hint="Currency-neutral; the source data does not specify a currency."
          />
        </div>
      </Card>

      <Card title="Tiles & status" subtitle="StatTile for figures; one status vocabulary everywhere.">
        <div className="sg-stack">
          <div className="sg-grid sg-grid--3">
            <StatTile label="Approve" value="83" caption="54% of recorded cases" tone="approve" />
            <StatTile label="Manual review" value="55" caption="36%" tone="review" />
            <StatTile label="Loading" loading />
          </div>
          <div className="sg-row">
            <StatusDot status="ok" label="Engine online" />
            <StatusDot status="error" label="Engine unreachable" />
            <StatusDot status="pending" label="Checking…" />
          </div>
          <div className="sg-row">
            <StatusBadge status="ok">Passed</StatusBadge>
            <StatusBadge status="warn">Advisory</StatusBadge>
            <StatusBadge status="error">Not recorded</StatusBadge>
            <StatusBadge>Unregistered</StatusBadge>
          </div>
        </div>
      </Card>

      <Card title="Depth" subtitle="Restrained pointer effects.">
        <SectionHeading eyebrow="SectionHeading" title="Where the estimate sits" description="Eyebrow, title, description and actions." />
        <div style={{ height: 16 }} />
        <DepthDemo />
      </Card>

      <Card title="Overlays" subtitle="Tooltip (hover/focus, Esc), dialog (native, focus-trapped), toasts (polite live region).">
        <div className="sg-stack">
          <div className="sg-row">
            <Tooltip content="Log-odds contribution (uncalibrated model): +0.240">
              <Button size="sm" variant="secondary" icon="info">Hover or focus me</Button>
            </Tooltip>
            <Button size="sm" onClick={() => setDialogOpen(true)}>Open dialog</Button>
            <span className="sg-inline">
              <code className="ds-code">{shortHash('6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270')}</code>
              <CopyButton value="6638420e4c0522d5807f22eaddbbbce1f69295065ea8f363f077533e98e19270" label="Copy bundle hash" />
            </span>
          </div>
          <ToastDemo />
        </div>
        <Dialog
          open={dialogOpen}
          onClose={() => setDialogOpen(false)}
          title="Discard scenario changes?"
          description="Your adjusted inputs will be reset to the submitted application."
          footer={
            <>
              <Button variant="ghost" onClick={() => setDialogOpen(false)}>Keep editing</Button>
              <Button variant="primary" onClick={() => setDialogOpen(false)}>Discard changes</Button>
            </>
          }
        >
          <p className="sg-muted">The recorded assessment and its audit entry are not affected.</p>
        </Dialog>
      </Card>
    </div>
  );
}

function Showcase() {
  const [presetKey, setPresetKey] = useState('medium_risk');
  const [technical, setTechnical] = useState('plain');
  const [replay, setReplay] = useState(0);
  const result = ENGINE_FIXTURES[presetKey];
  const applicant = DEFAULT_PRESETS[presetKey].data;
  const cf = ENGINE_FIXTURES.medium_risk_counterfactual;

  return (
    <>
      <div className="sg-toolbar">
        <SegmentedControl label="Applicant fixture" value={presetKey} onChange={setPresetKey} options={PRESET_OPTIONS} />
        <Button size="sm" variant="ghost" onClick={() => setReplay((r) => r + 1)}>Replay motion</Button>
      </div>

      <div className="sg-showcase" key={`${presetKey}-${replay}`}>
        <DecisionHero
          decision={result.decision}
          riskCategory={result.risk_category}
          pd={result.pd}
          thresholds={result.policy.thresholds}
          policyVersion={result.policy.policy_version}
          meta={
            <>
              <span>Bundle <code className="ds-code">{result.bundle_id}</code></span>
              <span className="sg-inline">
                Hash <code className="ds-code">{shortHash(result.bundle_hash)}</code>
                <CopyButton value={result.bundle_hash} label="Copy bundle hash" />
              </span>
              <span>Calibration <code className="ds-code">{result.calibration_version}</code></span>
              <span>Features <code className="ds-code">{result.feature_pipeline_version}</code></span>
            </>
          }
        />

        <Card
          eyebrow="Question 2"
          title="Where does the calibrated PD sit in the policy?"
          subtitle="Bands and labels come from the policy thresholds in the API response."
        >
          <PdBandBar pd={result.pd} thresholds={result.policy.thresholds} policyVersion={result.policy.policy_version} />
        </Card>

        <Card
          eyebrow="Question 3"
          title="Why did the model assess this risk?"
          subtitle="Factors that moved the model’s score for this applicant. They describe the model’s behavior, not causes."
          actions={
            <SegmentedControl
              size="sm"
              label="Detail level"
              value={technical}
              onChange={setTechnical}
              options={[
                { value: 'plain', label: 'Plain' },
                { value: 'technical', label: 'Technical' },
              ]}
            />
          }
          footer="Attributions are TreeSHAP values on the uncalibrated model’s log-odds. Bar length is relative to the largest factor shown."
        >
          <DriverChart codes={result.reason_codes} applicant={applicant} showTechnical={technical === 'technical'} />
        </Card>
      </div>

      <div className="sg-grid sg-grid--2 sg-showcase" key={`scenario-${replay}`}>
        <Card eyebrow="Scenario lab" title="Nearest model-based scenario" subtitle="Counterfactual search, medium-risk fixture, target: Approve.">
          <ScenarioDelta
            baseline={{ pd: cf.current.pd, decision: cf.current.decision }}
            scenario={{ pd: cf.counterfactual.pd, decision: cf.counterfactual.decision }}
            thresholds={cf.policy.thresholds}
            policyVersion={cf.policy.policy_version}
            changes={cf.changes}
          />
        </Card>
        <Card eyebrow="Scenario lab" title="What-if: no threshold crossed" subtitle="Credit amount lowered; decision unchanged.">
          <ScenarioDelta
            baseline={WHATIF_NO_CROSSING.baseline}
            scenario={WHATIF_NO_CROSSING.scenario}
            thresholds={cf.policy.thresholds}
            policyVersion={cf.policy.policy_version}
            changes={WHATIF_NO_CROSSING.changes}
          />
        </Card>
      </div>
    </>
  );
}

function EdgeCases() {
  const thresholds = { approve_threshold: 0.1, review_threshold: 0.2 };
  return (
    <div className="sg-grid sg-grid--2">
      <Card title="Driver value rules" subtitle="Synthetic inputs, not engine output.">
        <DriverChart codes={SYNTHETIC_DRIVERS.codes} applicant={SYNTHETIC_DRIVERS.applicant} />
      </Card>
      <div className="sg-stack">
        <Card title="PD exactly at the approve threshold" subtitle="10.00% → manual review (PD < 10% approves).">
          <PdBandBar pd={0.1} thresholds={thresholds} policyVersion="illustrative_policy_v1" />
        </Card>
        <Card title="High PD expands the axis" subtitle="49.2% is the highest benchmark PD; axis extends and is labelled.">
          <PdBandBar pd={0.492} thresholds={thresholds} policyVersion="illustrative_policy_v1" />
        </Card>
        <Card title="Different policy thresholds" subtitle="5% / 30% policy; nothing is hard-coded.">
          <PdBandBar pd={0.1543} thresholds={{ approve_threshold: 0.05, review_threshold: 0.3 }} policyVersion="alt_policy_example" />
        </Card>
      </div>
    </div>
  );
}

export default function Styleguide() {
  const [theme, setTheme] = useThemePreference();
  return (
    <ToastProvider>
      <div className="sg-page">
        <header className="sg-topbar">
          <div className="sg-topbar__brand">
            <span className="sg-logo" aria-hidden="true" />
            <div>
              <div className="sg-topbar__title">Credit Risk Workbench</div>
              <div className="sg-topbar__subtitle">Design system · D1 styleguide</div>
            </div>
            <Badge tone="accent">Dev only</Badge>
          </div>
          <nav className="sg-topbar__nav" aria-label="Styleguide sections">
            <a href="#showcase">Showcase</a>
            <a href="#foundations">Foundations</a>
            <a href="#components">Components</a>
            <a href="#edge-cases">Edge cases</a>
          </nav>
          <SegmentedControl size="sm" label="Theme" value={theme} onChange={setTheme} options={THEME_OPTIONS} />
        </header>

        <main className="sg-main">
          <Section id="showcase" eyebrow="Showcase" title="Assessment case, built from real engine output" description="Fixtures captured from the local champion-v1.0.0 engine for the three dataset presets. The layout follows the Case View's questions: decision, calibrated PD, drivers, then scenarios.">
            <Showcase />
          </Section>
          <Section id="foundations" eyebrow="Foundations" title="Tokens" description="Scoped to .ds-root. Light and dark are designed separately; data and decision colors pass the palette validator in both modes.">
            <Foundations />
          </Section>
          <Section id="components" eyebrow="Components" title="Core components">
            <Components />
          </Section>
          <Section id="edge-cases" eyebrow="Edge cases" title="Rules under pressure" description="Synthetic scenarios that exercise boundary and honesty rules.">
            <EdgeCases />
          </Section>
        </main>
      </div>
    </ToastProvider>
  );
}
