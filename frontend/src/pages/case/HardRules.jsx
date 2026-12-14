import { formatAmount } from '../../lib/format';

/** The policy's hard rules (GET /policy `hard_rules`): applications outside them are never auto-approved. */
export default function HardRules({ rules }) {
  if (!rules) return null;
  const ratio = (v) => `${Number(v)}×`;
  const rows = [
    ['Minimum annual income', rules.min_annual_income, formatAmount],
    ['Maximum credit / annual income', rules.max_credit_to_income, ratio],
    ['Maximum monthly repayment / annual income', rules.max_annuity_to_income, ratio],
    ['Maximum credit amount', rules.max_credit_amount, formatAmount],
  ].filter(([, value]) => Number.isFinite(Number(value)));
  if (!rows.length) return null;
  return (
    <>
      <div className="ds-eyebrow">Hard rules</div>
      <dl className="kv">
        {rows.map(([label, value, format]) => (
          <div className="kv__row" key={label}><dt>{label}</dt><dd className="ds-num">{format(value)}</dd></div>
        ))}
      </dl>
      <p className="card-note">An application outside a hard rule is never auto-approved, whatever its PD.</p>
    </>
  );
}
