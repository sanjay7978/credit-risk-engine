/**
 * Presentation of drift monitoring (src/monitoring.py). PSI bands of 0.10 and 0.20 are
 * industry rules of thumb, not regulatory limits, and the UI says so wherever PSI appears.
 */

import { formatThreshold } from './format';

export const PSI_STATUS = {
  stable: { status: 'ok', label: 'Stable' },
  moderate_shift: { status: 'warn', label: 'Moderate shift' },
  significant_shift: { status: 'error', label: 'Significant shift' },
};

export function psiMeta(status) {
  return PSI_STATUS[status] ?? { status: 'neutral', label: String(status ?? 'Not computed') };
}

export const PSI_AXIS_MAX = 0.4;

/** Labels for PD bins from their edges, e.g. "< 3.1%", "3.1–4.6%", "≥ 17%". */
export function pdBinLabel(bin) {
  const pct = (v) => formatThreshold(Number(v.toFixed(3)));
  if (bin.lower_edge === null) return `< ${pct(bin.upper_edge)}`;
  if (bin.upper_edge === null) return `≥ ${pct(bin.lower_edge)}`;
  return `${pct(bin.lower_edge)}–${pct(bin.upper_edge)}`;
}
