import { describe, expect, it } from 'vitest';
import { edgeShift } from '../src/design/components/edgeShift.js';

describe('edgeShift', () => {
  it('leaves a bubble that fits where it is', () => {
    expect(edgeShift(187, 200, 375)).toBe(0);
  });
  it('pulls a bubble back from the right edge', () => {
    // Centred at 255 and 266 wide it would end at 388 on a 375px phone.
    expect(255 + 133 + edgeShift(255, 266, 375)).toBe(367);
  });
  it('pushes a bubble in from the left edge', () => {
    expect(20 - 100 + edgeShift(20, 200, 375)).toBe(8);
  });
  it('pins to the left when the bubble is wider than the viewport', () => {
    expect(100 - 200 + edgeShift(100, 400, 375)).toBe(8);
  });
});
