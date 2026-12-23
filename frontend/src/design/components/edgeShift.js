const EDGE_GAP = 8;

/** How far to move a centred bubble so it stays inside the viewport. */
export function edgeShift(center, width, viewport) {
  const left = center - width / 2;
  const max = Math.max(EDGE_GAP, viewport - width - EDGE_GAP);
  return Math.min(Math.max(left, EDGE_GAP), max) - left;
}
