/**
 * Pure helpers for the risk map (POST /assess/risk-map): cell shading, the decision-zone
 * boundaries, axis labels and counteroffer pins. Thresholds always come from the API.
 */

import { formatAmount, formatPct } from './format';

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/**
 * Shade strength (0..1) within a cell's decision zone: lighter near a threshold, deeper away
 * from it, so the map shows both the zone and how firmly a cell sits in it.
 */
export function cellStrength(pd, thresholds) {
  const { approve_threshold: a, review_threshold: r } = thresholds;
  // A zero-width band (e.g. a threshold of 0) shades at its midpoint instead of dividing by zero.
  const share = (num, den) => (den > 0 ? clamp(num / den, 0, 1) : 0.5);
  if (pd < a) return 0.35 + 0.55 * share(a - pd, a);
  if (pd < r) return 0.35 + 0.4 * share(pd - a, r - a);
  return 0.4 + 0.5 * share(pd - r, r);
}

/** Edges between neighbouring cells with different decisions, in cell units (x across, y down). */
export function boundarySegments(cells) {
  const segments = [];
  for (let r = 0; r < cells.length; r += 1) {
    for (let c = 0; c < cells[r].length; c += 1) {
      const here = cells[r][c].decision;
      if (c + 1 < cells[r].length && cells[r][c + 1].decision !== here) segments.push({ x1: c + 1, y1: r, x2: c + 1, y2: r + 1 });
      if (r + 1 < cells.length && cells[r + 1][c].decision !== here) segments.push({ x1: c, y1: r + 1, x2: c + 1, y2: r + 1 });
    }
  }
  return segments;
}

/** Short amount for axis ticks: 607500 -> "608k", 1250000 -> "1.25M". */
export function compactAmount(value) {
  const v = Number(value);
  if (!Number.isFinite(v)) return '';
  if (Math.abs(v) >= 1e6) return `${Number((v / 1e6).toFixed(2))}M`;
  if (Math.abs(v) >= 1e3) return `${Math.round(v / 1e3)}k`;
  return String(Math.round(v));
}

/** Column indexes that get an amount label: every few columns, always the request's. */
export function amountTicks(count, requestCol, every = 4) {
  const ticks = new Set([0, count - 1, requestCol]);
  for (let c = requestCol % every; c < count; c += every) ticks.add(c);
  // Drop ticks crowding the request label.
  for (const c of [...ticks]) if (c !== requestCol && Math.abs(c - requestCol) < 2) ticks.delete(c);
  return [...ticks].sort((x, y) => x - y);
}

/** Counteroffers placed on the map's grid (offers whose amount and term are cells on it). */
export function offerPins(offers, map) {
  if (!offers?.length || !map) return [];
  const pins = [];
  for (const offer of offers) {
    const col = map.amounts.findIndex((a) => Math.abs(a - offer.amount) < 0.5);
    const row = map.months.indexOf(Number(offer.months));
    if (col >= 0 && row >= 0) pins.push({ col, row, offer });
  }
  return pins;
}

/** One-sentence headline for the map. */
export function mapHeadline(map) {
  const total = map.cells.length * map.cells[0].length;
  const approvable = map.counts.APPROVE ?? 0;
  if (map.status === 'already_approved') return `Approved as requested. ${approvable} of ${total} amount and term combinations approve.`;
  if (map.status === 'approval_found') {
    const best = map.closest_approval;
    return `Approvable at ${formatAmount(best.amount)} over ${best.months} months (PD ${formatPct(best.pd)}).`;
  }
  const lowest = Math.min(...map.cells.flat().map((cell) => cell.pd));
  return `No amount and term on this map is approved; the lowest PD here is ${formatPct(lowest, 1)}.`;
}

/** Plain-language description of the whole map for screen readers. */
export function describeMap(map) {
  const total = map.cells.length * map.cells[0].length;
  const { APPROVE = 0, MANUAL_REVIEW = 0, REJECT = 0 } = map.counts;
  return (
    `Risk map of ${total} loan amount and term combinations, from ${formatAmount(map.amounts[0])} to ` +
    `${formatAmount(map.amounts[map.amounts.length - 1])} and ${map.months[0]} to ${map.months[map.months.length - 1]} months: ` +
    `${APPROVE} approve, ${MANUAL_REVIEW} manual review, ${REJECT} reject. ` +
    `The application as submitted is ${formatAmount(map.request.amount)} over about ${map.request.months_inferred} months, PD ${formatPct(map.request.pd, 1)}. ` +
    mapHeadline(map)
  );
}
