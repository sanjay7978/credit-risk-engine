/**
 * Presentation helpers for the decision policy returned by the API.
 *
 * The API response is the source of truth for the decision; these helpers only describe
 * the bands so the UI can draw them. The band rule mirrors src/decision.py:
 *   PD < approve_threshold                     -> APPROVE (LOW)
 *   approve_threshold <= PD < review_threshold -> MANUAL_REVIEW (MEDIUM)
 *   PD >= review_threshold                     -> REJECT (HIGH)
 */

import { formatThreshold } from './format';

export const DECISIONS = {
  APPROVE: { label: 'Approve', tone: 'approve', riskCategory: 'LOW' },
  MANUAL_REVIEW: { label: 'Manual review', tone: 'review', riskCategory: 'MEDIUM' },
  REJECT: { label: 'Reject', tone: 'reject', riskCategory: 'HIGH' },
};

export function decisionMeta(decision) {
  return DECISIONS[decision] ?? { label: String(decision ?? 'Unknown'), tone: 'neutral', riskCategory: null };
}

export function policyBands({ approve_threshold: approve, review_threshold: review }) {
  return [
    { decision: 'APPROVE', from: 0, to: approve, rule: `PD < ${formatThreshold(approve)}` },
    {
      decision: 'MANUAL_REVIEW',
      from: approve,
      to: review,
      rule: `${formatThreshold(approve)} ≤ PD < ${formatThreshold(review)}`,
    },
    { decision: 'REJECT', from: review, to: 1, rule: `PD ≥ ${formatThreshold(review)}` },
  ];
}

export function bandForPd(pd, thresholds) {
  return policyBands(thresholds).find((band) => pd >= band.from && pd < band.to) ?? policyBands(thresholds)[2];
}

/**
 * Upper bound of the PD axis. Most PDs sit well below 30%, so the axis zooms to at least
 * 30% (or 1.5x the review threshold), always includes every plotted value, and rounds up
 * to the next 5%. The scale stays linear, so band widths remain proportional; callers
 * must label the axis range when it is below 100%.
 */
export function pdAxisMax(thresholds, values = []) {
  const plotted = values.filter((v) => Number.isFinite(v)).map((v) => v * 1.15);
  const needed = Math.max(0.3, thresholds.review_threshold * 1.5, ...plotted);
  return Math.min(1, Number((Math.ceil(needed / 0.05 - 1e-9) * 0.05).toFixed(2)));
}

export function pdAxisTicks(max) {
  const step = max <= 0.3 + 1e-9 ? 0.05 : max <= 0.6 + 1e-9 ? 0.1 : 0.2;
  const ticks = [];
  for (let t = 0; t <= max + 1e-9; t += step) ticks.push(Number(t.toFixed(4)));
  return ticks;
}

/**
 * Axis maximum for plotting PDs when no policy thresholds apply (e.g. historical records):
 * at least 30%, rounded up to the next 5%, always including every value.
 */
export function pdAxisMaxFor(values = []) {
  return pdAxisMax({ review_threshold: 0 }, values);
}

/**
 * Bin recorded cases by calibrated PD. Each bin counts cases by their RECORDED decision, so
 * no policy is re-applied to historical PDs. Values above `max` go in the last bin.
 */
export function histogramBins(items, binWidth = 0.01, max = 0.3) {
  const count = Math.max(1, Math.ceil(max / binWidth - 1e-9));
  const bins = Array.from({ length: count }, (_, i) => ({
    from: Number((i * binWidth).toFixed(6)),
    to: Number(((i + 1) * binWidth).toFixed(6)),
    total: 0,
    byDecision: { APPROVE: 0, MANUAL_REVIEW: 0, REJECT: 0 },
  }));
  for (const item of items) {
    const pd = Number(item.calibrated_pd);
    if (!Number.isFinite(pd)) continue;
    const index = Math.min(count - 1, Math.max(0, Math.floor(pd / binWidth + 1e-9)));
    bins[index].total += 1;
    if (item.decision in bins[index].byDecision) bins[index].byDecision[item.decision] += 1;
  }
  return bins;
}

/** The single policy_version shared by every item, or null when mixed or missing. */
export function sharedPolicyVersion(items) {
  const versions = new Set(items.map((item) => item.policy_version ?? null));
  if (versions.size !== 1) return null;
  const [version] = versions;
  return version || null;
}

/**
 * Position of a PD on a fixed meter axis. Values beyond the axis are clamped visually and
 * flagged as overflow; callers must still present the true value as text.
 */
export function meterPosition(pd, axisMax = 0.3) {
  const value = Number(pd);
  if (!Number.isFinite(value) || axisMax <= 0) return { fraction: 0, overflow: false };
  return { fraction: Math.min(1, Math.max(0, value / axisMax)), overflow: value > axisMax };
}
