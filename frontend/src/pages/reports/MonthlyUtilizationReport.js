import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Row, Col, Card, DatePicker, Typography, Space, Button, Spin, Segmented,
} from 'antd';
import {
  ArrowLeftOutlined, ReloadOutlined, DownloadOutlined, CarOutlined, TeamOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import * as XLSX from 'xlsx';
import { useNavigate } from 'react-router-dom';
import { getUtilizationReport } from '../../api/operations';
import { colors } from '../../theme';

const { Text, Title } = Typography;

// ── Cell status config ────────────────────────────────────────────────────────
const TRUCK_CFG = {
  W: { label: 'W', bg: '#1a3a1a', color: '#4ade80', title: 'Working'    },
  B: { label: 'B', bg: '#3a1a1a', color: '#f87171', title: 'Breakdown'  },
  S: { label: 'S', bg: '#1e1e1e', color: '#6b7280', title: 'Stand-by'   },
};
const DRIVER_CFG = {
  T: { label: 'T', bg: '#1a2e3a', color: '#60a5fa', title: 'On Trips'   },
  U: { label: 'U', bg: '#3a2a1a', color: '#fb923c', title: 'Unavailable' },
  I: { label: 'I', bg: '#1e1e1e', color: '#6b7280', title: 'Idle'       },
};

// ── KPI pill ──────────────────────────────────────────────────────────────────
const KpiPill = ({ label, pct, count, color, total }) => (
  <div style={{
    flex: 1, background: colors.bgContainer, border: `1px solid ${colors.border}`,
    borderRadius: 8, padding: '14px 16px', textAlign: 'center', minWidth: 120,
  }}>
    <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.07em', display: 'block', marginBottom: 6 }}>
      {label}
    </Text>
    <Text style={{ color, fontSize: 32, fontWeight: 800, display: 'block', lineHeight: 1 }}>
      {pct}%
    </Text>
    <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block', marginTop: 4 }}>
      {count} days
    </Text>
    <div style={{ marginTop: 8, background: colors.bgBase, borderRadius: 3, height: 6, overflow: 'hidden' }}>
      <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: 3, transition: 'width 0.4s ease' }} />
    </div>
  </div>
);

// ── Stacked daily bar chart (CSS) ─────────────────────────────────────────────
const StackedChart = ({ days, dailyTotals, cfg, keys }) => {
  if (!days || days.length === 0) return null;
  const [a, b, c] = keys;
  const maxTotal = Math.max(...days.map(d => {
    const t = dailyTotals[String(d)] || {};
    return (t[a] || 0) + (t[b] || 0) + (t[c] || 0);
  }), 1);

  return (
    <div style={{ overflowX: 'auto', paddingBottom: 4 }}>
      <div style={{ display: 'flex', alignItems: 'flex-end', gap: 2, height: 90, minWidth: days.length * 22 }}>
        {days.map(d => {
          const tot = dailyTotals[String(d)] || {};
          const va = tot[a] || 0, vb = tot[b] || 0, vc = tot[c] || 0;
          const total = va + vb + vc;
          const pctA = total ? (va / maxTotal) * 100 : 0;
          const pctB = total ? (vb / maxTotal) * 100 : 0;
          const pctC = total ? (vc / maxTotal) * 100 : 0;
          return (
            <div key={d} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', minWidth: 18 }}>
              <div style={{ display: 'flex', flexDirection: 'column-reverse', width: '100%', height: 72, gap: 1 }}>
                <div style={{ width: '100%', height: `${pctA}%`, background: cfg[Object.keys(cfg)[0]].color, borderRadius: '2px 2px 0 0', opacity: 0.85, transition: 'height 0.3s' }} />
                <div style={{ width: '100%', height: `${pctB}%`, background: cfg[Object.keys(cfg)[1]].color, opacity: 0.85 }} />
                <div style={{ width: '100%', height: `${pctC}%`, background: cfg[Object.keys(cfg)[2]].color, opacity: 0.85 }} />
              </div>
              <Text style={{ color: colors.textSecondary, fontSize: 9, marginTop: 2, display: 'block' }}>{d}</Text>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ── Utilization grid ──────────────────────────────────────────────────────────
const UtilGrid = ({ rows, days, dailyTotals, cfg, colKey1, colKey2, colKey3, colLabel1, colLabel2, colLabel3, rowLabelKey, selectedMonth }) => {
  const today      = dayjs();
  const isCurrentMonth = selectedMonth && selectedMonth.isSame(today, 'month');
  const todayDay   = isCurrentMonth ? today.date() : null;
  const CELL_W = 28;
  const ROW_H  = 22;
  const LABEL_W = 130;
  const SUM_W  = 72;

  const statusStyle = (s) => {
    const c = cfg[s] || {};
    return {
      display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
      width: CELL_W, height: ROW_H,
      background: c.bg || colors.bgBase,
      color: c.color || colors.textSecondary,
      fontSize: 10, fontWeight: 700, fontFamily: 'monospace',
      borderRight: `1px solid ${colors.bgBase}`,
    };
  };

  const headerCell = (content, width, extra = {}) => (
    <div style={{
      width, minWidth: width, height: ROW_H + 2,
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: colors.bgElevated, color: colors.textSecondary,
      fontSize: 10, fontWeight: 600, fontFamily: 'monospace',
      borderRight: `1px solid ${colors.border}`, borderBottom: `1px solid ${colors.border}`,
      ...extra,
    }}>
      {content}
    </div>
  );

  const totRow = (label, key, color) => (
    <div style={{ display: 'flex', alignItems: 'center' }}>
      <div style={{
        position: 'sticky', left: 0, zIndex: 2,
        width: LABEL_W, minWidth: LABEL_W, height: ROW_H,
        background: colors.bgElevated, borderRight: `1px solid ${colors.border}`,
        display: 'flex', alignItems: 'center', paddingLeft: 8,
      }}>
        <Text style={{ color, fontSize: 10, fontWeight: 700 }}>{label}</Text>
      </div>
      {days.map(d => {
        const v = (dailyTotals[String(d)] || {})[key] || 0;
        return (
          <div key={d} style={{
            width: CELL_W, minWidth: CELL_W, height: ROW_H,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: colors.bgElevated, color,
            fontSize: 10, fontWeight: 700, fontFamily: 'monospace',
            borderRight: `1px solid ${colors.border}`,
          }}>{v}</div>
        );
      })}
      {[colKey1, colKey2, colKey3].map((k, i) => (
        <div key={k} style={{
          width: SUM_W, minWidth: SUM_W, height: ROW_H,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          background: colors.bgElevated, color: colors.textSecondary,
          fontSize: 10, borderRight: `1px solid ${colors.border}`,
        }}>—</div>
      ))}
    </div>
  );

  const pctRow = (label, key, color) => {
    const totals = days.map(d => {
      const dt = dailyTotals[String(d)] || {};
      return (dt[colKey1] || 0) + (dt[colKey2] || 0) + (dt[colKey3] || 0);
    });
    return (
      <div style={{ display: 'flex', alignItems: 'center' }}>
        <div style={{
          position: 'sticky', left: 0, zIndex: 2,
          width: LABEL_W, minWidth: LABEL_W, height: ROW_H,
          background: colors.bgElevated, borderRight: `1px solid ${colors.border}`,
          display: 'flex', alignItems: 'center', paddingLeft: 8,
        }}>
          <Text style={{ color, fontSize: 10, fontWeight: 700 }}>{label}</Text>
        </div>
        {days.map((d, idx) => {
          const dt = dailyTotals[String(d)] || {};
          const v = dt[key] || 0;
          const pct = totals[idx] ? Math.round(v / totals[idx] * 100) : 0;
          return (
            <div key={d} style={{
              width: CELL_W, minWidth: CELL_W, height: ROW_H,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              background: colors.bgElevated, color,
              fontSize: 9, fontWeight: 700, fontFamily: 'monospace',
              borderRight: `1px solid ${colors.border}`,
            }}>{pct}%</div>
          );
        })}
        {[colKey1, colKey2, colKey3].map((k) => (
          <div key={k} style={{
            width: SUM_W, minWidth: SUM_W, height: ROW_H,
            background: colors.bgElevated, borderRight: `1px solid ${colors.border}`,
          }} />
        ))}
      </div>
    );
  };

  return (
    <div style={{ overflowX: 'auto', border: `1px solid ${colors.border}`, borderRadius: 6 }}>
      <div style={{ minWidth: LABEL_W + days.length * CELL_W + SUM_W * 3 }}>

        {/* Header */}
        <div style={{ display: 'flex', position: 'sticky', top: 0, zIndex: 10 }}>
          {headerCell('Truck / Driver', LABEL_W, { position: 'sticky', left: 0, zIndex: 11, justifyContent: 'flex-start', paddingLeft: 8 })}
          {days.map(d => headerCell(d, CELL_W))}
          {headerCell(colLabel1, SUM_W, { color: cfg[Object.keys(cfg)[0]].color })}
          {headerCell(colLabel2, SUM_W, { color: cfg[Object.keys(cfg)[1]].color })}
          {headerCell(colLabel3, SUM_W, { color: cfg[Object.keys(cfg)[2]].color })}
        </div>

        {/* Data rows */}
        {rows.map((row, ri) => (
          <div key={ri} style={{ display: 'flex', alignItems: 'center', borderBottom: `1px solid ${colors.border}` }}>
            {/* Sticky label */}
            <div style={{
              position: 'sticky', left: 0, zIndex: 2,
              width: LABEL_W, minWidth: LABEL_W, height: ROW_H,
              background: ri % 2 === 0 ? colors.bgContainer : colors.bgBase,
              borderRight: `1px solid ${colors.border}`,
              display: 'flex', alignItems: 'center', paddingLeft: 8,
              overflow: 'hidden',
            }}>
              <Text style={{ color: colors.textPrimary, fontSize: 11, fontFamily: 'monospace', fontWeight: 600, whiteSpace: 'nowrap' }}>
                {row[rowLabelKey]}
              </Text>
            </div>

            {/* Day cells */}
            {days.map(d => {
              const isFuture = todayDay !== null && d > todayDay;
              const s = isFuture ? '' : (row.days[String(d)] || '');
              const c = isFuture ? {} : (cfg[s] || {});
              return (
                <div key={d} style={{
                  width: CELL_W, minWidth: CELL_W, height: ROW_H,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  background: isFuture ? 'transparent' : (c.bg || (ri % 2 === 0 ? colors.bgContainer : colors.bgBase)),
                  color: isFuture ? 'transparent' : (c.color || colors.textSecondary),
                  fontSize: 10, fontWeight: 700, fontFamily: 'monospace',
                  borderRight: `1px solid rgba(255,255,255,0.04)`,
                }}>
                  {s}
                </div>
              );
            })}

            {/* Summary cells */}
            {[
              { k: colKey1, col: cfg[Object.keys(cfg)[0]].color },
              { k: colKey2, col: cfg[Object.keys(cfg)[1]].color },
              { k: colKey3, col: cfg[Object.keys(cfg)[2]].color },
            ].map(({ k, col }) => (
              <div key={k} style={{
                width: SUM_W, minWidth: SUM_W, height: ROW_H,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: colors.bgElevated,
                color: row[k] > 0 ? col : colors.textSecondary,
                fontSize: 11, fontWeight: 700, fontFamily: 'monospace',
                borderLeft: `1px solid ${colors.border}`,
              }}>
                {row[k]}
              </div>
            ))}
          </div>
        ))}

        {/* Divider */}
        <div style={{ height: 2, background: colors.border }} />

        {/* Total rows */}
        {totRow(colLabel1, colKey1, cfg[Object.keys(cfg)[0]].color)}
        {totRow(colLabel2, colKey2, cfg[Object.keys(cfg)[1]].color)}
        {totRow(colLabel3, colKey3, cfg[Object.keys(cfg)[2]].color)}

        {/* % rows */}
        <div style={{ height: 1, background: colors.border }} />
        {pctRow(`${colLabel2} %`, colKey2, cfg[Object.keys(cfg)[1]].color)}
        {pctRow(`${colLabel1} %`, colKey1, cfg[Object.keys(cfg)[0]].color)}
      </div>
    </div>
  );
};

// ── Excel export ──────────────────────────────────────────────────────────────
const exportToExcel = (data, monthLabel) => {
  const wb = XLSX.utils.book_new();
  const days = data.days;

  const buildSheet = (rows, dailyTotals, cfg, labelKey, col1, col2, col3, lbl1, lbl2, lbl3) => {
    const header = [labelKey, ...days.map(String), lbl1, lbl2, lbl3];
    const sheetRows = [header];

    rows.forEach(row => {
      sheetRows.push([
        row[labelKey],
        ...days.map(d => row.days[String(d)] || ''),
        row[col1], row[col2], row[col3],
      ]);
    });

    // Totals
    sheetRows.push([]);
    sheetRows.push([lbl1, ...days.map(d => (dailyTotals[String(d)] || {})[col1] || 0)]);
    sheetRows.push([lbl2, ...days.map(d => (dailyTotals[String(d)] || {})[col2] || 0)]);
    sheetRows.push([lbl3, ...days.map(d => (dailyTotals[String(d)] || {})[col3] || 0)]);

    return XLSX.utils.aoa_to_sheet(sheetRows);
  };

  const truckSheet = buildSheet(
    data.trucks, data.truck_daily_totals, TRUCK_CFG,
    'reg_no', 'working', 'breakdown', 'idle', 'Working', 'Breakdown', 'Idle'
  );
  const driverSheet = buildSheet(
    data.drivers, data.driver_daily_totals, DRIVER_CFG,
    'name', 'trips', 'unavailable', 'idle', 'On Trips', 'Unavailable', 'Idle'
  );

  XLSX.utils.book_append_sheet(wb, truckSheet,  'Truck Utilization');
  XLSX.utils.book_append_sheet(wb, driverSheet, 'Driver Utilization');
  XLSX.writeFile(wb, `utilization_${monthLabel}.xlsx`);
};

// ── Main component ────────────────────────────────────────────────────────────
const MonthlyUtilizationReport = () => {
  const navigate = useNavigate();
  const [selectedMonth, setSelectedMonth] = useState(dayjs());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [view, setView] = useState('trucks');

  const load = useCallback(async (m) => {
    setLoading(true);
    setError(null);
    try {
      const res = await getUtilizationReport(m.format('YYYY-MM'));
      setData(res.data);
    } catch {
      setError('Failed to load utilization data.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(selectedMonth); }, [selectedMonth, load]);

  const D = data;
  const TS = D?.truck_summary;
  const DS = D?.driver_summary;

  const truckGrid = useMemo(() => D ? (
    <UtilGrid
      rows={D.trucks}
      days={D.days}
      dailyTotals={D.truck_daily_totals}
      cfg={TRUCK_CFG}
      colKey1="working" colKey2="breakdown" colKey3="idle"
      colLabel1="Working" colLabel2="B/down" colLabel3="Idle"
      rowLabelKey="reg_no"
      selectedMonth={selectedMonth}
    />
  ) : null, [D, selectedMonth]);

  const driverGrid = useMemo(() => D ? (
    <UtilGrid
      rows={D.drivers}
      days={D.days}
      dailyTotals={D.driver_daily_totals}
      cfg={DRIVER_CFG}
      colKey1="trips" colKey2="unavailable" colKey3="idle"
      colLabel1="On Trips" colLabel2="Unavail" colLabel3="Idle"
      rowLabelKey="name"
      selectedMonth={selectedMonth}
    />
  ) : null, [D, selectedMonth]);

  const legend = (cfg) => (
    <Space size={12} wrap>
      {Object.values(cfg).map(c => (
        <Space key={c.label} size={4}>
          <div style={{
            width: 20, height: 14, borderRadius: 2,
            background: c.bg, border: `1px solid ${c.color}`,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <Text style={{ color: c.color, fontSize: 9, fontWeight: 700, fontFamily: 'monospace' }}>{c.label}</Text>
          </div>
          <Text style={{ color: colors.textSecondary, fontSize: 11 }}>= {c.title}</Text>
        </Space>
      ))}
    </Space>
  );

  return (
    <div style={{ maxWidth: 1400, margin: '0 auto' }}>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Space>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/reports')}
            style={{ color: colors.textSecondary, padding: 0 }} />
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>
            Monthly Utilization Report
          </Title>
        </Space>
        <Space>
          <Button onClick={() => setSelectedMonth(m => m.subtract(1, 'month'))} style={{ borderColor: colors.border, color: colors.textSecondary }}>← Prev</Button>
          <DatePicker
            picker="month"
            value={selectedMonth}
            onChange={m => m && setSelectedMonth(m)}
            format="MMM YYYY"
            allowClear={false}
            disabledDate={d => d && d.isAfter(dayjs(), 'month')}
            style={{ borderColor: colors.border }}
          />
          <Button onClick={() => setSelectedMonth(m => { const next = m.add(1, 'month'); return next.isAfter(dayjs(), 'month') ? m : next; })} style={{ borderColor: colors.border, color: colors.textSecondary }}>Next →</Button>
          <Button icon={<ReloadOutlined />} onClick={() => load(selectedMonth)} loading={loading} />
          {D && (
            <Button
              icon={<DownloadOutlined />}
              type="primary"
              onClick={() => exportToExcel(D, selectedMonth.format('YYYY-MM'))}
            >
              Export Excel
            </Button>
          )}
        </Space>
      </Row>

      <Spin spinning={loading}>
        {error && <Text style={{ color: colors.error }}>{error}</Text>}

        {D && TS && DS && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>

            {/* ── KPI Cards ──────────────────────────────────────────────── */}
            <Row gutter={[12, 12]}>
              {/* Truck KPIs */}
              <Col xs={24} md={12}>
                <Card
                  style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
                  styles={{ body: { padding: '14px 16px' } }}
                >
                  <Space align="center" style={{ marginBottom: 12 }}>
                    <CarOutlined style={{ color: colors.primary }} />
                    <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                      Fleet Utilization — {selectedMonth.format('MMM YYYY')}
                    </Text>
                  </Space>
                  <div style={{ display: 'flex', gap: 10 }}>
                    <KpiPill label="Working"   pct={TS.working_pct}   count={TS.total_working}   color={TRUCK_CFG.W.color} />
                    <KpiPill label="Breakdown" pct={TS.breakdown_pct} count={TS.total_breakdown} color={TRUCK_CFG.B.color} />
                    <KpiPill label="Stand-by"  pct={TS.idle_pct}      count={TS.total_idle}      color={TRUCK_CFG.S.color} />
                  </div>
                </Card>
              </Col>

              {/* Driver KPIs */}
              <Col xs={24} md={12}>
                <Card
                  style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
                  styles={{ body: { padding: '14px 16px' } }}
                >
                  <Space align="center" style={{ marginBottom: 12 }}>
                    <TeamOutlined style={{ color: colors.info }} />
                    <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                      Driver Utilization — {selectedMonth.format('MMM YYYY')}
                    </Text>
                  </Space>
                  <div style={{ display: 'flex', gap: 10 }}>
                    <KpiPill label="On Trips"    pct={DS.trips_pct}       count={DS.total_trips}       color={DRIVER_CFG.T.color} />
                    <KpiPill label="Unavailable" pct={DS.unavailable_pct} count={DS.total_unavailable} color={DRIVER_CFG.U.color} />
                    <KpiPill label="Idle"        pct={DS.idle_pct}        count={DS.total_idle}        color={DRIVER_CFG.I.color} />
                  </div>
                </Card>
              </Col>
            </Row>

            {/* ── Charts ─────────────────────────────────────────────────── */}
            <Row gutter={[12, 12]}>
              <Col xs={24} md={12}>
                <Card
                  style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
                  styles={{ body: { padding: '14px 16px' } }}
                >
                  <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', display: 'block', marginBottom: 10 }}>
                    Daily Fleet Breakdown — W / B / S
                  </Text>
                  <StackedChart
                    days={D.days}
                    dailyTotals={D.truck_daily_totals}
                    cfg={TRUCK_CFG}
                    keys={['working', 'breakdown', 'idle']}
                  />
                  <div style={{ display: 'flex', gap: 12, marginTop: 8 }}>
                    {Object.values(TRUCK_CFG).map(c => (
                      <Space key={c.label} size={4}>
                        <div style={{ width: 10, height: 10, borderRadius: 2, background: c.color }} />
                        <Text style={{ color: colors.textSecondary, fontSize: 10 }}>{c.title}</Text>
                      </Space>
                    ))}
                  </div>
                </Card>
              </Col>
              <Col xs={24} md={12}>
                <Card
                  style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
                  styles={{ body: { padding: '14px 16px' } }}
                >
                  <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', display: 'block', marginBottom: 10 }}>
                    Daily Driver Breakdown — T / U / I
                  </Text>
                  <StackedChart
                    days={D.days}
                    dailyTotals={D.driver_daily_totals}
                    cfg={DRIVER_CFG}
                    keys={['trips', 'unavailable', 'idle']}
                  />
                  <div style={{ display: 'flex', gap: 12, marginTop: 8 }}>
                    {Object.values(DRIVER_CFG).map(c => (
                      <Space key={c.label} size={4}>
                        <div style={{ width: 10, height: 10, borderRadius: 2, background: c.color }} />
                        <Text style={{ color: colors.textSecondary, fontSize: 10 }}>{c.title}</Text>
                      </Space>
                    ))}
                  </div>
                </Card>
              </Col>
            </Row>

            {/* ── Grid section with segmented toggle ─────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: '14px 16px' } }}
            >
              <Row justify="space-between" align="middle" style={{ marginBottom: 12 }}>
                <Segmented
                  value={view}
                  onChange={setView}
                  options={[
                    { label: <Space><CarOutlined />Fleet Grid</Space>, value: 'trucks' },
                    { label: <Space><TeamOutlined />Driver Grid</Space>, value: 'drivers' },
                  ]}
                />
                {legend(view === 'trucks' ? TRUCK_CFG : DRIVER_CFG)}
              </Row>

              {view === 'trucks' ? truckGrid : driverGrid}

              <Text style={{ color: colors.textSecondary, fontSize: 10, display: 'block', marginTop: 8 }}>
                {view === 'trucks'
                  ? 'W = Working (on trip)  ·  B = Breakdown (in maintenance)  ·  S = Stand-by (idle)'
                  : 'T = On Trips  ·  U = Unavailable (incl. annual leave, sick, absent, etc.)  ·  I = Idle'}
              </Text>
            </Card>

          </Space>
        )}

        {!loading && !D && !error && (
          <Text style={{ color: colors.textSecondary }}>Select a month to load the report.</Text>
        )}
      </Spin>
    </div>
  );
};

export default MonthlyUtilizationReport;
