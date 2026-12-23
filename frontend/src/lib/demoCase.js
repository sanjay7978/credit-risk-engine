/** The demo case behind /tour and /demo: a declined sample applicant, scored once per browser. */
import { assess, getAssessment } from '../api/client';
import { DEFAULT_PRESETS } from '../presets';
import { rememberPolicy } from './policyCache';
import { TOUR_CASE_KEY } from './tour';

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
    /* private mode: the next visit just creates a new case */
  }
}

async function setUp() {
  const known = storedCaseId();
  if (known) {
    try {
      await getAssessment(known);
      return known;
    } catch {
      // Not found (or unreachable): fall through and create a fresh demo case.
    }
  }
  const result = await assess(DEFAULT_PRESETS.high_risk.data, { source: 'tour' });
  rememberPolicy(result.policy);
  rememberCaseId(result.assessment_id);
  return result.assessment_id;
}

let pending = null;

/**
 * Resolves to the demo case's id. Callers share one in-flight setup, and it is never aborted: an
 * aborted POST can still be recorded, so a second effect run or visit must not send another.
 */
export function openDemoCase() {
  pending ??= setUp().finally(() => {
    pending = null;
  });
  return pending;
}
