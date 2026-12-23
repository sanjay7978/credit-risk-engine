/**
 * Reference vs current share of observations per bin (the bins PSI is computed on). Paired
 * bars share one scale; a visually hidden table carries the same numbers.
 */
export default function BinCompare({ bins, labelFor, title, referenceLabel = 'Reference', currentLabel = 'Recent cases' }) {
  const peak = Math.max(0.01, ...bins.flatMap((b) => [b.expected_proportion, b.actual_proportion]));
  const pct = (v) => `${(v * 100).toFixed(1)}%`;
  return (
    <figure className="ds-bins">
      <figcaption className="ds-bins__head">
        <span className="ds-bins__title">{title}</span>
        <ul className="ds-bins__legend" aria-hidden="true">
          <li><span className="ds-bins__swatch ds-bins__swatch--ref" />{referenceLabel}</li>
          <li><span className="ds-bins__swatch ds-bins__swatch--cur" />{currentLabel}</li>
        </ul>
      </figcaption>
      <div className="ds-bins__plot" aria-hidden="true">
        {bins.map((bin) => (
          <div key={bin.bin_index} className="ds-bins__group" title={`${labelFor(bin)}: ${referenceLabel.toLowerCase()} ${pct(bin.expected_proportion)}, ${currentLabel.toLowerCase()} ${pct(bin.actual_proportion)}`}>
            <div className="ds-bins__bars">
              <span className="ds-bins__bar ds-bins__bar--ref" style={{ height: `${(bin.expected_proportion / peak) * 100}%` }} />
              <span className="ds-bins__bar ds-bins__bar--cur" style={{ height: `${(bin.actual_proportion / peak) * 100}%` }} />
            </div>
            <span className="ds-bins__label">{labelFor(bin)}</span>
          </div>
        ))}
      </div>
      <div className="ds-visually-hidden">
        <table>
          <caption>{title}</caption>
          <thead><tr><th scope="col">Bin</th><th scope="col">{referenceLabel}</th><th scope="col">{currentLabel}</th></tr></thead>
          <tbody>
            {bins.map((bin) => (
              <tr key={bin.bin_index}><th scope="row">{labelFor(bin)}</th><td>{pct(bin.expected_proportion)}</td><td>{pct(bin.actual_proportion)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}
