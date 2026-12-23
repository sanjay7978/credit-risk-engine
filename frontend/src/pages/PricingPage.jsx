import { useEffect, useMemo, useState } from 'react';

import { getPricingPolicy } from '../api/client';
import PageHeader from '../app/PageHeader';
import Card from '../design/components/Card';
import InlineAlert from '../design/components/InlineAlert';
import SegmentedControl from '../design/components/SegmentedControl';
import Slider from '../design/components/Slider';
import StatTile from '../design/components/StatTile';
import TermNote from '../design/components/TermNote';
import { formatAmount, formatPct } from '../lib/format';
import { backtestCutoff, formatApr, loanEconomics, lowestRate, profitCurve } from '../lib/pricing';
import backtest from '../pricing/backtest.json';

// Used when the engine can't be reached; the same values as illustrative_pricing_v1.
const FALLBACK_POLICY = { lgd: 0.6, funding_rate: 0.09, operating_rate: 0.03, target_margin: 0.04, max_apr: 0.36, tenures: [12, 18, 24, 36, 48, 60], pricing_version: 'illustrative_pricing_v1' };
const LADDER_PDS = [0.02, 0.05, 0.08, 0.1, 0.15, 0.2, 0.25];
const MAX_CUTOFF = 0.4;
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 });

function useServedPolicy() {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    getPricingPolicy({ signal: controller.signal })
      .then((policy) => setState({ status: 'ready', policy }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setState({ status: 'error', policy: FALLBACK_POLICY });
      });
    return () => controller.abort();
  }, []);
  return state;
}

/** Profit (observed outcomes) against the approval cutoff, with the policy cutoffs and the peak marked. */
function ProfitChart({ curve, cutoff, thresholds }) {
  const W = 720;
  const H = 260;
  const pad = { l: 56, r: 16, t: 16, b: 32 };
  const values = curve.points.map((p) => p.profit);
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  const x = (c) => pad.l + (c / MAX_CUTOFF) * (W - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - lo) / (hi - lo || 1)) * (H - pad.t - pad.b);
  const line = curve.points.map((p, i) => `${i ? 'L' : 'M'}${x(p.cutoff).toFixed(1)},${y(p.profit).toFixed(1)}`).join(' ');
  const ticks = [0, 0.1, 0.2, 0.3, 0.4];
  const marker = (c, cls) => <line key={cls} className={`profit-chart__marker ${cls}`} x1={x(c)} x2={x(c)} y1={pad.t} y2={H - pad.b} />;
  return (
    <figure className="profit-chart__figure">
      <svg className="profit-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Backtest profit by approval cutoff. Highest at a cutoff of ${formatPct(curve.best.cutoff, 2)}; the selected cutoff ${formatPct(cutoff, 2)} earns ${compact.format(backtestCutoff(backtest, cutoff, curve.assumptions).profit)}.`}>
        <line className="profit-chart__zero" x1={pad.l} x2={W - pad.r} y1={y(0)} y2={y(0)} />
        {ticks.map((t) => (
          <g key={t} className="profit-chart__tick">
            <text x={x(t)} y={H - 10} textAnchor="middle">{formatPct(t, 0)}</text>
          </g>
        ))}
        <text className="profit-chart__axis" x={pad.l - 8} y={y(hi) + 4} textAnchor="end">{compact.format(hi)}</text>
        <text className="profit-chart__axis" x={pad.l - 8} y={y(0) + 4} textAnchor="end">0</text>
        {lo < 0 && <text className="profit-chart__axis" x={pad.l - 8} y={y(lo) + 4} textAnchor="end">{compact.format(lo)}</text>}
        <path className="profit-chart__line" d={line} />
        {thresholds && marker(thresholds.approve_threshold, 'is-policy')}
        {marker(curve.best.cutoff, 'is-best')}
        {marker(cutoff, 'is-selected')}
      </svg>
      <figcaption>
        <ul className="profit-chart__legend">
          {thresholds && <li className="is-policy">Policy approve cutoff {formatPct(thresholds.approve_threshold, 0)}</li>}
          <li className="is-best">Most profitable {formatPct(curve.best.cutoff, 2)}</li>
          <li className="is-selected">Selected {formatPct(cutoff, 2)}</li>
        </ul>
      </figcaption>
    </figure>
  );
}

function RateLadder({ assumptions, amount, targetMargin, maxApr }) {
  const rows = LADDER_PDS.map((pd) => {
    const econ = (apr) => loanEconomics({ amount, apr, pd, ...assumptions });
    return {
      pd,
      breakEven: lowestRate((apr) => econ(apr).profit >= 0),
      suggested: lowestRate((apr) => econ(apr).returnOnBalance >= targetMargin),
    };
  });
  return (
    <div className="ds-table-card">
      <table className="ds-table" aria-label="Rate ladder">
        <thead><tr><th scope="col">Calibrated PD</th><th scope="col" className="num">Break-even rate</th><th scope="col" className="num">Suggested rate</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.pd}>
              <td className="num">{formatPct(r.pd, 0)}</td>
              <td className="num">{r.breakEven === null ? '—' : formatApr(r.breakEven)}</td>
              <td className="num">{r.suggested === null ? 'above 60%' : r.suggested > maxApr ? `${formatApr(r.suggested)} (above cap)` : formatApr(r.suggested)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Business impact: choose the loan economics, see what each approval cutoff would have earned
 * on the held-out applications (observed outcomes), and the rate each PD level needs.
 */
export default function PricingPage() {
  const served = useServedPolicy();
  const policy = served.policy ?? FALLBACK_POLICY;
  const [overrides, setOverrides] = useState({});
  const [apr, setApr] = useState(0.2);
  const [months, setMonths] = useState('24');
  const [cutoff, setCutoff] = useState(backtest.meta.thresholds.approve_threshold);
  const value = (key) => overrides[key] ?? policy[key];
  const set = (key) => (v) => setOverrides((o) => ({ ...o, [key]: v }));

  const assumptions = useMemo(() => ({
    apr,
    months: Number(months),
    lgd: overrides.lgd ?? policy.lgd,
    fundingRate: overrides.funding_rate ?? policy.funding_rate,
    operatingRate: overrides.operating_rate ?? policy.operating_rate,
  }), [apr, months, overrides, policy]);
  const curve = useMemo(() => ({ ...profitCurve(backtest, assumptions, MAX_CUTOFF), assumptions }), [assumptions]);
  const selected = backtestCutoff(backtest, cutoff, assumptions);
  const atPolicy = backtestCutoff(backtest, backtest.meta.thresholds.approve_threshold, assumptions);
  const pctSlider = (v) => formatPct(v, 0);

  return (
    <div className="page pricing">
      <PageHeader
        title="Business impact"
        description="What each approval cutoff would have earned on past applications, and what interest rate each risk level needs."
      />
      <TermNote terms={['PD']} />
      {served.status === 'error' && (
        <InlineAlert tone="info" title="Using illustrative defaults">The engine couldn’t be reached for the served pricing assumptions, so the page starts from the illustrative defaults. The backtest still works.</InlineAlert>
      )}

      <div className="pricing__grid">
        <Card as="section" aria-label="Loan economics" eyebrow="Assumptions" title="Loan economics" subtitle={`Illustrative, starting from ${policy.pricing_version}. Annual rates.`}>
          <div className="pricing__sliders">
            <Slider label="Loss if a loan goes bad" value={value('lgd')} min={0.1} max={0.95} step={0.05} onChange={set('lgd')} format={pctSlider} hint="Share of the amount lost on a loan with payment difficulties." />
            <Slider label="Cost of funds" value={value('funding_rate')} min={0} max={0.2} step={0.005} onChange={set('funding_rate')} format={(v) => formatPct(v, 1)} />
            <Slider label="Operating cost" value={value('operating_rate')} min={0} max={0.1} step={0.005} onChange={set('operating_rate')} format={(v) => formatPct(v, 1)} />
            <Slider label="Target margin" value={value('target_margin')} min={0} max={0.15} step={0.005} onChange={set('target_margin')} format={(v) => formatPct(v, 1)} hint="Return on average balance the suggested rate must reach." />
            <Slider label="Interest rate charged" value={apr} min={0.05} max={0.45} step={0.005} onChange={setApr} format={(v) => `${formatPct(v, 1)} APR`} hint="Used for the backtest; one rate for every approved loan." />
            <div className="pricing__term">
              <span className="ds-slider__label">Loan term</span>
              <SegmentedControl size="sm" label="Loan term" value={months} onChange={setMonths} options={policy.tenures.map((t) => ({ value: String(t), label: `${t} mo` }))} />
            </div>
          </div>
        </Card>

        <Card as="section" aria-label="Cutoff backtest" eyebrow="Backtest" title="Profit by approval cutoff" subtitle={`${backtest.meta.rows.toLocaleString('en-US')} held-out applications, valued by their observed outcome: approve everyone below the cutoff.`}>
          <ProfitChart curve={curve} cutoff={cutoff} thresholds={backtest.meta.thresholds} />
          <Slider label="Approval cutoff (calibrated PD)" value={cutoff} min={0.0025} max={MAX_CUTOFF} step={0.0025} onChange={setCutoff} format={(v) => formatPct(v, 2)} />
          <div className="pricing__stats">
            <StatTile label="Approval rate" value={formatPct(selected.approvalRate, 1)} caption={`${selected.applications.toLocaleString('en-US')} applications`} />
            <StatTile label="Payment difficulties" value={formatPct(selected.defaultRate, 1)} caption="among approved, observed" tone={selected.defaultRate > 0.1 ? 'reject' : undefined} />
            <StatTile label="Backtest profit" value={compact.format(selected.profit)} caption={`at the ${formatPct(backtest.meta.thresholds.approve_threshold, 0)} policy cutoff: ${compact.format(atPolicy.profit)}`} tone={selected.profit < 0 ? 'reject' : 'approve'} />
            <StatTile label="Most profitable cutoff" value={formatPct(curve.best.cutoff, 2)} caption={`profit ${compact.format(curve.best.profit)}`} />
          </div>
          <p className="card-note">Outcome is the dataset’s TARGET (payment difficulties), valued as a loss of the stated share; amounts carry no currency. A backtest of these assumptions on past applications, not a forecast.</p>
        </Card>

        <Card as="section" aria-label="Rate ladder" eyebrow="Rate ladder" title="Rate each risk level needs" subtitle={`For a typical loan (${formatAmount(backtest.meta.median_amount)}, the median) over ${months} months. A case’s own price also re-scores it at the payment each rate implies.`}>
          <RateLadder
            assumptions={{ months: Number(months), lgd: assumptions.lgd, fundingRate: assumptions.fundingRate, operatingRate: assumptions.operatingRate }}
            amount={backtest.meta.median_amount}
            targetMargin={value('target_margin')}
            maxApr={policy.max_apr}
          />
        </Card>
      </div>
    </div>
  );
}
