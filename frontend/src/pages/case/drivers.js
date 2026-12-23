import { describeDriver } from '../../lib/featureLabels';

/** The largest recorded factors that raised the estimate, or (`lowered`) that brought it down. */
export function topDrivers(reasonCodes, applicant, { lowered = false, limit = 3 } = {}) {
  const sign = lowered ? -1 : 1;
  return reasonCodes
    .map((code) => describeDriver(code, applicant))
    .filter((driver) => sign * driver.contribution > 0)
    .sort((a, b) => sign * (b.contribution - a.contribution))
    .slice(0, limit);
}
