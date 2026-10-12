import React, { useState, useRef, useEffect } from 'react';
import { Card, Segmented, Space, Typography, Table, Button } from 'antd';
import { BarChartOutlined, LineChartOutlined, AimOutlined, TableOutlined } from '@ant-design/icons';
import { colors } from '../../theme';

const { Text } = Typography;

// Validated against the card surface (#1F2937): blue/orange pass every CVD and
// contrast check. Target is a neutral reference line, told apart by shape too.
export const SERIES = {
  actual: { color: '#3987e5', label: 'Actual' },
  estimated: { color: '#d95926', label: 'Estimated (tracker)' },
  target: { color: '#c3c2b7', label: 'Target' },
};

export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const SURFACE = colors.bgContainer;

// Draw at the container's real width so text stays at its true size
const useWidth = () => {
  const ref = useRef(null);
  const [width, setWidth] = useState(760);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(480, Math.round(entry.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
};
const GRID = colors.border;

export const omr = (v) => (v === null || v === undefined
  ? '—'
  : `OMR ${Number(v).toLocaleString('en-US', { minimumFractionDigits: 3, maximumFractionDigits: 3 })}`);

const compact = (v) => {
  const a = Math.abs(v);
  if (a >= 1e6) return `${+(v / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `${+(v / 1e3).toFixed(1)}K`;
  return `${Math.round(v)}`;
};

const niceMax = (max) => {
  if (!max || max <= 0) return 1;
  const exp = 10 ** Math.floor(Math.log10(max));
  const f = max / exp;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * exp;
};

// Column with a 4px rounded data-end, square at the baseline
const columnPath = (x, y, w, h) => {
  if (h <= 0.5) return '';
  const r = Math.min(4, h, w / 2);
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`;
};

// Horizontal bar, rounded at the far end
const barPath = (x, y, w, h) => {
  if (w <= 0.5) return '';
  const r = Math.min(4, w, h / 2);
  return `M${x},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h - r} Q${x + w},${y + h} ${x + w - r},${y + h} H${x} Z`;
};

const Legend = ({ items }) => (
  <Space size={16} wrap>
    {items.map(({ key, shape }) => (
      <Space key={key} size={6}>
        {shape === 'line' ? (
          <svg width="18" height="10" aria-hidden><line x1="1" y1="5" x2="17" y2="5" stroke={SERIES[key].color} strokeWidth="2" strokeLinecap="round" /><circle cx="9" cy="5" r="3" fill={SERIES[key].color} /></svg>
        ) : (
          <svg width="10" height="10" aria-hidden><rect width="10" height="10" rx="2" fill={SERIES[key].color} /></svg>
        )}
        <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{SERIES[key].label}</Text>
      </Space>
    ))}
  </Space>
);

// Values lead, labels follow; series keyed with a short stroke
const Tooltip = ({ x, y, title, rows, width }) => (
  <div style={{
    position: 'absolute', left: `${Math.min(Math.max(x, 0), 100)}%`, top: y,
    transform: x > 60 ? 'translate(calc(-100% - 12px), 0)' : 'translate(12px, 0)',
    background: colors.bgBase, border: `1px solid ${colors.border}`, borderRadius: 6,
    padding: '8px 10px', pointerEvents: 'none', zIndex: 2, minWidth: width || 190,
    boxShadow: '0 4px 14px rgba(0,0,0,0.35)',
  }}>
    <Text style={{ color: colors.textSecondary, fontSize: 11, display: 'block', marginBottom: 4 }}>{title}</Text>
    {rows.map((r) => (
      <div key={r.label} style={{ display: 'flex', alignItems: 'center', gap: 8, lineHeight: '20px' }}>
        {r.color
          ? <span style={{ width: 12, height: 2, background: r.color, borderRadius: 1, flex: 'none' }} />
          : <span style={{ width: 12, flex: 'none' }} />}
        <Text strong style={{ color: colors.textPrimary, fontSize: 12, fontVariantNumeric: 'tabular-nums' }}>{r.value}</Text>
        <Text style={{ color: colors.textSecondary, fontSize: 11 }}>{r.label}</Text>
      </div>
    ))}
  </div>
);

const ChartCard = ({ icon, title, legend, children, footer }) => (
  <Card style={{ background: SURFACE, border: `1px solid ${colors.border}`, borderRadius: 8 }} styles={{ body: { padding: 0 } }}>
    <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}`, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
      {icon}
      <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em', flex: 1 }}>
        {title}
      </Text>
      {legend}
    </div>
    <div style={{ padding: '12px 16px 8px', position: 'relative' }}>{children}</div>
    {footer}
  </Card>
);

const yAxis = (ticks, y, left, right) => ticks.map((t) => (
  <g key={t}>
    <line x1={left} x2={right} y1={y(t)} y2={y(t)} stroke={GRID} strokeWidth="1" />
    <text x={left - 8} y={y(t) + 4} textAnchor="end" fill={colors.textSecondary} fontSize="11"
      style={{ fontVariantNumeric: 'tabular-nums' }}>{compact(t)}</text>
  </g>
));

// ── Year to date: % of target for every KPI ────────────────────────────────
const PercentChart = ({ kpis }) => {
  const [hover, setHover] = useState(null);
  const [ref, W] = useWidth();
  const rows = kpis.map((k) => ({
    ...k,
    actualPct: k.ytd.target && k.ytd.actual != null ? (k.ytd.actual / k.ytd.target) * 100 : null,
    estimatedPct: k.ytd.target && k.ytd.estimated != null ? (k.ytd.estimated / k.ytd.target) * 100 : null,
  }));
  const top = Math.max(120, ...rows.flatMap((r) => [r.actualPct || 0, r.estimatedPct || 0]));
  const scaleMax = Math.ceil(top / 20) * 20;
  const labelW = 200, right = 56, rowH = 46, padTop = 8, axisH = 22;
  const H = padTop + rows.length * rowH + axisH;
  const x = (p) => labelW + (Math.min(p, scaleMax) / scaleMax) * (W - labelW - right);
  const ticks = Array.from({ length: scaleMax / 20 + 1 }, (_, i) => i * 20).filter((t) => t % 40 === 0 || scaleMax <= 140);
  const barH = 12;

  return (
    <div ref={ref} style={{ position: 'relative' }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }} role="img"
        aria-label="Year to date achievement against target for each KPI">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={padTop} y2={H - axisH} stroke={GRID} strokeWidth="1" />
            <text x={x(t)} y={H - 6} textAnchor="middle" fill={colors.textSecondary} fontSize="11">{t}%</text>
          </g>
        ))}
        {/* 100% = target */}
        <line x1={x(100)} x2={x(100)} y1={padTop - 4} y2={H - axisH} stroke={SERIES.target.color} strokeWidth="2" />
        {rows.map((r, i) => {
          const y0 = padTop + i * rowH;
          const bars = [['actual', r.actualPct], ...(r.has_estimate ? [['estimated', r.estimatedPct]] : [])];
          const block = bars.length * barH + (bars.length - 1) * 2;
          const start = y0 + (rowH - block) / 2;
          return (
            <g key={r.key}
              onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(i)} onBlur={() => setHover(null)} tabIndex={0} style={{ outline: 'none' }}>
              <rect x={0} y={y0} width={W} height={rowH} fill={hover === i ? colors.bgElevated : 'transparent'} opacity="0.35" />
              <text x={0} y={y0 + rowH / 2 - 2} fill={colors.textPrimary} fontSize="12" fontWeight="600">{r.label}</text>
              <text x={0} y={y0 + rowH / 2 + 12} fill={colors.textSecondary} fontSize="10">
                {r.kind === 'cost' ? 'of budget · lower is better' : 'of target'}
              </text>
              {r.ytd.target == null ? (
                <text x={labelW} y={y0 + rowH / 2 + 4} fill={colors.textSecondary} fontSize="11">No target set</text>
              ) : bars.map(([key, p], j) => {
                const by = start + j * (barH + 2);
                if (p == null) {
                  return <text key={key} x={labelW + 4} y={by + barH - 2} fill={colors.textSecondary} fontSize="10">{key === 'actual' ? 'No actuals yet' : '—'}</text>;
                }
                return (
                  <g key={key}>
                    <path d={barPath(labelW, by, x(p) - labelW, barH)} fill={SERIES[key].color} />
                    <text x={x(p) + 6} y={by + barH - 2} fill={colors.textPrimary} fontSize="11"
                      style={{ fontVariantNumeric: 'tabular-nums' }}>{p.toFixed(0)}%{p > scaleMax ? '+' : ''}</text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      {hover !== null && rows[hover].ytd.target != null && (
        <Tooltip
          x={(x(100) / W) * 100}
          y={padTop + hover * rowH}
          title={rows[hover].label}
          rows={[
            { label: 'target', value: omr(rows[hover].ytd.target), color: SERIES.target.color },
            ...(rows[hover].has_estimate ? [{ label: 'estimated', value: omr(rows[hover].ytd.estimated), color: SERIES.estimated.color }] : []),
            { label: 'actual', value: omr(rows[hover].ytd.actual), color: SERIES.actual.color },
          ]}
        />
      )}
    </div>
  );
};

// ── One KPI month by month: columns for actual/estimated, target as a line ──
const MonthlyChart = ({ kpi }) => {
  const [hover, setHover] = useState(null);
  const [ref, W] = useWidth();
  const H = 270, pad = { top: 16, right: 12, bottom: 28, left: 52 };
  const iW = W - pad.left - pad.right, iH = H - pad.top - pad.bottom;
  const band = iW / 12;
  const series = ['actual', ...(kpi.has_estimate ? ['estimated'] : [])];
  const max = niceMax(Math.max(0, ...kpi.months.flatMap((m) => [m.target, m.actual, m.estimated].filter((v) => v != null))));
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  const y = (v) => pad.top + iH - (v / max) * iH;
  const barW = Math.min(20, (band * 0.62 - 2 * (series.length - 1)) / series.length);
  const cx = (i) => pad.left + band * i + band / 2;

  // Target line breaks where a month has no target
  const segments = [];
  kpi.months.forEach((m, i) => {
    if (m.target == null) return;
    const pt = `${cx(i)},${y(m.target)}`;
    const last = segments[segments.length - 1];
    if (last && last.end === i - 1) { last.pts.push(pt); last.end = i; } else segments.push({ pts: [pt], end: i });
  });

  const m = hover !== null ? kpi.months[hover] : null;
  return (
    <div ref={ref} style={{ position: 'relative' }} onMouseLeave={() => setHover(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }} role="img"
        aria-label={`${kpi.label} by month: target, estimated and actual`}>
        {yAxis(ticks, y, pad.left, W - pad.right)}
        {hover !== null && <rect x={pad.left + band * hover} y={pad.top} width={band} height={iH} fill={colors.bgElevated} opacity="0.35" />}
        {kpi.months.map((mo, i) => {
          const groupW = series.length * barW + (series.length - 1) * 2;
          return series.map((key, j) => {
            const v = mo[key];
            if (v == null) return null;
            const bx = cx(i) - groupW / 2 + j * (barW + 2);
            return <path key={`${i}-${key}`} d={columnPath(bx, y(v), barW, y(0) - y(v))} fill={SERIES[key].color} />;
          });
        })}
        {segments.map((s, i) => (
          <polyline key={i} points={s.pts.join(' ')} fill="none" stroke={SERIES.target.color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        ))}
        {kpi.months.map((mo, i) => mo.target != null && (
          <circle key={i} cx={cx(i)} cy={y(mo.target)} r="4" fill={SERIES.target.color} stroke={SURFACE} strokeWidth="2" />
        ))}
        <line x1={pad.left} x2={W - pad.right} y1={y(0)} y2={y(0)} stroke={colors.textSecondary} strokeOpacity="0.5" strokeWidth="1" />
        {MONTHS.map((name, i) => (
          <text key={name} x={cx(i)} y={H - 8} textAnchor="middle" fill={colors.textSecondary} fontSize="11">{name}</text>
        ))}
        {/* Hit targets: the whole month band */}
        {MONTHS.map((name, i) => (
          <rect key={name} x={pad.left + band * i} y={pad.top} width={band} height={iH + 20} fill="transparent"
            tabIndex={0} style={{ outline: 'none' }}
            onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} />
        ))}
      </svg>
      {m && (
        <Tooltip
          x={(cx(hover) / W) * 100}
          y={8}
          title={MONTHS[hover]}
          rows={[
            { label: 'target', value: omr(m.target), color: SERIES.target.color },
            ...(kpi.has_estimate ? [{ label: 'estimated', value: omr(m.estimated), color: SERIES.estimated.color }] : []),
            { label: 'actual', value: m.actual == null ? 'Not entered' : omr(m.actual), color: SERIES.actual.color },
            ...(m.actual != null && m.target != null ? [{
              label: kpi.kind === 'cost' ? (m.actual <= m.target ? 'under target' : 'over target') : (m.actual >= m.target ? 'above target' : 'below target'),
              value: omr(Math.abs(m.actual - m.target)),
            }] : []),
          ]}
        />
      )}
    </div>
  );
};

// ── Running total through the year against the cumulative target ───────────
const cumulative = (months, key, lastIndex) => {
  let sum = 0;
  return months.map((m, i) => {
    if (i > lastIndex) return null;
    sum += m[key] || 0;
    return sum;
  });
};

const CumulativeChart = ({ kpi, currentMonth }) => {
  const [hover, setHover] = useState(null);
  const [ref, W] = useWidth();
  const H = 270, pad = { top: 16, right: 92, bottom: 28, left: 52 };
  const iW = W - pad.left - pad.right, iH = H - pad.top - pad.bottom;
  const cx = (i) => pad.left + (i / 11) * iW;

  const lastWith = (key) => kpi.months.reduce((last, m, i) => (m[key] != null ? i : last), -1);
  const lines = [
    { key: 'target', values: cumulative(kpi.months, 'target', lastWith('target')) },
    ...(kpi.has_estimate ? [{ key: 'estimated', values: cumulative(kpi.months, 'estimated', lastWith('estimated')) }] : []),
    { key: 'actual', values: cumulative(kpi.months, 'actual', lastWith('actual')) },
  ].filter((l) => l.values.some((v) => v != null));

  const max = niceMax(Math.max(0, ...lines.flatMap((l) => l.values.filter((v) => v != null))));
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  const y = (v) => pad.top + iH - (v / max) * iH;

  // End labels: one per line, dropped when it would collide with one already placed
  const placed = [];
  const endLabels = [...lines].reverse().map((l) => {
    const i = l.values.reduce((last, v, idx) => (v != null ? idx : last), -1);
    const ly = y(l.values[i]);
    if (placed.some((p) => Math.abs(p - ly) < 14)) return null;
    placed.push(ly);
    return { key: l.key, x: cx(i), y: ly, value: l.values[i] };
  }).filter(Boolean);

  const handleMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const vx = ((e.clientX - rect.left) / rect.width) * W;
    setHover(Math.max(0, Math.min(11, Math.round(((vx - pad.left) / iW) * 11))));
  };

  const missing = kpi.months.filter((m, i) => m.actual == null && i <= lastWith('actual')).map((m) => MONTHS[m.month - 1]);

  return (
    <div ref={ref} style={{ position: 'relative' }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }} role="img"
        aria-label={`${kpi.label}: running total against cumulative target`}
        onMouseMove={handleMove} onMouseLeave={() => setHover(null)}>
        {yAxis(ticks, y, pad.left, W - pad.right)}
        {currentMonth && (
          <text x={cx(currentMonth - 1)} y={pad.top - 4} textAnchor="middle" fill={colors.textSecondary} fontSize="10">today</text>
        )}
        {hover !== null && <line x1={cx(hover)} x2={cx(hover)} y1={pad.top} y2={pad.top + iH} stroke={colors.textSecondary} strokeWidth="1" />}
        {lines.map((l) => {
          const pts = l.values.map((v, i) => (v == null ? null : `${cx(i)},${y(v)}`)).filter(Boolean);
          return (
            <g key={l.key}>
              {l.key === 'actual' && pts.length > 1 && (
                <polygon points={`${cx(0)},${y(0)} ${pts.join(' ')} ${pts[pts.length - 1].split(',')[0]},${y(0)}`}
                  fill={SERIES.actual.color} opacity="0.1" />
              )}
              <polyline points={pts.join(' ')} fill="none" stroke={SERIES[l.key].color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
              {hover !== null && l.values[hover] != null && (
                <circle cx={cx(hover)} cy={y(l.values[hover])} r="4" fill={SERIES[l.key].color} stroke={SURFACE} strokeWidth="2" />
              )}
            </g>
          );
        })}
        {endLabels.map((lb) => (
          <g key={lb.key}>
            <circle cx={lb.x} cy={lb.y} r="4" fill={SERIES[lb.key].color} stroke={SURFACE} strokeWidth="2" />
            <text x={lb.x + 8} y={lb.y + 4} fill={colors.textPrimary} fontSize="11" style={{ fontVariantNumeric: 'tabular-nums' }}>
              {compact(lb.value)}
            </text>
          </g>
        ))}
        <line x1={pad.left} x2={W - pad.right} y1={y(0)} y2={y(0)} stroke={colors.textSecondary} strokeOpacity="0.5" strokeWidth="1" />
        {MONTHS.map((name, i) => (
          <text key={name} x={cx(i)} y={H - 8} textAnchor="middle" fill={colors.textSecondary} fontSize="11">{name}</text>
        ))}
      </svg>
      {hover !== null && (
        <Tooltip
          x={(cx(hover) / W) * 100}
          y={8}
          title={`January – ${MONTHS[hover]}`}
          rows={lines.filter((l) => l.values[hover] != null).reverse().map((l) => ({
            label: l.key === 'estimated' ? 'estimated' : l.key,
            value: omr(l.values[hover]),
            color: SERIES[l.key].color,
          }))}
        />
      )}
      {missing.length > 0 && (
        <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
          Actual not entered for {missing.join(', ')} — counted as nothing in the running total.
        </Text>
      )}
    </div>
  );
};

// ── The Charts tab ─────────────────────────────────────────────────────────
const KpiCharts = ({ data }) => {
  const [selected, setSelected] = useState('total_revenue');
  const [showTable, setShowTable] = useState(false);
  const kpi = data.kpis.find((k) => k.key === selected) || data.kpis[0];
  const through = MONTHS[data.through - 1];
  const legendKeys = (shapeTarget) => [
    { key: 'actual', shape: shapeTarget === 'line' ? 'line' : 'bar' },
    ...(kpi.has_estimate ? [{ key: 'estimated', shape: shapeTarget === 'line' ? 'line' : 'bar' }] : []),
    { key: 'target', shape: 'line' },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <ChartCard
        icon={<AimOutlined style={{ color: colors.primary, fontSize: 13 }} />}
        title={`Year to date — January to ${through} ${data.year}`}
        legend={<Legend items={[{ key: 'actual' }, { key: 'estimated' }, { key: 'target', shape: 'line' }]} />}
      >
        <PercentChart kpis={data.kpis} />
      </ChartCard>

      <Segmented
        value={kpi.key}
        onChange={setSelected}
        options={data.kpis.map((k) => ({ label: k.label, value: k.key }))}
        style={{ alignSelf: 'flex-start' }}
      />

      <ChartCard
        icon={<BarChartOutlined style={{ color: colors.primary, fontSize: 13 }} />}
        title={`${kpi.label} — by month`}
        legend={<Legend items={legendKeys('bar')} />}
        footer={(
          <div style={{ padding: '0 16px 12px' }}>
            <Button size="small" icon={<TableOutlined />} onClick={() => setShowTable((s) => !s)}>
              {showTable ? 'Hide table' : 'Show as table'}
            </Button>
            {showTable && (
              <Table
                style={{ marginTop: 10 }}
                size="small"
                pagination={false}
                scroll={{ x: 700 }}
                dataSource={kpi.months.map((m) => ({ ...m, key: m.month }))}
                columns={[
                  { title: 'Month', dataIndex: 'month', render: (v) => MONTHS[v - 1], width: 80 },
                  { title: 'Target', dataIndex: 'target', align: 'right', render: omr },
                  ...(kpi.has_estimate ? [{ title: 'Estimated', dataIndex: 'estimated', align: 'right', render: omr }] : []),
                  { title: 'Actual', dataIndex: 'actual', align: 'right', render: omr },
                  {
                    title: 'Actual − Target', key: 'var', align: 'right',
                    render: (_, m) => (m.actual != null && m.target != null ? omr(m.actual - m.target).replace('OMR -', '−OMR ') : '—'),
                  },
                ]}
              />
            )}
          </div>
        )}
      >
        <MonthlyChart kpi={kpi} />
      </ChartCard>

      <ChartCard
        icon={<LineChartOutlined style={{ color: colors.primary, fontSize: 13 }} />}
        title={`${kpi.label} — running total vs target`}
        legend={<Legend items={legendKeys('line')} />}
      >
        <CumulativeChart kpi={kpi} currentMonth={data.current_month} />
      </ChartCard>
    </Space>
  );
};

export default KpiCharts;
