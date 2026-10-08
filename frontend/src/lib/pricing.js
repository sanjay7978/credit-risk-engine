/**
 * Loan economics for the Pricing & profit page, mirroring src/pricing.py so the browser
 * backtest and the server's quotes agree. Rates are annual fractions; amounts carry no
 * currency. Illustrative assumptions, not an approved pricing policy.
 */

/** Level monthly payment that repays `amount` over `months` at annual rate `apr`. */
export function monthlyPayment(amount, apr, months) {
  const m = apr / 12;
  if (m === 0) return amount / months;
  return (amount * m) / (1 - (1 + m) ** -months);
}

/** Average outstanding balance times life in years, per unit of amount (amortising loan). */
export function balanceYearsPerUnit(months) {
  return (months + 1) / 24;
}

/**
 * Per unit of loan amount: what a repaid loan earns and what a loan with payment
 * difficulties loses, after carrying costs, at the given rate, term and assumptions.
 */
export function unitEconomics({ apr, months, lgd, fundingRate, operatingRate }) {
  const interest = months * monthlyPayment(1, apr, months) - 1;
  const carrying = (fundingRate + operatingRate) * balanceYearsPerUnit(months);
  return { repaid: interest - carrying, defaulted: -lgd - carrying, interest, carrying };
}

/** Expected profit and return on balance for one loan with a given PD. */
export function loanEconomics({ amount, months, apr, pd, lgd, fundingRate, operatingRate }) {
  const unit = unitEconomics({ apr, months, lgd, fundingRate, operatingRate });
  const profit = amount * ((1 - pd) * unit.interest - pd * lgd - unit.carrying);
  return { profit, returnOnBalance: profit / (amount * balanceYearsPerUnit(months)) };
}

/** Lowest rate on a 0.5-point grid meeting `test` for a loan with the given PD, or null. */
export function lowestRate(test, { maxApr = 0.6 } = {}) {
  for (let step = 0; step <= Math.round(maxApr / 0.005); step += 1) {
    const apr = step * 0.005;
    if (test(apr)) return Number(apr.toFixed(4));
  }
  return null;
}

/**
 * Backtest an approval cutoff over the held-out applications: approve every bin whose PD is
 * below `cutoff`, and value each approved loan by its observed outcome (payment difficulties
 * or not). Bins are [pd_bin, applications, difficulties, amount, amount_with_difficulties, pd_weighted_amount].
 */
export function backtestCutoff(backtest, cutoff, assumptions) {
  const { bin_width: width, rows } = backtest.meta;
  const unit = unitEconomics(assumptions);
  let applications = 0;
  let difficulties = 0;
  let amount = 0;
  let amountBad = 0;
  let expectedBadAmount = 0;
  for (const [bin, count, bad, total, totalBad, pdWeighted] of backtest.bins) {
    if ((bin + 1) * width > cutoff + 1e-9) break;
    applications += count;
    difficulties += bad;
    amount += total;
    amountBad += totalBad;
    expectedBadAmount += pdWeighted;
  }
  const profit = (amount - amountBad) * unit.repaid + amountBad * unit.defaulted;
  return {
    cutoff,
    applications,
    approvalRate: applications / rows,
    defaultRate: applications ? difficulties / applications : 0,
    amount,
    profit,
    expectedProfit: (amount - expectedBadAmount) * unit.repaid + expectedBadAmount * unit.defaulted,
  };
}

/** The backtest at every bin edge up to `maxCutoff`, and the most profitable cutoff. */
export function profitCurve(backtest, assumptions, maxCutoff = 0.4) {
  const width = backtest.meta.bin_width;
  const points = [];
  for (let edge = width; edge <= maxCutoff + 1e-9; edge += width) points.push(backtestCutoff(backtest, Number(edge.toFixed(4)), assumptions));
  const best = points.reduce((a, b) => (b.profit > a.profit ? b : a), points[0]);
  return { points, best };
}

export function formatApr(apr, digits = 1) {
  if (apr === null || apr === undefined || Number.isNaN(Number(apr))) return null;
  return `${(Number(apr) * 100).toFixed(digits)}%`;
}
