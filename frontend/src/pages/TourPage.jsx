import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { assess, getAssessment } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import InlineAlert from '../design/components/InlineAlert';
import Skeleton from '../design/components/Skeleton';
import { describeAssessError } from '../lib/errors';
import { rememberPolicy } from '../lib/policyCache';
import { TOUR_CASE_KEY } from '../lib/tour';
import { DEFAULT_PRESETS } from '../presets';

function storedCaseId() {
  try {
    return window.localStorage.getItem(TOUR_CASE_KEY);
  } catch {
    return null;
  }
}

function rememberCaseId(id) {
  try {
    window.localStorage.setItem(TOUR_CASE_KEY, id);
  } catch {
    /* private mode: the tour just creates a new case next time */
  }
}

/**
 * Sets up the demo case for the guided tour and opens it with the tour switched on. A case
 * from an earlier tour is reused, so repeat visitors don't fill the ledger.
 */
export default function TourPage() {
  const navigate = useNavigate();
  const [failure, setFailure] = useState(null);
  const [attempt, setAttempt] = useState(0);

  /** Opens the tour case; resolves to a failure description when it can't, otherwise null. */
  const start = useCallback(async (signal) => {
    const open = (id) => navigate(`/cases/${id}?tour=1`, { replace: true });
    const known = storedCaseId();
    if (known) {
      try {
        await getAssessment(known, { signal });
        open(known);
        return null;
      } catch (error) {
        if (error?.name === 'AbortError') return null;
        // Not found (or unreachable): fall through and create a fresh demo case.
      }
    }
    try {
      const result = await assess(DEFAULT_PRESETS.high_risk.data, { signal, source: 'tour' });
      rememberPolicy(result.policy);
      rememberCaseId(result.assessment_id);
      open(result.assessment_id);
      return null;
    } catch (error) {
      return error?.name === 'AbortError' ? null : describeAssessError(error);
    }
  }, [navigate]);

  useEffect(() => {
    const controller = new AbortController();
    start(controller.signal).then((problem) => {
      if (problem && !controller.signal.aborted) setFailure(problem);
    });
    return () => controller.abort();
  }, [start, attempt]);

  return (
    <div className="page">
      <PageHeader title="Guided tour" description="A two-minute walk through one declined application, from the decision to the letter." />
      {failure ? (
        <InlineAlert
          tone="error"
          title={failure.title}
          action={<Button size="sm" onClick={() => { setFailure(null); setAttempt((n) => n + 1); }}>Retry</Button>}
        >
          {failure.text} <Link to="/overview">Back to the overview</Link>.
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
