import { useEffect, useState } from 'react';

import { formatPct, formatThreshold } from '../../lib/format';
import { bandForPd, decisionMeta, pdAxisMax, pdAxisTicks, policyBands } from '../../lib/policy';

/**
 * Calibrated PD placed on the decision-policy bands.
 *
 * Bands and labels come from the API's policy thresholds (never hard-coded). The scale is
 * linear, so band widths are proportional; when the axis stops below 100% it says so.
 * The visual is aria-hidden and replaced by a plain-language description.
 */
export default function PdBandBar({ pd, thresholds, policyVersion, scenarioPd = null, scenarioLabel = 'Scenario', range = null }) {
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setSettled(true));
    return () => cancelAnimationFrame(frame);
  }, []);

  const max = pdAxisMax(thresholds, [pd, scenarioPd, range?.high]);
  const ticks = pdAxisTicks(max);
  const toPct = (p) => `${(Math.min(p, max) / max) * 100}%`;
  const bands = policyBands(thresholds).map((band) => ({ ...band, to: Math.min(band.to, max) }));
  const active = bandForPd(pd, thresholds);
  const scenarioBand = scenarioPd === null ? null : bandForPd(scenarioPd, thresholds);
  // Chips collide when markers are close on the axis: stack the scenario chip on its own row.
  const stacked = scenarioPd !== null && Math.abs(pd - scenarioPd) / max < 0.3;

  const description =
    `Calibrated PD ${formatPct(pd)} falls in the ${decisionMeta(active.decision).label.toLowerCase()} band ` +
    `(${active.rule})${policyVersion ? ` under ${policyVersion}` : ''}.` +
    (scenarioBand
      ? ` Scenario PD ${formatPct(scenarioPd)} falls in the ${decisionMeta(scenarioBand.decision).label.toLowerCase()} band (${scenarioBand.rule}).`
      : '') +
    (range ? ` Plausible range ${formatPct(range.low, 1)} to ${formatPct(range.high, 1)}.` : '');

  return (
    <figure className={`ds-pdbar ${settled ? 'is-settled' : ''} ${stacked ? 'is-stacked' : ''} ${range ? 'has-range' : ''}`}>
      <p className="ds-visually-hidden">{description}</p>
      <div className="ds-pdbar__plot" aria-hidden="true">
        <div className="ds-pdbar__markers">
          {scenarioPd !== null && (
            <div className="ds-pdbar__marker ds-pdbar__marker--ghost" style={{ left: settled ? toPct(scenarioPd) : '0%' }}>
              <span className="ds-pdbar__chip">{scenarioLabel} {formatPct(scenarioPd)}</span>
              <span className="ds-pdbar__needle" />
            </div>
          )}
          <div className="ds-pdbar__marker" style={{ left: settled ? toPct(pd) : '0%' }}>
            <span className="ds-pdbar__chip">{formatPct(pd)}</span>
            <span className="ds-pdbar__needle" />
          </div>
        </div>

        <div className="ds-pdbar__track">
          {range && (
            <div
              className="ds-pdbar__range"
              data-testid="pd-range"
              style={{ left: toPct(range.low), width: `${((Math.min(range.high, max) - Math.min(range.low, max)) / max) * 100}%` }}
            />
          )}
          {bands.map((band) => (
            <div
              key={band.decision}
              className={`ds-pdbar__band ds-pdbar__band--${decisionMeta(band.decision).tone} ${band.decision === active.decision ? 'is-active' : ''}`}
              style={{ left: toPct(band.from), width: `${((band.to - band.from) / max) * 100}%` }}
              title={band.rule}
            >
              <span className="ds-pdbar__band-name">{decisionMeta(band.decision).label}</span>
              <span className="ds-pdbar__band-rule">{band.rule}</span>
            </div>
          ))}
        </div>

        <div className="ds-pdbar__axis">
          {ticks.map((tick) => (
            <span key={tick} className="ds-pdbar__tick" style={{ left: toPct(tick) }}>
              {formatThreshold(tick)}
            </span>
          ))}
        </div>
      </div>
      <figcaption className="ds-pdbar__caption">
        <span>Calibrated probability of default</span>
        {max < 1 && <span>Axis shows 0–{formatThreshold(max)}; the reject band continues to 100%.</span>}
      </figcaption>
    </figure>
  );
}
