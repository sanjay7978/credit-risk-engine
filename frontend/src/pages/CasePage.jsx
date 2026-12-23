import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';

import { getAssessment, simulate } from '../api/client';
import PageHeader from '../app/PageHeader';
import Button from '../design/components/Button';
import Card from '../design/components/Card';
import CopyButton from '../design/components/CopyButton';
import { useToast } from '../design/components/toastContext';
import InlineAlert from '../design/components/InlineAlert';
import SegmentedControl from '../design/components/SegmentedControl';
import TermNote from '../design/components/TermNote';
import Skeleton from '../design/components/Skeleton';
import DecisionHero from '../design/viz/DecisionHero';
import DriverChart from '../design/viz/DriverChart';
import PdBandBar from '../design/viz/PdBandBar';
import { plainDecision } from '../lib/plain';
import { recallPolicy, rememberPolicy } from '../lib/policyCache';
import { onSectionLinkClick, scrollToId } from '../lib/scroll';
import { formatDateTime, shortId } from '../lib/time';
import NextSteps from './case/NextSteps';
import OodPanel from './case/OodPanel';
import UncertaintyPanel from './case/UncertaintyPanel';
import PrincipalReasons from './case/PrincipalReasons';
import ReviewPanel from './case/ReviewPanel';
import { ApplicantRecord, RecordDetails } from './case/RecordPanels';
import CaseBar from './case/CaseBar';
import CaseTabs from './case/CaseTabs';
import NoLetter from './case/NoLetter';
import TopReasons from './case/TopReasons';
import CounterofferPanel from './case/CounterofferPanel';
import DemoTour from './case/DemoTour';
import { letterKind } from '../lib/letters';
import LetterPanel from './case/LetterPanel';
import RiskMapPanel from './case/RiskMapPanel';
import ScenarioLab from './case/ScenarioLab';
import ShadowPanel from './case/ShadowPanel';
import './demo.css';
import './case.css';

const NO_OFFERS = [];

function useCaseRecord(id) {
  const [state, setState] = useState({ status: 'loading', id });
  useEffect(() => {
    const controller = new AbortController();
    getAssessment(id, { signal: controller.signal })
      .then((data) => setState({ status: 'ready', id, data }))
      .catch((error) => {
        if (error?.name === 'AbortError') return;
        setState({ status: error.status === 404 ? 'notfound' : 'error', id, error });
      });
    return () => controller.abort();
  }, [id]);
  // A navigation to a different case shows loading until its own request resolves.
  return state.id === id ? state : { status: 'loading', id };
}

/**
 * Recompute the recorded application through /assess/simulate (never audited). This yields
 * the thresholds of the policy the API serves now, and a reproducibility check against the
 * recorded PD.
 */
function useRecompute(record) {
  const [state, setState] = useState({ status: 'idle' });
  const recordId = record?.assessment_id;
  useEffect(() => {
    if (!record) return undefined;
    const controller = new AbortController();
    simulate({ applicant: record.applicant_data, modifications: {} }, { signal: controller.signal })
      .then((data) => {
        rememberPolicy(data.policy);
        setState({ status: 'ready', recordId: record.assessment_id, data });
      })
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', recordId: record.assessment_id, message: error.message });
      });
    return () => controller.abort();
  }, [record]);
  if (!record) return { status: 'idle' };
  return state.recordId === recordId ? state : { status: 'loading' };
}

/** Copies the case's address (never the tour switch) and says so. */
async function copyCaseLink(caseId, notify) {
  const url = `${window.location.origin}/cases/${caseId}`;
  try {
    await navigator.clipboard.writeText(url);
    notify({ title: 'Link copied', message: 'Anyone with the link can view this case.', tone: 'success' });
  } catch {
    window.prompt('Copy this link', url);
  }
}

function CaseSkeleton() {
  return (
    <div className="case" aria-busy="true">
      <p className="ds-visually-hidden" role="status">Loading case…</p>
      <div className="case__top">
        <Card><Skeleton width="30%" height={12} /><div style={{ height: 16 }} /><Skeleton width="45%" height={44} /><div style={{ height: 16 }} /><Skeleton lines={2} height={10} /></Card>
        <Card><Skeleton lines={4} height={10} /></Card>
      </div>
      <Card><Skeleton height={60} /></Card>
    </div>
  );
}

/** Hard policy rules (src/decision.py) that kept this case from being approved on the model's score alone. */
function PolicyRuleNotice({ rules, decision, pd, thresholds }) {
  if (!rules?.length) return null;
  const wouldApprove = thresholds ? pd < thresholds.approve_threshold : false;
  const routed = decision === 'MANUAL_REVIEW';
  return (
    <InlineAlert tone="info" title="Policy rule applied" className="case__notice">
      {rules.map((rule) => rule.description).join(' ')}
      {routed ? ` ${wouldApprove ? 'The model alone would have approved. ' : ''}Routed to manual review.` : ' The decision stays a decline.'}
    </InlineAlert>
  );
}

export default function CasePage() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const notify = useToast();
  const [labDemo, setLabDemo] = useState(0);
  const runTourDemo = useCallback((kind) => {
    if (kind === 'scenario') setLabDemo((n) => n + 1);
  }, []);
  const [searchParams, setSearchParams] = useSearchParams();
  const touring = searchParams.has('tour');
  const closeTour = useCallback(() => {
    setSearchParams((current) => {
      const next = new URLSearchParams(current);
      next.delete('tour');
      return next;
    }, { replace: true });
  }, [setSearchParams]);
  const record = useCaseRecord(id);
  const data = record.status === 'ready' ? record.data : null;
  const recompute = useRecompute(data);
  const [detail, setDetail] = useState('plain');
  const [recordedReview, setRecordedReview] = useState(null);
  const review = recordedReview?.assessment_id === id ? recordedReview : data?.review ?? null;
  const [issuedOffer, setIssuedOffer] = useState(null);
  const counteroffer = issuedOffer?.assessment_id === id ? issuedOffer : data?.counteroffer ?? null;
  const declined = review ? review.final_decision === 'REJECT' : data?.decision !== 'APPROVE';

  // Risk map: counteroffers are pinned on it (the issued one, else those the search found), and
  // a picked cell loads into the scenario lab. A fresh object each pick re-applies the same cell;
  // a pick belongs to its case, so it never carries over to the next case opened.
  const [foundOffers, setFoundOffersState] = useState({ id: null, offers: [] });
  const setFoundOffers = useCallback((offers) => setFoundOffersState({ id, offers }), [id]);
  const mapOffers = useMemo(() => (counteroffer
    ? [{ amount: counteroffer.offered_amount, months: counteroffer.months, apr: counteroffer.apr }]
    : foundOffers.id === id ? foundOffers.offers : NO_OFFERS), [counteroffer, foundOffers, id]);
  const [labPick, setLabPick] = useState({ id: null, terms: null });
  const labTerms = labPick.id === id ? labPick.terms : null;
  const tryTerms = useCallback((cell) => {
    // The request cell is the application as submitted: show the lab's baseline, not a scenario.
    const terms = cell.is_request ? { asSubmitted: true } : { amount: cell.amount, months: cell.months, payment: cell.payment };
    setLabPick({ id, terms });
    requestAnimationFrame(() => scrollToId('scenario-lab', { updateHash: false }));
  }, [id]);

  // The sections this page is showing, for the guided tour (reasons and the letter depend on the case).
  const tourSections = ['decision', 'policy', 'counteroffer', 'drivers', ...(declined ? ['reasons'] : []), 'scenario-lab',
    ...(data && letterKind({ decision: data.decision, review, counteroffer, principal: data.principal_reasons }) ? ['letter'] : [])];

  // The open tab belongs to its case: the next case opened starts on the explanation.
  const [picked, setPicked] = useState({ id: null, tab: 'explanation' });
  const tab = picked.id === id ? picked.tab : 'explanation';
  const openTab = useCallback((next) => setPicked({ id, tab: next }), [id]);

  // A #section in the address opens its tab, once the case is on screen.
  const readyId = data?.assessment_id;
  useEffect(() => {
    if (!readyId) return undefined;
    const follow = (hash) => {
      if (hash.length > 1) scrollToId(hash.slice(1), { updateHash: false });
    };
    if (!touring) follow(location.hash);
    const onHashChange = () => follow(window.location.hash);
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, [readyId, location.hash, touring]);

  const justAssessed = location.state?.result?.assessment_id === id;

  const recalled = data ? recallPolicy(data.policy_version) : null;
  const served = recompute.status === 'ready' ? recompute.data.policy : null;
  // Only use thresholds the API returned for the exact policy version this case recorded.
  const policy = served?.policy_version === data?.policy_version ? served : recalled;
  const thresholds = policy?.thresholds ?? null;
  const policyRetired = served && data && served.policy_version !== data.policy_version && !recalled;

  // An underwriter who overturned an automatic decision makes "so this one was" misleading.
  const overturned = review && data && data.decision !== 'MANUAL_REVIEW' && review.final_decision !== data.decision;
  const plain = data && !overturned
    ? plainDecision({ decision: data.decision, pd: data.calibrated_pd, thresholds, policyRules: data.policy_rules })
    : null;

  const hasLetter = Boolean(data && letterKind({ decision: data.decision, review, counteroffer, principal: data.principal_reasons }));
  const crumb = <Link to="/cases" className="crumb-link">Cases</Link>;

  if (record.status === 'loading') {
    return (
      <div className="page">
        <PageHeader breadcrumb={crumb} title={`Case ${shortId(id)}`} />
        <CaseSkeleton />
      </div>
    );
  }

  if (record.status === 'notfound') {
    return (
      <div className="page">
        <PageHeader breadcrumb={crumb} title="Case not found" />
        <InlineAlert tone="info" title="No audit record with this ID">
          <code>{id}</code> is not in the ledger. It may have been mistyped, or recorded in a different database.
        </InlineAlert>
      </div>
    );
  }

  if (record.status === 'error') {
    return (
      <div className="page">
        <PageHeader breadcrumb={crumb} title={`Case ${shortId(id)}`} />
        <InlineAlert tone="error" title={record.error.status === 503 ? 'Audit ledger unavailable' : 'Could not load this case'} action={<Button size="sm" onClick={() => window.location.reload()}>Retry</Button>}>
          {record.error.message}
        </InlineAlert>
      </div>
    );
  }

  return (
    <div className="page">
      <PageHeader
        breadcrumb={crumb}
        title={`Case ${shortId(data.assessment_id)}`}
        meta={
          <>
            <span>Recorded {formatDateTime(data.created_at)}</span>
            <span className="inline-copy"><code className="mono">{data.assessment_id}</code><CopyButton value={data.assessment_id} label="Copy assessment ID" /></span>
          </>
        }
        actions={(
          <div className="case-actions">
            <Button variant="ghost" icon="copy" title="Anyone with the link can view this case" onClick={() => copyCaseLink(data.assessment_id, notify)}>Copy link</Button>
            <Button variant="secondary" icon="plus" onClick={() => navigate('/assess')}>New assessment</Button>
          </div>
        )}
      />

      {justAssessed && (
        <InlineAlert tone="success" title="Recorded in the audit ledger" className="case__notice">
          The model assessment was written with ID <code>{data.assessment_id}</code>.
        </InlineAlert>
      )}

      <PolicyRuleNotice rules={data.policy_rules} decision={data.decision} pd={data.calibrated_pd} thresholds={thresholds} />

      <CaseBar record={data} tab={tab} onSelect={openTab} />

      <div className="case">
        <div id="decision" className="case-first">
          {plain && <p className="plain-decision">{plain}</p>}
          <div className="case-first__grid">
            <div className="case-area case-area--hero">
              <DecisionHero
                decision={data.decision}
                riskCategory={data.risk_category}
                pd={data.calibrated_pd}
                thresholds={thresholds}
                policyVersion={data.policy_version}
                actions={<a href="#scenario-lab" onClick={onSectionLinkClick} className="ds-button ds-button--secondary ds-button--sm hero-link"><span className="ds-button__content">What if</span></a>}
              />
            </div>
            <TopReasons decision={data.decision} reasonCodes={data.reason_codes} applicant={data.applicant_data} />
          </div>
        </div>

        <CaseTabs
          tab={tab}
          onSelect={openTab}
          badges={data.decision === 'MANUAL_REVIEW' && !review ? { audit: 'Review needed' } : {}}
          panels={{
            explanation: (
              <>
                {!review && (
                  <NextSteps decision={data.decision} reasonCodes={data.reason_codes} applicant={data.applicant_data} thresholds={thresholds} uncertainty={data.uncertainty} />
                )}
                <div className="case-cols">
                  <div className="case-col">
                    <Card as="section" id="policy" eyebrow="Calibrated PD" title="Where the estimate sits in the policy" subtitle="Bands and labels come from the policy thresholds returned by the API.">
                      <TermNote terms={['PD']} className="case-term" />
                      {thresholds ? (
                        <PdBandBar pd={data.calibrated_pd} thresholds={thresholds} policyVersion={data.policy_version} range={data.uncertainty?.status === 'ok' ? data.uncertainty.range : null} />
                      ) : policyRetired ? (
                        <InlineAlert tone="info" title="Policy thresholds unavailable">
                          This case was decided under <code>{data.policy_version}</code>, but the API now serves <code>{served.policy_version}</code>. Thresholds are not stored with audit records, so the bands are not drawn.
                        </InlineAlert>
                      ) : recompute.status === 'error' ? (
                        <InlineAlert tone="info" title="Policy thresholds unavailable">The engine could not be reached to read the policy thresholds. The recorded decision above is unaffected.</InlineAlert>
                      ) : (
                        <Skeleton height={88} radius={10} />
                      )}
                    </Card>

                    <Card
                      as="section"
                      id="drivers"
                      eyebrow="Explanation"
                      title="Why the model assessed this risk"
                      subtitle="Factors that moved the model’s score for this applicant. They describe the model’s behavior, not causes."
                      actions={<SegmentedControl size="sm" label="Detail level" value={detail} onChange={setDetail} options={[{ value: 'plain', label: 'Plain' }, { value: 'technical', label: 'Technical' }]} />}
                      footer="TreeSHAP attributions on the uncalibrated model’s log-odds, as recorded. Bar length is relative to the largest factor shown."
                    >
                      <TermNote terms={['SHAP']} className="case-term" />
                      <DriverChart codes={data.reason_codes} applicant={data.applicant_data} showTechnical={detail === 'technical'} />
                    </Card>

                    {declined && (
                      <PrincipalReasons principal={data.principal_reasons} decision={review?.final_decision === 'REJECT' ? 'REJECT' : data.decision} />
                    )}
                  </div>
                  <div className="case-col">
                    <UncertaintyPanel uncertainty={data.uncertainty} />
                    <OodPanel ood={data.ood_assessment} />
                  </div>
                </div>
              </>
            ),
            counteroffer: (
              <>
                <CounterofferPanel record={data} offer={counteroffer} onIssued={setIssuedOffer} onOffers={setFoundOffers} />
                {recompute.status === 'ready' && thresholds ? (
                  <ScenarioLab
                    applicant={data.applicant_data}
                    baseline={{ pd: recompute.data.original.pd, decision: recompute.data.original.decision }}
                    thresholds={thresholds}
                    policyVersion={data.policy_version}
                    demoSignal={labDemo}
                    loadTerms={labTerms}
                  />
                ) : recompute.status === 'error' ? (
                  <Card as="section" id="scenario-lab" eyebrow="Scenario lab" title="Scenarios unavailable">
                    <InlineAlert tone="info">Scenarios need the decision engine, which could not be reached: {recompute.message}</InlineAlert>
                  </Card>
                ) : (
                  <Card as="section" id="scenario-lab" eyebrow="Scenario lab" title="Preparing scenarios">
                    <Skeleton lines={3} height={10} />
                  </Card>
                )}
                <RiskMapPanel applicant={data.applicant_data} offers={mapOffers} onTry={tryTerms} />
              </>
            ),
            letter: (
              <div className="case-letter">
                {hasLetter
                  ? <LetterPanel record={data} review={review} counteroffer={counteroffer} letter={data.letter} />
                  : <NoLetter decision={review?.final_decision ?? data.decision} />}
              </div>
            ),
            audit: (
              <>
                <div className="case-cols">
                  <div className="case-col">
                    <ReviewPanel record={data} review={review} onRecorded={setRecordedReview} />
                    <RecordDetails record={data} recompute={recompute} />
                  </div>
                  <div className="case-col">
                    <ShadowPanel shadow={data.shadow} record={data} />
                  </div>
                </div>
                <section id="record" className="case-record" aria-label="Submitted application">
                  <ApplicantRecord applicant={data.applicant_data} />
                </section>
              </>
            ),
          }}
        />
      </div>

      {touring && <DemoTour sections={tourSections} onClose={closeTour} onDemo={runTourDemo} />}
    </div>
  );
}
