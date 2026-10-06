/**
 * The crystal sculpture's data and layout.
 *
 * sculpture.json (scripts/build_landing_sculpture.py) is a polar 2-D histogram of all held-out
 * applications scored by the champion bundle: ring = calibrated-PD bin, sector =
 * credit-to-income percentile, value = number of applications. One crystal per non-empty
 * cell: distance from the center is PD, position around the circle is the percentile, height
 * is the count. Loaded on demand so it never weighs on other pages.
 */
import { useEffect, useState } from 'react';

let cache = null;

export function loadSculpture() {
  cache ??= import('./sculpture.json').then((module) => module.default);
  return cache;
}

export function useSculpture() {
  const [data, setData] = useState(null);
  useEffect(() => {
    let live = true;
    loadSculpture().then((loaded) => { if (live) setData(loaded); });
    return () => { live = false; };
  }, []);
  return data;
}

export const LAYOUT = {
  innerRadius: 0.95,
  ringStep: 0.27,
  // Crystals fill 78% of their ring and 80% of their sector, leaving gaps of light between them.
  fill: 0.8,
  radialFill: 0.78,
  minHeight: 0.06,
  maxHeight: 1.7,
  maxWidth: 0.36,
};

/** Radius at which a calibrated PD sits (thresholds land exactly in the gap between rings). */
export function radiusForPd(pd, { ring_width: ringWidth }) {
  return LAYOUT.innerRadius + (pd / ringWidth) * LAYOUT.ringStep;
}

/** Policy band of a ring, from its lower PD edge, mirroring src/decision.py. */
export function bandForRing(ring, { ring_width: ringWidth, thresholds }) {
  const pd = ring * ringWidth;
  if (pd < thresholds.approve_threshold) return 'APPROVE';
  if (pd < thresholds.review_threshold) return 'MANUAL_REVIEW';
  return 'REJECT';
}

/** World placement of one cell's crystal. Heights use a square root so small groups stay visible. */
export function crystalFor([ring, sector, count], meta) {
  const radius = LAYOUT.innerRadius + (ring + 0.5) * LAYOUT.ringStep;
  const angle = ((sector + 0.5) / meta.sectors) * Math.PI * 2;
  const arc = (Math.PI * 2 * radius) / meta.sectors;
  return {
    x: Math.cos(angle) * radius,
    z: Math.sin(angle) * radius,
    // Rotate so the crystal's depth runs along the radius.
    rotationY: Math.PI / 2 - angle,
    // Capped so the wide outer rings read as slim crystals, not slabs.
    width: Math.min(arc * LAYOUT.fill, LAYOUT.maxWidth),
    depth: LAYOUT.ringStep * LAYOUT.radialFill,
    height: LAYOUT.minHeight + (LAYOUT.maxHeight - LAYOUT.minHeight) * Math.sqrt(count / meta.max_count),
    radiusNorm: (ring + 0.5) / meta.rings,
  };
}

/** Plain-language description of one cell (tooltips and tests). */
export function describeCell([ring, sector, count], meta) {
  const pct = (v) => `${Math.round(v * 1000) / 10}%`;
  const lo = ring * meta.ring_width;
  const pdRange = ring === meta.rings - 1 ? `${pct(lo)} or more` : `${pct(lo)}–${pct(lo + meta.ring_width)}`;
  const from = Math.round((sector / meta.sectors) * 100);
  const to = Math.round(((sector + 1) / meta.sectors) * 100);
  return {
    count,
    pdRange,
    percentileRange: `${from}–${to}`,
    band: bandForRing(ring, meta),
    text: `${count.toLocaleString('en-US')} applications · PD ${pdRange} · credit-to-income percentile ${from}–${to}`,
  };
}

/** Text summary of the sculpture (alt text for its still, and tests). */
export function sculptureSummary(meta) {
  const { decision_shares: shares, thresholds } = meta;
  const pct = (v) => `${(v * 100).toFixed(1)}%`;
  return `Crystal sculpture of ${meta.rows.toLocaleString('en-US')} held-out applications scored by ${meta.bundle_id}: `
    + `distance from the center is calibrated PD, position around the circle is credit-to-income percentile, height is the number of applications. `
    + `${pct(shares.APPROVE)} fall inside the ${thresholds.approve_threshold * 100}% ring (approve), ${pct(shares.MANUAL_REVIEW)} between the rings (manual review) `
    + `and ${pct(shares.REJECT)} beyond the ${thresholds.review_threshold * 100}% ring (reject).`;
}

// Glass tints per policy band (the decision hues, lifted so colored glass reads on black).
export const BAND_GLASS = { APPROVE: '#45e0a0', MANUAL_REVIEW: '#ffc45c', REJECT: '#ff6b8f' };

/** True when the browser can create a WebGL context. */
export function supportsWebGL() {
  if (typeof document === 'undefined') return false;
  try {
    const canvas = document.createElement('canvas');
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'));
  } catch {
    return false;
  }
}
