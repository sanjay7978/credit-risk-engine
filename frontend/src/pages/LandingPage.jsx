import { Link } from 'react-router-dom';

import Icon from '../design/components/Icon';
import SectionHeading from '../design/components/SectionHeading';
import StatTile from '../design/components/StatTile';
import { usePrefersReducedMotion } from '../design/hooks/usePrefersReducedMotion';
import { useSpotlight } from '../design/hooks/usePointerEffects';
import { useReveal } from '../design/hooks/useReveal';
import DecisionHero from '../design/viz/DecisionHero';
import DriverChart from '../design/viz/DriverChart';
import PdBandBar from '../design/viz/PdBandBar';
import ScenarioDelta from '../design/viz/ScenarioDelta';
import { ENGINE_FIXTURES } from '../lib/fixtures';
import { formatPct, shortHash } from '../lib/format';
import { GOVERNANCE } from '../lib/governance';
import { DEFAULT_PRESETS } from '../presets';
import LayeredCase from '../studio/LayeredCase';
import LightRail from '../studio/LightRail';
import LitPanel from '../studio/LitPanel';
import Rise3D from '../studio/Rise3D';
import ReadTheSculpture from '../studio/ReadTheSculpture';
import SculptureStage from '../studio/SculptureStage';
import { useMediaQuery } from '../studio/hooks';
import { useSculpture } from '../studio/sculpture';
import '../studio/studio.css';

// Captured engine output for dataset Sample B (see src/lib/fixtures.js). Shown only as a
// labelled example, never as live data.
const EXAMPLE = ENGINE_FIXTURES.medium_risk;
const EXAMPLE_APPLICANT = DEFAULT_PRESETS.medium_risk.data;
const EXAMPLE_CF = ENGINE_FIXTURES.medium_risk_counterfactual;

// The assessment pipeline in the order src/predict.py runs it, then audit persistence in
// backend/main.py. Each step names where it is visible in the workbench.
const WORKFLOW = [
  ['Application', 'file', 'Income, credit, employment, household and bureau fields from the Home Credit application table.', '/assess', 'New assessment'],
  ['Validation', 'shield', 'Required fields, identifiers and domain rules are checked; invalid input is rejected before scoring.', '/assess', 'Intake errors'],
  ['Feature pipeline', 'sliders', 'Raw fields plus engineered ratios such as credit-to-income, then imputed and encoded: 55 model features.', '/model', 'Model & system'],
  ['Model score', 'tree', 'Gradient-boosted trees (XGBoost) produce a raw, class-weighted score.', '/model', 'Model & system'],
  ['Calibration', 'gauge', 'Platt scaling, fitted on a held-out validation split, turns the score into a probability of default.', '/cases', 'Case view'],
  ['Explanation', 'bars', 'TreeSHAP attributes the score to individual inputs; reason codes summarize the largest factors.', '/cases', 'Case view'],
  ['Decision policy', 'scale', 'Approve, manual review or reject from versioned PD thresholds. The current thresholds are illustrative.', '/model', 'Model & system'],
  ['Audit record', 'archive', 'Inputs, PD, decision, reason codes, component versions and the model bundle hash are written to the ledger.', '/cases', 'Cases'],
];

function Reveal({ as: Tag = 'section', className = '', children, ...rest }) {
  const { ref, className: revealClass } = useReveal();
  return (
    <Tag ref={ref} className={`${className} ${revealClass}`} {...rest}>
      {children}
    </Tag>
  );
}

function SculptureLegend() {
  const meta = useSculpture()?.meta;
  return (
    <div className="studio-legend ds-slab">
      <ul className="studio-legend__keys" aria-hidden="true">
        <li><span className="studio-legend__gem studio-legend__gem--approve" />Approve</li>
        <li><span className="studio-legend__gem studio-legend__gem--review" />Manual review</li>
        <li><span className="studio-legend__gem studio-legend__gem--reject" />Reject</li>
      </ul>
      <p className="studio-legend__caption">
        {meta ? `${meta.rows.toLocaleString('en-US')} held-out applications scored by ${meta.bundle_id}.` : 'Held-out applications scored by the champion model.'}
        {' '}Distance from the center is calibrated PD; the rings mark the 10% and 20% thresholds.
      </p>
      <p className="studio-legend__note">
        Built on the public Home Credit Default Risk dataset. Decision thresholds are illustrative project settings.
      </p>
    </div>
  );
}

function StudioHero() {
  return (
    <section className="studio-hero" aria-labelledby="landing-title">
      <SculptureStage />
      <div className="studio-hero__copy">
        <span className="studio-chip">Credit risk decision engine</span>
        <h1 id="landing-title" className="studio-hero__title">Every credit decision calibrated, explained and on the record.</h1>
        <p className="studio-hero__lead">
          The engine scores a loan application, turns the score into a calibrated probability of default, applies a
          versioned decision policy, explains which inputs moved the model, and writes the outcome to an audit ledger.
        </p>
        <div className="landing-hero__actions">
          <Link to="/overview" className="ds-button ds-button--primary ds-button--md">
            <span className="ds-button__content">Open workbench <Icon name="arrowRight" size={16} /></span>
          </Link>
          <Link to="/assess" className="ds-button ds-button--secondary ds-button--md">
            <span className="ds-button__content">Run an assessment</span>
          </Link>
        </div>
      </div>
      <SculptureLegend />
    </section>
  );
}

function OneApplication() {
  return (
    <LayeredCase
      caption="Example output for a dataset sample (Sample B), captured from the engine."
      layers={[
        {
          key: 'decision',
          label: 'Decision',
          content: (
            <DecisionHero
              decision={EXAMPLE.decision}
              riskCategory={EXAMPLE.risk_category}
              pd={EXAMPLE.pd}
              thresholds={EXAMPLE.policy.thresholds}
              policyVersion={EXAMPLE.policy.policy_version}
            />
          ),
        },
        {
          key: 'policy',
          label: 'Policy bands',
          content: <div className="layered__card ds-slab"><PdBandBar pd={EXAMPLE.pd} thresholds={EXAMPLE.policy.thresholds} policyVersion={EXAMPLE.policy.policy_version} /></div>,
        },
        {
          key: 'drivers',
          label: 'Explanation',
          content: <div className="layered__card ds-slab"><DriverChart codes={EXAMPLE.reason_codes} applicant={EXAMPLE_APPLICANT} /></div>,
        },
      ]}
    />
  );
}

function WorkflowStep({ index, title, icon, text, to, where, last }) {
  const spot = useSpotlight();
  return (
    <li className={`workflow__step ds-spotlight ${last ? 'is-last' : ''}`} style={{ '--i': index }} {...spot}>
      <div className="workflow__head">
        <span className="workflow__badge" aria-hidden="true"><Icon name={icon} size={18} /></span>
        <span className="workflow__index" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
      </div>
      <h3 className="workflow__title">{title}</h3>
      <p className="workflow__text">{text}</p>
      <Link to={to} className="workflow__link">
        <span>{where}</span>
        <Icon name="arrowRight" size={14} />
      </Link>
    </li>
  );
}

function Workflow() {
  const reduced = usePrefersReducedMotion();
  const wide = useMediaQuery('(min-width: 1024px)');
  if (wide && !reduced) return <LightRail steps={WORKFLOW} />;
  return (
    <Reveal id="workflow" className="landing-section" aria-labelledby="workflow-title">
      <SectionHeading
        id="workflow-title"
        eyebrow="Workflow"
        title="From application to audit record"
        description="Every assessment runs the same pipeline, in this order."
      />
      <ol className="workflow" aria-label="Assessment workflow steps">
        {WORKFLOW.map(([title, icon, text, to, where], index) => (
          <WorkflowStep key={title} index={index} title={title} icon={icon} text={text} to={to} where={where} last={index === WORKFLOW.length - 1} />
        ))}
      </ol>
    </Reveal>
  );
}

function Capability({ eyebrow, title, children, illustration, caption, flip = false }) {
  const spot = useSpotlight();
  return (
    <Reveal className={`capability ${flip ? 'capability--flip' : ''}`}>
      <div className="capability__copy">
        <div className="ds-eyebrow">{eyebrow}</div>
        <h3 className="capability__title">{title}</h3>
        <div className="capability__text">{children}</div>
      </div>
      <figure className="capability__figure">
        <LitPanel flip={flip}>
          <div className="capability__panel ds-spotlight" {...spot}>{illustration}</div>
        </LitPanel>
        <figcaption className="landing-caption">{caption}</figcaption>
      </figure>
    </Reveal>
  );
}

function Capabilities() {
  return (
    <section id="capabilities" className="landing-section" aria-labelledby="capabilities-title">
      <SectionHeading
        id="capabilities-title"
        eyebrow="Capabilities"
        title="What an analyst sees for each application"
        description="Illustrations use real engine output for a dataset sample."
      />
      <div className="capabilities">
        <Capability
          eyebrow="Calibrated PD"
          title="A probability, not just a score"
          caption="Sample B: the raw model score and the calibrated PD for the same application."
          illustration={(
            <div className="capability__tiles">
              <StatTile label="Raw model score" value={formatPct(EXAMPLE.raw_probability)} caption="Uncalibrated, class-weighted" tone="neutral" />
              <StatTile label="Calibrated PD" value={formatPct(EXAMPLE.pd)} caption="Platt scaling, used for decisions" tone="review" />
            </div>
          )}
        >
          <p>
            Training up-weights defaults, so raw scores run far above observed default rates. Platt scaling, fitted on
            held-out data, maps each score to a probability of default. Every decision uses the calibrated value.
          </p>
        </Capability>

        <Capability
          flip
          eyebrow="Explainability"
          title="Which inputs moved the estimate"
          caption="Sample B: recorded TreeSHAP attributions. Derived features are tagged; values shown only where they map to an input."
          illustration={<DriverChart codes={EXAMPLE.reason_codes} applicant={EXAMPLE_APPLICANT} />}
        >
          <p>
            TreeSHAP attributions show the factors that raised or lowered the model’s score for this applicant. They
            describe the model’s behavior, not causes, and the language stays non-causal throughout.
          </p>
        </Capability>

        <Capability
          eyebrow="What-If analysis"
          title="How the estimate responds to changes"
          caption="Sample B: the nearest scenario found by the search, replayed through the same pipeline."
          illustration={(
            <ScenarioDelta
              baseline={{ pd: EXAMPLE_CF.current.pd, decision: EXAMPLE_CF.current.decision }}
              scenario={{ pd: EXAMPLE_CF.counterfactual.pd, decision: EXAMPLE_CF.counterfactual.decision }}
              thresholds={EXAMPLE_CF.policy.thresholds}
              policyVersion={EXAMPLE_CF.policy.policy_version}
              changes={EXAMPLE_CF.changes}
            />
          )}
        >
          <p>
            Adjust credit, income, annuity, goods price or employment length and see the calibrated PD and policy
            decision update. A nearest-scenario search finds the smallest change on a fixed grid that reaches a target
            decision. Scenarios are model-based, never recorded, and not recommendations.
          </p>
        </Capability>

        <Capability
          flip
          eyebrow="Auditability"
          title="Every decision traceable to what produced it"
          caption="Sample B: the provenance an audit record carries."
          illustration={(
            <dl className="kv provenance-example">
              <div className="kv__row"><dt>Model bundle</dt><dd><code className="mono">{EXAMPLE.bundle_id}</code></dd></div>
              <div className="kv__row"><dt>Bundle SHA-256</dt><dd><code className="mono">{shortHash(EXAMPLE.bundle_hash, 20)}</code></dd></div>
              <div className="kv__row"><dt>Calibration</dt><dd><code className="mono">{EXAMPLE.calibration_version}</code></dd></div>
              <div className="kv__row"><dt>Feature pipeline</dt><dd><code className="mono">{EXAMPLE.feature_pipeline_version}</code></dd></div>
              <div className="kv__row"><dt>Decision policy</dt><dd><code className="mono">{EXAMPLE.policy.policy_version}</code></dd></div>
            </dl>
          )}
        >
          <p>
            Each assessment is written to a ledger with its inputs, PD, decision, reason codes and the versions of every
            component. The model bundle is verified against its SHA-256 manifest when it loads, and a readiness check
            confirms the database and bundle on request.
          </p>
        </Capability>
      </div>
    </section>
  );
}

function Limits() {
  return (
    <Reveal id="limits" className="landing-section" aria-labelledby="limits-title">
      <SectionHeading
        id="limits-title"
        eyebrow="Limits"
        title="What this system does not claim"
        description="The same statements appear on the Model & system page."
      />
      <dl className="limits">
        {GOVERNANCE.map(([label, text], i) => (
          <Rise3D key={label} index={i} tilt={40} className="limits__item">
            <dt>{label}</dt>
            <dd>{text}</dd>
          </Rise3D>
        ))}
      </dl>
    </Reveal>
  );
}

function Closing() {
  return (
    <Rise3D as="section" tilt={18} className="landing-closing ds-slab">
      <h2 className="landing-closing__title">Start with an application.</h2>
      <p className="landing-closing__text">Load a dataset sample, adjust any field, and follow the case from score to audit record.</p>
      <div className="landing-hero__actions">
        <Link to="/assess" className="ds-button ds-button--primary ds-button--md">
          <span className="ds-button__content">Run an assessment</span>
        </Link>
        <Link to="/cases" className="ds-button ds-button--secondary ds-button--md">
          <span className="ds-button__content">Browse recorded cases</span>
        </Link>
      </div>
    </Rise3D>
  );
}

export default function LandingPage() {
  return (
    <div className="landing studio-stage">
      <StudioHero />
      <ReadTheSculpture />
      <OneApplication />
      <Workflow />
      <Capabilities />
      <Limits />
      <Closing />
    </div>
  );
}
