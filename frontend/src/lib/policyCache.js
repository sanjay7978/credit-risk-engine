/**
 * Policy thresholds by policy_version, as returned by the API in this browser session.
 *
 * Audit records store the policy_version but not its thresholds. Every live API response
 * (/assess, /assess/simulate, /assess/counterfactual) includes both, so we remember them
 * and only ever show thresholds the API actually returned for that exact version.
 */

const KEY = 'crw-policies';

function readAll() {
  try {
    return JSON.parse(window.sessionStorage.getItem(KEY) ?? '{}') ?? {};
  } catch {
    return {};
  }
}

export function rememberPolicy(policy) {
  if (!policy?.policy_version || !policy?.thresholds) return;
  const all = readAll();
  all[policy.policy_version] = policy.thresholds;
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    // Storage unavailable: thresholds are still used for the current view.
  }
}

export function recallPolicy(policyVersion) {
  const thresholds = readAll()[policyVersion];
  return thresholds ? { policy_version: policyVersion, thresholds } : null;
}

export function recalledPolicies() {
  return Object.entries(readAll()).map(([policy_version, thresholds]) => ({ policy_version, thresholds }));
}
