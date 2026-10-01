/**
 * Display formatting. Amounts are currency-neutral: the Home Credit data does not carry a
 * currency, so the UI shows grouped numbers and never a "$".
 */

const groupedInteger = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });

export function formatAmount(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return null;
  return groupedInteger.format(Number(value));
}

/** Probability (0..1) as a percentage string, e.g. 0.1543 -> "15.43%". */
export function formatPct(probability, digits = 2) {
  if (probability === null || probability === undefined) return null;
  return `${(Number(probability) * 100).toFixed(digits)}%`;
}

/** Threshold (0..1) as a compact percentage, e.g. 0.1 -> "10%", 0.125 -> "12.5%". */
export function formatThreshold(probability) {
  const pct = Number(probability) * 100;
  return `${Number.isInteger(pct) ? pct : Number(pct.toFixed(1))}%`;
}

/** Difference of two probabilities in percentage points with an explicit sign. */
export function formatPpDelta(delta, digits = 2) {
  const pp = Number(delta) * 100;
  const rounded = Number(pp.toFixed(digits));
  if (rounded === 0) return `0.${'0'.repeat(digits)} pp`;
  const sign = rounded > 0 ? '+' : '−';
  return `${sign}${Math.abs(rounded).toFixed(digits)} pp`;
}

/** Log-odds contribution with explicit sign, e.g. 0.2399 -> "+0.240". */
export function formatContribution(value, digits = 3) {
  const v = Number(value);
  const sign = v > 0 ? '+' : v < 0 ? '−' : '';
  return `${sign}${Math.abs(v).toFixed(digits)}`;
}

export function shortHash(hash, length = 12) {
  if (!hash) return null;
  return hash.length > length ? `${hash.slice(0, length)}…` : hash;
}
