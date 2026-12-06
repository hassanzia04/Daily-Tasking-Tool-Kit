import dayjs from 'dayjs';

export const STATUS = {
  overdue: { label: 'Overdue', color: 'red' },
  due_soon: { label: 'Due soon', color: 'gold' },
  ok: { label: 'OK', color: 'green' },
  unknown: { label: 'No km', color: 'default' },
  no_plan: { label: 'No plan', color: 'default' },
};

export const fmtDate = (d) => (d ? dayjs(d).format('DD.MM.YYYY') : '');
export const fmtKm = (km) => (km === null || km === undefined ? '—' : Number(km).toLocaleString());

// How the current km was worked out, in words
export const kmBasis = (t) => {
  if (t.ivms_direct) {
    // CueTrans: its odometer is the current km
    const odo = `${t.ivms_provider} odometer on ${fmtDate(t.current_as_of)}: ${fmtKm(t.current_km)} km`;
    return t.anchor ? `${odo} (${fmtKm(t.ivms_km_since)} km since ${t.anchor.label} on ${fmtDate(t.anchor.date)})` : odo;
  }
  if (!t.anchor) return t.current_km === null ? 'No km recorded yet.' : t.warning;
  const parts = [`${t.anchor.label} on ${fmtDate(t.anchor.date)}: ${fmtKm(t.anchor.km)} km`];
  if (t.ivms_km_since !== null && t.ivms_km_since !== undefined) {
    parts.push(`+ ${fmtKm(t.ivms_km_since)} km from ${t.ivms_provider} (to ${fmtDate(t.current_as_of)})`);
  } else if (!t.ivms_provider) {
    parts.push('No IVMS — enter readings to keep it current.');
  }
  return parts.join(' ');
};
