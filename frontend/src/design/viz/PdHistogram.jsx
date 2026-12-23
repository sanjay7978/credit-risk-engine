import { formatPct, formatThreshold } from '../../lib/format';
import { DECISIONS, histogramBins, pdAxisMaxFor, pdAxisTicks } from '../../lib/policy';
import Tooltip from '../components/Tooltip';

const ORDER = ['APPROVE', 'MANUAL_REVIEW', 'REJECT'];

/**
 * Distribution of calibrated PD for a set of recorded cases.
 *
 * Bars stack by each case's RECORDED decision; no policy is re-applied to historical PDs.
 * Threshold lines are drawn only when the caller passes thresholds for the single policy
 * version every case was decided under; otherwise a note explains their absence.
 */
export default function PdHistogram({ items, title, thresholds = null, policyVersion = null, note = null }) {
  const max = pdAxisMaxFor(items.map((i) => i.calibrated_pd));
  const bins = histogramBins(items, 0.01, max);
  const peak = Math.max(1, ...bins.map((b) => b.total));
  const ticks = pdAxisTicks(max);
  const toPct = (p) => `${(p / max) * 100}%`;
  const lines = thresholds
    ? [
      { value: thresholds.approve_threshold, label: `Approve below ${formatThreshold(thresholds.approve_threshold)}` },
      { value: thresholds.review_threshold, label: `Reject from ${formatThreshold(thresholds.review_threshold)}` },
    ]
    : [];
  const counts = ORDER.map((d) => [d, items.filter((i) => i.decision === d).length]);
  const summary = `${title}. ${counts.map(([d, n]) => `${n} ${DECISIONS[d].label.toLowerCase()}`).join(', ')}.`
    + (thresholds ? ` Threshold lines show ${policyVersion}.` : '');

  return (
    <figure className="ds-histo">
      <figcaption className="ds-histo__head">
        <span className="ds-histo__title">{title}</span>
        <ul className="ds-histo__legend" aria-hidden="true">
          {ORDER.map((d) => (
            <li key={d}><span className={`ds-histo__swatch ds-histo__swatch--${DECISIONS[d].tone}`} />{DECISIONS[d].label}</li>
          ))}
        </ul>
      </figcaption>

      <p className="ds-visually-hidden">{summary}</p>

      <div className="ds-histo__plot">
        <div className="ds-histo__ylabel" aria-hidden="true">
          <span>{peak}</span>
          <span>0</span>
        </div>
        <div className="ds-histo__area">
          <div className="ds-histo__bars">
            {bins.map((bin) => {
              const label = `${formatPct(bin.from, 0)}–${formatPct(bin.to, 0)}: ${bin.total} case${bin.total === 1 ? '' : 's'}`;
              const mix = ORDER.filter((d) => bin.byDecision[d]).map((d) => `${bin.byDecision[d]} ${DECISIONS[d].label.toLowerCase()}`).join(', ');
              const column = (
                <span
                  className="ds-histo__col"
                  style={{ height: `${(bin.total / peak) * 100}%` }}
                  tabIndex={bin.total ? 0 : -1}
                  aria-label={bin.total ? `${label}${mix ? ` (${mix})` : ''}` : undefined}
                >
                  {ORDER.map((d) => bin.byDecision[d] ? (
                    <span key={d} className={`ds-histo__seg ds-histo__seg--${DECISIONS[d].tone}`} style={{ flexGrow: bin.byDecision[d] }} />
                  ) : null)}
                </span>
              );
              return (
                <div key={bin.from} className="ds-histo__bin">
                  {bin.total ? <Tooltip content={<><strong>{label}</strong>{mix && <><br />{mix}</>}</>} className="ds-histo__tip">{column}</Tooltip> : column}
                </div>
              );
            })}
          </div>
          {lines.map((line) => (
            <div key={line.value} className="ds-histo__line" style={{ left: toPct(line.value) }} aria-hidden="true">
              <span className="ds-histo__line-label">{line.label}</span>
            </div>
          ))}
          <div className="ds-histo__axis" aria-hidden="true">
            {ticks.map((t) => <span key={t} style={{ left: toPct(t) }}>{formatThreshold(t)}</span>)}
          </div>
        </div>
      </div>

      <div className="ds-histo__foot">
        <span>Calibrated PD, 1-point bins. Colors show each case’s recorded decision.</span>
        {thresholds && policyVersion && <span>Lines: thresholds of <code className="ds-code">{policyVersion}</code>.</span>}
        {note && <span>{note}</span>}
      </div>

      <div className="ds-visually-hidden">
        <table>
          <caption>{title}</caption>
          <thead><tr><th scope="col">PD range</th><th scope="col">Cases</th>{ORDER.map((d) => <th key={d} scope="col">{DECISIONS[d].label}</th>)}</tr></thead>
          <tbody>
            {bins.filter((b) => b.total).map((b) => (
              <tr key={b.from}><th scope="row">{formatPct(b.from, 0)}–{formatPct(b.to, 0)}</th><td>{b.total}</td>{ORDER.map((d) => <td key={d}>{b.byDecision[d]}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}
