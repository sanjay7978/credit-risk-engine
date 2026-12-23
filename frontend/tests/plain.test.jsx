/** The one-sentence explanation of a decision. */
import { describe, expect, it } from 'vitest';

import { plainDecision } from '../src/lib/plain';

const thresholds = { approve_threshold: 0.1, review_threshold: 0.2 };
const say = (decision, pd, extra = {}) => plainDecision({ decision, pd, thresholds, policyRules: [], ...extra });
const starts = (chance) => `The model estimates a ${chance} in 100 chance that this applicant has trouble repaying.`;

describe('plainDecision', () => {
  it('states the policy for each band', () => {
    expect(say('APPROVE', 0.0412)).toBe(`${starts(4)} Applications below 10 in 100 are approved automatically, so this one was approved.`);
    expect(say('MANUAL_REVIEW', 0.1374)).toBe(`${starts(14)} Applications between 10 and 20 in 100 go to a person, so this one did.`);
    expect(say('REJECT', 0.2326)).toBe(`${starts(23)} Applications at 20 in 100 or more are declined, so this one was.`);
  });

  it('never rounds a chance onto or across a threshold', () => {
    expect(say('APPROVE', 0.097)).toContain(starts(9.7));
    expect(say('MANUAL_REVIEW', 0.103)).toContain(starts(10.3));
    expect(say('MANUAL_REVIEW', 0.197)).toContain(starts(19.7));
    expect(say('APPROVE', 0.09996)).toContain(starts(9.996));
    expect(say('MANUAL_REVIEW', 0.1)).toContain(starts(10));
    expect(say('REJECT', 0.2)).toContain(starts(20));
  });

  it('says "less than 1" for very low estimates', () => {
    expect(say('APPROVE', 0.004)).toContain(starts('less than 1'));
  });

  it('uses the thresholds it is given', () => {
    const custom = { approve_threshold: 0.07, review_threshold: 0.125 };
    expect(say('MANUAL_REVIEW', 0.09, { thresholds: custom })).toContain('between 7 and 12.5 in 100');
  });

  it('stays silent when it can’t be said truthfully', () => {
    expect(say('REJECT', 0.23, { thresholds: null })).toBeNull();
    expect(say('MANUAL_REVIEW', 0.04, { policyRules: [{ code: 'R1', description: 'Rule' }] })).toBeNull();
    expect(say('REJECT', 0.04)).toBeNull();
    expect(say('APPROVE', undefined)).toBeNull();
  });
});
