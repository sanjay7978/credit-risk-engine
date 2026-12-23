import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import InlineAlert from '../design/components/InlineAlert';
import DecisionHero from '../design/viz/DecisionHero';
import { openDemoCase } from '../lib/demoCase';
import { describeAssessError } from '../lib/errors';
import { ENGINE_FIXTURES } from '../lib/fixtures';
import { plainDecision } from '../lib/plain';
import './demo.css';

// Captured engine output for the sample the demo scores. Always labelled: it is not this visit's result.
const EXAMPLE = ENGINE_FIXTURES.high_risk;

/** The landing page's one click: opens a live decision, showing a saved one while it is scored. */
export default function DemoPage() {
  const navigate = useNavigate();
  const [failure, setFailure] = useState(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    openDemoCase().then(
      (id) => { if (current) navigate(`/cases/${id}`, { replace: true }); },
      (error) => { if (current) setFailure(describeAssessError(error)); },
    );
    return () => { current = false; };
  }, [navigate, attempt]);

  const plain = plainDecision({ decision: EXAMPLE.decision, pd: EXAMPLE.pd, thresholds: EXAMPLE.policy.thresholds, policyRules: EXAMPLE.policy_rules });

  return (
    <div className="page">
      <PageHeader title="A real decision" description="One made-up applicant, scored by the engine." />
      {failure ? (
        <InlineAlert
          tone="error"
          title={failure.title}
          action={<Button size="sm" onClick={() => { setFailure(null); setAttempt((n) => n + 1); }}>Retry</Button>}
        >
          {failure.text}
        </InlineAlert>
      ) : (
        <p className="demo-status" role="status">Scoring this applicant live now. If the server was asleep, this can take up to a minute.</p>
      )}
      <section className="demo-example" aria-label="Saved example">
        <p className="demo-example__label"><strong>Saved example</strong> Captured earlier from the engine. This is not a live result.</p>
        {plain && <p className="plain-decision">{plain}</p>}
        <DecisionHero
          decision={EXAMPLE.decision}
          riskCategory={EXAMPLE.risk_category}
          pd={EXAMPLE.pd}
          thresholds={EXAMPLE.policy.thresholds}
          policyVersion={EXAMPLE.policy.policy_version}
        />
      </section>
    </div>
  );
}
