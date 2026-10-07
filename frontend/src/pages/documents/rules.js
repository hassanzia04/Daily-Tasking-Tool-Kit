// Client-side mirror of apps/documents/compliance.py — the backend re-checks
// everything on confirm; this only drives the review screen's hints.
import dayjs from 'dayjs';

const norm = (text) => (text || '').toLowerCase().replace(/[^a-z0-9]/g, '');

export const acceptedList = (type) =>
  (type?.accepted_endorsements || '').split(',').map((s) => s.trim()).filter(Boolean);

export const accepts = (type, name) =>
  acceptedList(type).some((a) => norm(a) && norm(name).includes(norm(a)));

// Mirrors DocumentType.sides_complete: a whole-page part holds the full document
export const sidesComplete = (type, parts) =>
  !type?.sides || type.sides <= 1 || parts.length >= type.sides || parts.some((p) => !p.box?.length);

export const addMonths = (date, months) => dayjs(date).add(months, 'month').subtract(1, 'day');

// Expiry the system would file: latest accepted category, else issue + validity
export const derivedExpiry = (type, s) => {
  if (!type) return null;
  if (acceptedList(type).length) {
    const dates = (s.endorsements || [])
      .filter((e) => e.expiry_date && accepts(type, e.name))
      .map((e) => dayjs(e.expiry_date));
    return dates.length ? dates.reduce((a, b) => (b.isAfter(a) ? b : a)) : null;
  }
  if (type.validity_months && s.issue_date) return addMonths(s.issue_date, type.validity_months);
  return null;
};

// { level: 'green' | 'yellow' | 'red', issues: [{level, text}] }
// context: { duplicateOf, mainAsset } worked out across the whole upload
export const assess = (s, type, asset, context = {}) => {
  const issues = [];
  const red = (text) => issues.push({ level: 'red', text });
  const yellow = (text) => issues.push({ level: 'yellow', text });

  if (!type) red(s.type_as_read === 'Other'
    ? `Not a tracked document ("${s.title_as_printed || 'unknown'}") — pick a type or skip`
    : 'Choose the document type');
  if (!asset) red(s.read_as ? `No ${s.subject === 'driver' ? 'driver' : 'vehicle'} matches "${s.read_as}" — choose one`
    : `Choose the ${s.subject === 'driver' ? 'driver' : 'vehicle'}`);
  if (!s.parts?.length) red('No pages selected');
  else if (!sidesComplete(type, s.parts)) {
    red(`${type.name} has ${type.sides} sides — only ${s.parts.length} added. Use “Add another part” to crop the back side, or leave it in review`);
  }
  if (type && type.expiry_rule !== 'none' && !s.expiry_date) red('Expiry date missing');
  if (type && acceptedList(type).length && !(s.endorsements || []).some((e) => accepts(type, e.name))) {
    red(`No accepted category (${acceptedList(type).join(' / ')})`);
  }

  if (s.confidence && s.confidence !== 'high') yellow(`Reader confidence: ${s.confidence}`);
  if (s.expiry_source === 'calculated') yellow('Expiry was calculated, not printed — check it');
  if (asset && s.subject === 'driver' && s.printed_ids?.length > 1) {
    const own = (asset.civil_id || '').replace(/\D/g, '');
    const others = s.printed_ids.filter((id) => id !== own);
    if (others.length) yellow(`Other ID printed on the document: ${others.join(', ')}`);
  }
  if (s.expiry_date && dayjs(s.expiry_date).isBefore(dayjs(), 'day')) yellow('Already expired');
  if (s.current_expiry && s.expiry_date && dayjs(s.expiry_date).isBefore(dayjs(s.current_expiry))) {
    yellow(`Older than the current one (expires ${dayjs(s.current_expiry).format('DD/MM/YYYY')}) — will be filed as history`);
  }
  if (context.duplicateOf) yellow(`Same as “${context.duplicateOf}” in this upload — skip one`);
  if (s.current_expiry && s.current_expiry === s.expiry_date && (!s.number || s.number === s.current_number)) {
    yellow('Already on file (same expiry) — probably skip');
  }
  if (asset && context.mainAsset && context.mainAsset.id !== asset.id && context.mainAsset.kind === (asset.reg_no ? 'vehicle' : 'driver')) {
    yellow(`Most of this upload is for ${context.mainAsset.label} — this one reads ${asset.reg_no || asset.full_name}. Misfiled scan?`);
  }
  if (asset && type && type.applies_to !== (s.subject === 'driver' ? 'driver' : asset.type)) {
    red(`${type.name} is for ${type.applies_to}s`);
  }

  const level = issues.some((i) => i.level === 'red') ? 'red' : issues.length ? 'yellow' : 'green';
  return { level, issues };
};

export const LEVEL_COLOR = { green: '#22c55e', yellow: '#f59e0b', red: '#ef4444' };
