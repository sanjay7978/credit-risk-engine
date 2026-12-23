import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import InlineAlert from '../design/components/InlineAlert';
import Skeleton from '../design/components/Skeleton';
import { openDemoCase } from '../lib/demoCase';
import { describeAssessError } from '../lib/errors';

/**
 * Sets up the demo case for the guided tour and opens it with the tour switched on. A case
 * from an earlier visit is reused, so repeat visitors don't fill the ledger.
 */
export default function TourPage() {
  const navigate = useNavigate();
  const [failure, setFailure] = useState(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    openDemoCase().then(
      (id) => { if (current) navigate(`/cases/${id}?tour=1`, { replace: true }); },
      (error) => { if (current) setFailure(describeAssessError(error)); },
    );
    return () => { current = false; };
  }, [navigate, attempt]);

  return (
    <div className="page">
      <PageHeader title="Guided tour" description="A two-minute walk through one declined application, from the decision to the letter." />
      {failure ? (
        <InlineAlert
          tone="error"
          title={failure.title}
          action={<Button size="sm" onClick={() => { setFailure(null); setAttempt((n) => n + 1); }}>Retry</Button>}
        >
          {failure.text} <Link to="/assess">Back to Assess</Link>.
        </InlineAlert>
      ) : (
        <div role="status" aria-busy="true">
          <p className="muted">Setting up your demo case…</p>
          <Skeleton lines={3} height={12} />
        </div>
      )}
    </div>
  );
}
