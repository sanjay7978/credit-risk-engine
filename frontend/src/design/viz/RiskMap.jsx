import { memo, useLayoutEffect, useMemo, useRef, useState } from 'react';

import { formatAmount, formatPct } from '../../lib/format';
import { decisionMeta } from '../../lib/policy';
import { amountTicks, boundarySegments, cellStrength, compactAmount, describeMap } from '../../lib/riskMap';

const center = (col, row) => ({ x: col + 0.5, y: row + 0.5 });
const pct = (value, total) => `${(value / total) * 100}%`;

function CellTip({ cell, tags, cols, rows, col, row }) {
  const meta = decisionMeta(cell.decision);
  const align = col < 4 ? 'start' : col > cols - 5 ? 'end' : 'middle';
  // Upper half opens downward, lower half upward, so the tip stays inside the scrolling frame.
  const below = row < rows / 2;
  return (
    <div
      className={`ds-riskmap__tip is-${align} ${below ? 'is-below' : ''}`}
      style={{ left: pct(col + 0.5, cols), top: pct(below ? row + 1 : row, rows) }}
      role="presentation"
    >
      <div className="ds-riskmap__tip-head">
        <span className="num">{formatAmount(cell.amount)}</span>
        <span className="ds-riskmap__tip-sep">·</span>
        <span className="num">{cell.months} mo</span>
      </div>
      <div className={`ds-riskmap__tip-decision tone-${meta.tone}`}>
        <span className="ds-riskmap__swatch" /> {meta.label} <span className="num">{formatPct(cell.pd)}</span>
      </div>
      <div className="ds-riskmap__tip-row">
        {cell.payment == null ? 'Payment not provided' : <>Payment <span className="num">{formatAmount(cell.payment)}</span> / month</>}
      </div>
      {tags.map((tag) => <div key={tag} className="ds-riskmap__tip-tag">{tag}</div>)}
      <div className="ds-riskmap__tip-hint">{cell.is_request ? 'Click to show it in the scenario lab' : 'Click to try it in the scenario lab'}</div>
    </div>
  );
}

/** One cell; memoised so hovering or focusing re-renders only the cells whose tab stop changes. */
const Cell = memo(function Cell({ r, c, info, tabbable }) {
  return (
    <div
      role="gridcell"
      data-r={r}
      data-c={c}
      tabIndex={tabbable ? 0 : -1}
      aria-label={info.label}
      className={info.className}
      style={info.style}
    />
  );
});

/**
 * Decision across a grid of loan amounts (across) and terms (down) for one applicant.
 *
 * Each cell is coloured by its policy zone and shaded by how far it sits from a threshold;
 * zone edges are drawn as lines. The submitted application is the pulsing dot, the closest
 * approvable cell is ringed, counteroffers are pinned. Cells are a keyboard grid (arrow keys,
 * Enter); the picture itself is described in text for screen readers.
 */
export default function RiskMap({ map, pins = [], onSelect }) {
  const rows = map.cells.length;
  const cols = map.cells[0].length;
  const { request, closest_approval: closest } = map;
  const thresholds = map.policy.thresholds;
  const gridRef = useRef(null);
  const scrollRef = useRef(null);

  // On narrow screens the map scrolls sideways: open it centred on the submitted application.
  useLayoutEffect(() => {
    const box = scrollRef.current;
    if (!box) return undefined;
    const centre = () => {
      if (box.scrollWidth <= box.clientWidth) return;
      const cell = gridRef.current?.querySelector(`[data-r="${request.row}"][data-c="${request.col}"]`);
      if (!cell) return;
      const offset = cell.getBoundingClientRect().left - box.getBoundingClientRect().left + box.scrollLeft;
      box.scrollLeft = offset - box.clientWidth / 2;
    };
    if (box.clientWidth > 0 || typeof ResizeObserver === 'undefined') {
      centre();
      return undefined;
    }
    // Mounted inside a closed tab: centre once, when the tab first shows it.
    const observer = new ResizeObserver(() => {
      if (box.clientWidth === 0) return;
      centre();
      observer.disconnect();
    });
    observer.observe(box);
    return () => observer.disconnect();
  }, [request.row, request.col]);
  const [focus, setFocus] = useState({ row: request.row, col: request.col });
  const [active, setActive] = useState(null);

  const segments = useMemo(() => boundarySegments(map.cells), [map.cells]);
  const ticks = useMemo(() => amountTicks(cols, request.col), [cols, request.col]);
  const pinAt = useMemo(() => new Map(pins.map((p) => [`${p.row}:${p.col}`, p.offer])), [pins]);

  // Labels, classes and shading per cell, computed once per map (not on every hover).
  const info = useMemo(() => map.cells.map((cellsRow, r) => cellsRow.map((cell, c) => {
    const meta = decisionMeta(cell.decision);
    const isRequest = r === request.row && c === request.col;
    const tags = [];
    if (isRequest) tags.push('The application as submitted');
    if (closest && r === closest.row && c === closest.col) tags.push('Closest approval');
    const offer = pinAt.get(`${r}:${c}`);
    if (offer) tags.push(`Counteroffer at ${(offer.apr * 100).toFixed(1)}% APR`);
    if (!cell.within_training_range) tags.push('Outside the training data: an extrapolation');
    return {
      tags,
      label: `${formatAmount(cell.amount)} over ${cell.months} months: ${meta.label}, PD ${formatPct(cell.pd)}${tags.length ? `. ${tags.join('. ')}` : ''}`,
      className: `ds-riskmap__cell tone-${meta.tone} ${cell.within_training_range ? '' : 'is-extrapolated'} ${isRequest ? 'is-request' : ''}`,
      style: { '--k': cellStrength(cell.pd, thresholds), '--c': c, '--r': r },
    };
  })), [map.cells, request.row, request.col, closest, pinAt, thresholds]);

  const show = (row, col) => setActive((prev) => (prev?.row === row && prev?.col === col ? prev : { row, col }));
  const cellAt = (target) => {
    const el = target.closest?.('[data-r]');
    return el ? { row: Number(el.dataset.r), col: Number(el.dataset.c) } : null;
  };

  const move = (row, col) => {
    const next = { row: Math.max(0, Math.min(rows - 1, row)), col: Math.max(0, Math.min(cols - 1, col)) };
    setFocus(next);
    setActive(next);
    gridRef.current?.querySelector(`[data-r="${next.row}"][data-c="${next.col}"]`)?.focus();
  };

  const onKeyDown = (event) => {
    const { row, col } = focus;
    const keys = {
      ArrowRight: [row, col + 1],
      ArrowLeft: [row, col - 1],
      ArrowDown: [row + 1, col],
      ArrowUp: [row - 1, col],
      Home: [row, 0],
      End: [row, cols - 1],
    };
    if (keys[event.key]) {
      event.preventDefault();
      move(...keys[event.key]);
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onSelect?.(map.cells[row][col]);
    }
  };

  const req = center(request.col, request.row);
  const best = closest ? center(closest.col, closest.row) : null;
  const shown = active ? map.cells[active.row][active.col] : null;

  return (
    <figure className="ds-riskmap">
      <p className="ds-visually-hidden">{describeMap(map)}</p>
      <div className="ds-riskmap__scroll" ref={scrollRef}>
        <div className="ds-riskmap__frame">
          <div className="ds-riskmap__ytitle" aria-hidden="true">Term</div>
          <div className="ds-riskmap__yaxis" aria-hidden="true">
            {map.months.map((m, r) => (
              <span key={m} className={`ds-riskmap__ytick ${active?.row === r ? 'is-active' : ''} ${request.row === r ? 'is-request' : ''}`}>{m} mo</span>
            ))}
          </div>

          <div className="ds-riskmap__plot" style={{ '--cols': cols, '--rows': rows }} onMouseLeave={() => setActive(null)}>
            <div
              ref={gridRef}
              className="ds-riskmap__grid"
              role="grid"
              aria-label="Decision by loan amount and term. Use the arrow keys to move and Enter to try a cell in the scenario lab."
              onKeyDown={onKeyDown}
              onMouseOver={(event) => { const at = cellAt(event.target); if (at) show(at.row, at.col); }}
              onFocus={(event) => { const at = cellAt(event.target); if (at) { setFocus(at); show(at.row, at.col); } }}
              onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setActive(null); }}
              onClick={(event) => {
                const at = cellAt(event.target);
                if (!at) return;
                setFocus(at);
                onSelect?.(map.cells[at.row][at.col]);
              }}
            >
              {map.cells.map((cellsRow, r) => (
                <div key={map.months[r]} role="row" className="ds-riskmap__row">
                  {cellsRow.map((cell, c) => (
                    <Cell key={cell.amount} r={r} c={c} info={info[r][c]} tabbable={focus.row === r && focus.col === c} />
                  ))}
                </div>
              ))}
            </div>

            <svg className="ds-riskmap__overlay" viewBox={`0 0 ${cols} ${rows}`} preserveAspectRatio="none" aria-hidden="true">
              {active && (
                <g className="ds-riskmap__cross">
                  <line x1={active.col + 0.5} y1={0} x2={active.col + 0.5} y2={rows} />
                  <line x1={0} y1={active.row + 0.5} x2={cols} y2={active.row + 0.5} />
                </g>
              )}
              <g className="ds-riskmap__edges">
                {segments.map((s) => <line key={`${s.x1}-${s.y1}-${s.x2}-${s.y2}`} {...s} />)}
              </g>
              {best && <line className="ds-riskmap__path" x1={req.x} y1={req.y} x2={best.x} y2={best.y} pathLength="1" />}
            </svg>

            {pins.map(({ row, col }) => (
              <span key={`pin-${row}-${col}`} className="ds-riskmap__pin" style={{ left: pct(col + 0.5, cols), top: pct(row + 0.5, rows) }} aria-hidden="true" />
            ))}
            {best && <span className="ds-riskmap__target" style={{ left: pct(best.x, cols), top: pct(best.y, rows) }} aria-hidden="true" />}
            <span className={`ds-riskmap__dot tone-${decisionMeta(request.decision).tone}`} style={{ left: pct(req.x, cols), top: pct(req.y, rows) }} aria-hidden="true" />

            {shown && <CellTip cell={shown} tags={info[active.row][active.col].tags} cols={cols} rows={rows} col={active.col} row={active.row} />}
          </div>

          <div className="ds-riskmap__xaxis" style={{ '--cols': cols }} aria-hidden="true">
            {ticks.map((c) => (
              <span
                key={c}
                className={`ds-riskmap__xtick ${c === request.col ? 'is-request' : ''} ${active?.col === c ? 'is-active' : ''} ${c === 0 ? 'is-first' : ''} ${c === cols - 1 ? 'is-last' : ''}`}
                style={{ left: pct(c + 0.5, cols) }}
              >
                {c === request.col ? `${compactAmount(map.amounts[c])} asked` : compactAmount(map.amounts[c])}
              </span>
            ))}
          </div>
          <div className="ds-riskmap__xtitle" aria-hidden="true">Loan amount</div>
        </div>
      </div>

      <figcaption className="ds-riskmap__legend">
        <span className="ds-riskmap__key"><span className="ds-riskmap__key-swatch tone-approve" />Approve</span>
        <span className="ds-riskmap__key"><span className="ds-riskmap__key-swatch tone-review" />Manual review</span>
        <span className="ds-riskmap__key"><span className="ds-riskmap__key-swatch tone-reject" />Reject</span>
        <span className="ds-riskmap__key"><span className="ds-riskmap__key-swatch is-extrapolated" />Outside training data</span>
        <span className="ds-riskmap__key"><span className="ds-riskmap__key-dot" />As submitted</span>
        {best && <span className="ds-riskmap__key"><span className="ds-riskmap__key-ring" />Closest approval</span>}
        {pins.length > 0 && <span className="ds-riskmap__key"><span className="ds-riskmap__key-pin" />Counteroffer</span>}
      </figcaption>
    </figure>
  );
}
