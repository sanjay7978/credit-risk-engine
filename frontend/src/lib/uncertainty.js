/**
 * Presentation of the advisory PD range recorded with each case (src/uncertainty.py).
 * The range covers how well the calibration is known and what small errors in the reported
 * amounts would do. It never changes the PD or the decision, so the UI shows it as a stability
 * signal beside the decision, not as a second answer.
 */

import { formatPct } from './format';
import { decisionMeta } from './policy';

/** Display metadata for a case's range, or null when the case was recorded without one. */
export function uncertaintyMeta(u) {
  if (!u) return null;
  if (u.status !== 'ok') return { status: 'neutral', label: 'Range unavailable', short: 'Unavailable' };
  return u.band_ambiguous
    ? { status: 'warn', label: 'Could land in another band', short: 'Near a threshold' }
    : { status: 'ok', label: 'Stable within its band', short: 'Stable' };
}

/** "11.2% to 12.9%" for the combined range. */
export function rangeText(u) {
  return `${formatPct(u.range.low, 1)} to ${formatPct(u.range.high, 1)}`;
}

const DRIVER_TEXT = {
  calibration: 'how the calibration curve fits the validation data at this score',
  input_sensitivity: 'small errors in the reported amounts',
};

/** Plain-language reasons the range reaches a threshold ("…and…"). */
export function driversText(u) {
  const reasons = (u.drivers ?? []).map((d) => DRIVER_TEXT[d]).filter(Boolean);
  return reasons.length === 2 ? `${reasons[0]} and ${reasons[1]}` : reasons[0] ?? null;
}

/** One input change that would move the case, e.g. "A 1% lower credit amount gives a PD of 19.8% (manual review)." */
export function flipText(flip) {
  const direction = flip.change.startsWith('-') ? 'lower' : 'higher';
  const size = flip.change.replace(/^[+-]/, '');
  return `A ${size} ${direction} ${flip.label} gives a PD of ${formatPct(flip.pd, 1)} (${decisionMeta(flip.decision).label.toLowerCase()}).`;
}

/** The bands the case could land in, "approve or manual review". */
export function reachableText(u) {
  return (u.decisions_reachable ?? []).map((d) => decisionMeta(d).label.toLowerCase()).join(' or ');
}

/** The input labels that flip the band, without repeats: "credit amount and goods price". */
export function flipInputs(u) {
  const labels = [...new Set((u.sensitivity?.flips ?? []).map((f) => f.label))];
  return labels.length > 1 ? `${labels.slice(0, -1).join(', ')} and ${labels.at(-1)}` : labels[0] ?? null;
}

/** "18.8% to 21.4%", or one value when both ends round to the same figure. */
export function boundsText(low, high) {
  const a = formatPct(low, 1);
  const b = formatPct(high, 1);
  return a === b ? a : `${a} to ${b}`;
}

/** "income, credit amount and annuity". */
export function joinList(items) {
  return items.length > 1 ? `${items.slice(0, -1).join(', ')} and ${items.at(-1)}` : items[0] ?? '';
}
