export default function HistoryRow({ item, onInspect, disabled }) {
  return (
    <tr>
      <td className="col-id">
        <code>{item.assessment_id.slice(0, 8)}...</code>
      </td>
      <td className="col-date">
        {item.created_at ? new Date(item.created_at).toLocaleString() : 'N/A'}
      </td>
      <td className="col-pd">
        {(item.calibrated_pd * 100).toFixed(2)}%
      </td>
      <td>
        <span className={`badge-pill risk-${item.risk_category.toLowerCase()}`}>
          {item.risk_category}
        </span>
      </td>
      <td>
        <span className={`badge-pill dec-${item.decision.toLowerCase()}`}>
          {item.decision.replace('_', ' ')}
        </span>
      </td>
      <td>
        <button
          type="button"
          className="btn-inspect"
          onClick={() => onInspect(item.assessment_id)}
          disabled={disabled}
        >
          Inspect Record
        </button>
      </td>
    </tr>
  );
}
