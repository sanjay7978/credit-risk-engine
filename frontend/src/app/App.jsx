import { LazyMotion, MotionConfig } from 'motion/react';
import { lazy, useEffect } from 'react';
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom';

import ToastProvider from '../design/components/ToastProvider';
import LandingPage from '../pages/LandingPage';
import PublicLayout from './PublicLayout';
import SectionTabs from './SectionTabs';
import Shell from './Shell';

const CasePage = lazy(() => import('../pages/CasePage'));
const ChallengerPage = lazy(() => import('../pages/ChallengerPage'));
const DemoPage = lazy(() => import('../pages/DemoPage'));
const GuidePage = lazy(() => import('../pages/GuidePage'));
const IntakePage = lazy(() => import('../pages/IntakePage'));
const LedgerPage = lazy(() => import('../pages/LedgerPage'));
const ModelPage = lazy(() => import('../pages/ModelPage'));
const MonitoringPage = lazy(() => import('../pages/MonitoringPage'));
const PricingPage = lazy(() => import('../pages/PricingPage'));
const ReviewQueuePage = lazy(() => import('../pages/ReviewQueuePage'));
const TourPage = lazy(() => import('../pages/TourPage'));

const loadMotionFeatures = () => import('./motionFeatures').then((module) => module.default);

// Specific patterns come before the general ones they overlap with.
const TITLES = [
  [/^\/$/, 'Credit Risk Decision Engine'],
  [/^\/assess/, 'Assess'],
  [/^\/cases\/review/, 'Review queue'],
  [/^\/cases\/[^/]+/, 'Case'],
  [/^\/cases/, 'Cases'],
  [/^\/model\/challenger/, 'Champion vs challenger'],
  [/^\/model\/monitoring/, 'Monitoring'],
  [/^\/model/, 'Model'],
  [/^\/business-impact/, 'Business impact'],
  [/^\/demo/, 'A real decision'],
  [/^\/guide/, 'AI guide'],
  [/^\/tour/, 'Guided tour'],
];

const CASE_TABS = [['/cases', 'All cases'], ['/cases/review', 'Review queue']];
const MODEL_TABS = [['/model', 'Overview'], ['/model/challenger', 'Challenger'], ['/model/monitoring', 'Monitoring']];
const MOVED = [
  ['overview', '/cases'],
  ['review', '/cases/review'],
  ['challenger', '/model/challenger'],
  ['monitoring', '/model/monitoring'],
  ['pricing', '/business-impact'],
];

/** Per-route document title, and focus moved to main content on navigation. */
function useRouteAnnouncements() {
  const { pathname } = useLocation();
  useEffect(() => {
    const match = TITLES.find(([pattern]) => pattern.test(pathname));
    document.title = `${match ? match[1] : 'Not found'} · Credit Risk Workbench`;
    document.getElementById('main')?.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [pathname]);
}

/** An old address: forward to the new one, keeping the query and hash, without a history entry. */
function Redirect({ to }) {
  const { search, hash } = useLocation();
  return <Navigate to={{ pathname: to, search, hash }} replace />;
}

function NotFound() {
  return (
    <div className="page">
      <h1 className="page-header__title">Page not found</h1>
      <p className="page-header__description">There is nothing at this address. <Link to="/assess">Assess an applicant</Link>.</p>
    </div>
  );
}

export default function App() {
  useRouteAnnouncements();
  return (
    <MotionConfig reducedMotion="user">
      <LazyMotion features={loadMotionFeatures} strict>
        <ToastProvider>
          <Routes>
            <Route element={<PublicLayout />}>
              <Route index element={<LandingPage />} />
            </Route>
            <Route element={<Shell />}>
              <Route path="assess" element={<IntakePage />} />
              <Route element={<SectionTabs label="Cases sections" tabs={CASE_TABS} />}>
                <Route path="cases" element={<LedgerPage />} />
                <Route path="cases/review" element={<ReviewQueuePage />} />
              </Route>
              <Route path="cases/:id" element={<CasePage />} />
              <Route element={<SectionTabs label="Model sections" tabs={MODEL_TABS} />}>
                <Route path="model" element={<ModelPage />} />
                <Route path="model/challenger" element={<ChallengerPage />} />
                <Route path="model/monitoring" element={<MonitoringPage />} />
              </Route>
              <Route path="business-impact" element={<PricingPage />} />
              <Route path="demo" element={<DemoPage />} />
              <Route path="guide" element={<GuidePage />} />
              <Route path="tour" element={<TourPage />} />
              {MOVED.map(([from, to]) => <Route key={from} path={from} element={<Redirect to={to} />} />)}
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </ToastProvider>
      </LazyMotion>
    </MotionConfig>
  );
}
