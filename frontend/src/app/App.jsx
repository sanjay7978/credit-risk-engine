import { LazyMotion, MotionConfig } from 'motion/react';
import { lazy, useEffect } from 'react';
import { Link, Route, Routes, useLocation } from 'react-router-dom';

import ToastProvider from '../design/components/ToastProvider';
import LandingPage from '../pages/LandingPage';
import PublicLayout from './PublicLayout';
import Shell from './Shell';

const CasePage = lazy(() => import('../pages/CasePage'));
const ChallengerPage = lazy(() => import('../pages/ChallengerPage'));
const GuidePage = lazy(() => import('../pages/GuidePage'));
const IntakePage = lazy(() => import('../pages/IntakePage'));
const LedgerPage = lazy(() => import('../pages/LedgerPage'));
const ModelPage = lazy(() => import('../pages/ModelPage'));
const MonitoringPage = lazy(() => import('../pages/MonitoringPage'));
const OverviewPage = lazy(() => import('../pages/OverviewPage'));
const PricingPage = lazy(() => import('../pages/PricingPage'));
const ReviewQueuePage = lazy(() => import('../pages/ReviewQueuePage'));
const TourPage = lazy(() => import('../pages/TourPage'));

const loadMotionFeatures = () => import('./motionFeatures').then((module) => module.default);

const TITLES = [
  [/^\/$/, 'Credit Risk Decision Engine'],
  [/^\/overview/, 'Overview'],
  [/^\/assess/, 'New assessment'],
  [/^\/cases\/[^/]+/, 'Case'],
  [/^\/cases/, 'Cases'],
  [/^\/review/, 'Review queue'],
  [/^\/model/, 'Model & system'],
  [/^\/monitoring/, 'Monitoring'],
  [/^\/pricing/, 'Pricing & profit'],
  [/^\/challenger/, 'Champion vs challenger'],
  [/^\/guide/, 'Project guide'],
  [/^\/tour/, 'Guided tour'],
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

function NotFound() {
  return (
    <div className="page">
      <h1 className="page-header__title">Page not found</h1>
      <p className="page-header__description">There is nothing at this address. <Link to="/overview">Go to the overview</Link>.</p>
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
              <Route path="overview" element={<OverviewPage />} />
              <Route path="assess" element={<IntakePage />} />
              <Route path="cases" element={<LedgerPage />} />
              <Route path="cases/:id" element={<CasePage />} />
              <Route path="review" element={<ReviewQueuePage />} />
              <Route path="model" element={<ModelPage />} />
              <Route path="monitoring" element={<MonitoringPage />} />
              <Route path="pricing" element={<PricingPage />} />
              <Route path="challenger" element={<ChallengerPage />} />
              <Route path="guide" element={<GuidePage />} />
              <Route path="tour" element={<TourPage />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </ToastProvider>
      </LazyMotion>
    </MotionConfig>
  );
}
