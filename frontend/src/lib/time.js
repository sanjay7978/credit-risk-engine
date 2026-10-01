const dateTime = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZoneName: 'short',
});

const dateTimeCompact = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
});

/**
 * Parse a server timestamp. The backend always records UTC (datetime.now(timezone.utc)),
 * but some databases (SQLite) return it without an offset; JavaScript would then read it as
 * local time. Offset-less server timestamps are therefore treated as UTC.
 */
export function parseServerTime(iso) {
  if (!iso) return null;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(iso);
  const date = new Date(hasZone ? iso : `${iso}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** "30 Sept 2026, 17:57 GMT+1" in the viewer's time zone. */
export function formatDateTime(iso) {
  if (!iso) return null;
  const date = parseServerTime(iso);
  if (!date) return null;
  return dateTime.format(date);
}

/** "30 Sept, 17:57" for dense tables. */
export function formatDateTimeCompact(iso) {
  const date = parseServerTime(iso);
  return date ? dateTimeCompact.format(date) : null;
}

export function shortId(id) {
  return id ? String(id).slice(0, 8) : '';
}
