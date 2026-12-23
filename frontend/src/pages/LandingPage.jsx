import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import { API_BASE_URL } from '../api/client';
import Icon from '../design/components/Icon';
import SectionHeading from '../design/components/SectionHeading';
import StatTile from '../design/components/StatTile';
import TermNote from '../design/components/TermNote';
import { useSpotlight } from '../design/hooks/usePointerEffects';
import DecisionHero from '../design/viz/DecisionHero';
import DriverChart from '../design/viz/DriverChart';
import PdBandBar from '../design/viz/PdBandBar';
import ScenarioDelta from '../design/viz/ScenarioDelta';
import { ENGINE_FIXTURES } from '../lib/fixtures';
import { formatPct, shortHash } from '../lib/format';
import { GOVERNANCE } from '../lib/governance';
import { plainDecision } from '../lib/plain';
import { DEFAULT_PRESETS } from '../presets';
import LayeredCase from '../studio/LayeredCase';
import Rise3D from '../studio/Rise3D';
import ReadTheSculpture from '../studio/ReadTheSculpture';
import SculptureStage from '../studio/SculptureStage';
import '../studio/studio.css';
import './demo.css';
import './landing.css';

// Captured engine output for synthetic Sample B (see src/lib/fixtures.js). Shown only as a
// labelled example, never as live data.
const EXAMPLE = ENGINE_FIXTURES.medium_risk;
const EXAMPLE_APPLICANT = DEFAULT_PRESETS.medium_risk.data;
const EXAMPLE_CF = ENGINE_FIXTURES.medium_risk_counterfactual;

// The assessment pipeline in the order src/predict.py runs it, then audit persistence in
// backend/routers/assess.py. Each step names where it is visible in the workbench.
const WORKFLOW = [
  ['Application', 'file', 'Income, credit, employment, household and bureau fields from the Home Credit application table.', '/assess', 'Assess'],
  ['Validation', 'shield', 'Required fields, identifiers and domain rules are checked; invalid input is rejected before scoring.', '/assess', 'Intake errors'],
  ['Feature pipeline', 'sliders', 'Raw fields plus engineered ratios such as credit-to-income, then imputed and encoded: 55 model features.', '/model', 'Model'],
  ['Model score', 'tree', 'Gradient-boosted trees (XGBoost) produce a raw, class-weighted score.', '/model', 'Model'],
  ['Calibration', 'gauge', 'Platt scaling, fitted on a held-out validation split, turns the score into a probability of default.', '/cases', 'Case view'],
  ['Explanation', 'bars', 'TreeSHAP attributes the score to individual inputs; reason codes summarize the largest factors.', '/cases', 'Case view'],
  ['Decision policy', 'scale', 'Approve, manual review or reject from versioned PD thresholds. The current thresholds are illustrative.', '/model', 'Model'],
  ['Audit record', 'archive', 'Inputs, PD, decision, reason codes, component versions and the model bundle hash are written to the ledger.', '/cases', 'Cases'],
];

function StudioHero() {
  // On wide screens with the live scene the hero is a scroll track: its stage pins while the
  // scroll zooms the camera into the sculpture and the copy lifts away.
  const track = useRef(null);
  const [zoom, setZoom] = useState(false);
  return (
    <section ref={track} className="studio-hero" data-zoom={zoom ? 'on' : undefined} aria-labelledby="landing-title">
      <div className="studio-hero__stage">
        <SculptureStage track={track} onZoomChange={setZoom} />
        <div className="studio-hero__copy">
          <span className="studio-chip">Credit risk decision engine</span>
          <h1 id="landing-title" className="studio-hero__title">Should this loan be approved? See the decision, and why.</h1>
          <p className="studio-hero__lead">
            This project scores a loan application, decides approve, review or reject, explains the reasons in plain
            words, and keeps a permanent record.
          </p>
          <div className="landing-hero__actions">
            <Link to="/demo" className="ds-button ds-button--primary ds-button--md">
              <span className="ds-button__content">See a real decision <Icon name="arrowRight" size={16} /></span>
            </Link>
            <Link to="/assess#own-details" className="ds-button ds-button--secondary ds-button--md">
              <span className="ds-button__content">Try your own application</span>
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

function OneApplication() {
  return (
    <LayeredCase
      description="A made-up applicant, scored by the engine: what was decided, where the estimate falls, and what moved it."
      summary={plainDecision({ decision: EXAMPLE.decision, pd: EXAMPLE.pd, thresholds: EXAMPLE.policy.thresholds, policyRules: EXAMPLE.policy_rules })}
      note={<TermNote terms={['PD', 'SHAP']} />}
      caption="Example output for a synthetic sample (Sample B), captured from the engine."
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
  return (
    <>
      <p className="how__intro">Every assessment runs the same pipeline, in this order.</p>
      <ol className="workflow" aria-label="Assessment workflow steps">
        {WORKFLOW.map(([title, icon, text, to, where], index) => (
          <WorkflowStep key={title} index={index} title={title} icon={icon} text={text} to={to} where={where} last={index === WORKFLOW.length - 1} />
        ))}
      </ol>
    </>
  );
}

function Capability({ eyebrow, title, children, illustration, caption, flip = false }) {
  const spot = useSpotlight();
  return (
    <div className={`capability ${flip ? 'capability--flip' : ''}`}>
      <div className="capability__copy">
        <div className="ds-eyebrow">{eyebrow}</div>
        <h3 className="capability__title">{title}</h3>
        <div className="capability__text">{children}</div>
      </div>
      <figure className="capability__figure">
        <div className="capability__panel ds-spotlight" {...spot}>{illustration}</div>
        <figcaption className="landing-caption">{caption}</figcaption>
      </figure>
    </div>
  );
}

function Capabilities() {
  return (
    <>
      <p className="how__intro">Illustrations use real engine output for a synthetic sample application.</p>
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
    </>
  );
}

function Limits() {
  return (
    <>
      <p className="how__intro">The same statements appear on the Model page.</p>
      <dl className="limits">
        {GOVERNANCE.map(([label, text]) => (
          <div key={label} className="limits__item">
            <dt>{label}</dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

// The technical detail, closed by default. Each id is a link target (the bar and /#id open it).
const DISCLOSURES = [
  ['workflow', 'From application to record', 'The eight steps every application goes through, from the form to the saved record.', Workflow],
  ['capabilities', 'What an analyst sees', 'The estimate, the reasons behind it, what would change it, and where it came from.', Capabilities],
  ['sculpture', 'How to read the sculpture', 'What each glass crystal in the picture at the top stands for.', ReadTheSculpture],
  ['limits', 'What this system does not claim', 'The limits of this project, stated plainly.', Limits],
];

function HowItWorks() {
  return (
    <section className="landing-section how" aria-labelledby="how-title">
      <SectionHeading
        id="how-title"
        eyebrow="How it works"
        title="From a form to a decision you can check"
        description="A model estimates how likely the applicant is to have trouble repaying. Fixed rules turn that estimate into approve, review or reject, and the result is recorded."
      />
      <Link to="/model" className="how__more">See the model in detail <Icon name="arrowRight" size={16} /></Link>
      <div className="how__list">
        {DISCLOSURES.map(([id, title, teaser, Body]) => (
          <details key={id} id={id} className="how__item ds-slab">
            <summary className="how__summary">
              <h3 className="how__title">{title}</h3>
              <span className="how__teaser">{teaser}</span>
            </summary>
            <div className="how__body"><Body /></div>
          </details>
        ))}
      </div>
    </section>
  );
}

function Closing() {
  return (
    <Rise3D as="section" tilt={18} className="landing-closing ds-slab">
      <h2 className="landing-closing__title">Start with an application.</h2>
      <p className="landing-closing__text">Load a synthetic sample, adjust any field, and follow the case from score to audit record.</p>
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

/**
 * A /#id address (on load or on hashchange) opens that disclosure and scrolls to it. The hero
 * grows once its scene loads, so the scroll repeats until the page settles or the visitor acts.
 */
function useHashDisclosure() {
  useEffect(() => {
    const inputs = ['wheel', 'touchstart', 'pointerdown', 'keydown'];
    let observer;
    let settle;
    const release = () => {
      observer?.disconnect();
      clearTimeout(settle);
      inputs.forEach((name) => window.removeEventListener(name, release));
    };
    const show = () => {
      release();
      const el = document.getElementById(window.location.hash.slice(1));
      if (!(el instanceof HTMLDetailsElement)) return;
      el.open = true;
      const scroll = () => el.scrollIntoView?.({ behavior: 'instant', block: 'start' });
      scroll();
      if (typeof ResizeObserver === 'undefined') return;
      observer = new ResizeObserver(scroll);
      observer.observe(el.closest('.landing'));
      settle = setTimeout(release, 3000);
      inputs.forEach((name) => window.addEventListener(name, release, { passive: true }));
    };
    // Deferred: the app scrolls to the top on route change, in an effect that runs after this one.
    const first = setTimeout(show, 0);
    window.addEventListener('hashchange', show);
    return () => {
      clearTimeout(first);
      release();
      window.removeEventListener('hashchange', show);
    };
  }, []);
}

/** One silent request so a sleeping server starts waking before the visitor clicks through. */
function useWakeEngine() {
  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      try {
        await fetch(`${API_BASE_URL}/health`, { signal: controller.signal });
      } catch {
        // Only a head start: the pages that need the engine report their own failures.
      }
    })();
    return () => controller.abort();
  }, []);
}

export default function LandingPage() {
  useWakeEngine();
  useHashDisclosure();
  return (
    <div className="landing studio-stage">
      <StudioHero />
      <OneApplication />
      <HowItWorks />
      <Closing />
    </div>
  );
}
