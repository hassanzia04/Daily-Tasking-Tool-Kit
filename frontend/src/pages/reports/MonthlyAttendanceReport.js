import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Row, Col, Card, DatePicker, Typography, Space, Button, Spin,
} from 'antd';
import {
  ArrowLeftOutlined, ReloadOutlined, DownloadOutlined, TeamOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import * as XLSX from 'xlsx';
import { useNavigate } from 'react-router-dom';
import { getMonthlyAttendanceReport } from '../../api/operations';
import { colors } from '../../theme';

const { Text, Title } = Typography;

// ── Status config ─────────────────────────────────────────────────────────────
const STATUS_CFG = {
  T: { label: 'T', title: 'On Trip',       bg: '#0f2a3a', color: '#38bdf8' },
  I: { label: 'I', title: 'Idle',          bg: '#1e1e1e', color: '#6b7280' },
  L: { label: 'L', title: 'Annual Leave',  bg: '#2a1f3a', color: '#a78bfa' },
  A: { label: 'A', title: 'Absent',        bg: '#3a0f0f', color: '#f87171' },
  S: { label: 'S', title: 'Sick Leave',    bg: '#3a200f', color: '#fb923c' },
  U: { label: 'U', title: 'Unfit',         bg: '#2a0f0f', color: '#ef4444' },
  N: { label: 'N', title: 'Night Duty',    bg: '#0f1a3a', color: '#818cf8' },
  C: { label: 'C', title: 'Shift Change',  bg: '#1a0f3a', color: '#c084fc' },
  R: { label: 'R', title: 'Training',      bg: '#0f2a2a', color: '#2dd4bf' },
  O: { label: 'O', title: 'Other',         bg: '#1e1e1e', color: '#9ca3af' },
};

// raw status key → STATUS_CFG code
const RAW_TO_CODE = {
  on_trip: 'T', idle: 'I', annual_leave: 'L', absent: 'A',
  sick_leave: 'S', unfit: 'U', night_duty: 'N', shift_change: 'C',
  training: 'R', other: 'O', resigned: 'O', terminated: 'O',
};

// ── KPI card ──────────────────────────────────────────────────────────────────
const KpiCard = ({ label, value, sub, color, pct }) => (
  <Card
    style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, height: '100%' }}
    styles={{ body: { padding: '14px 12px', textAlign: 'center' } }}
  >
    <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.07em', display: 'block', marginBottom: 6 }}>
      {label}
    </Text>
    <Text style={{ color: color || colors.primary, fontSize: 26, fontWeight: 800, display: 'block', lineHeight: 1.1 }}>
      {value}
    </Text>
    {sub && (
      <Text style={{ color: colors.textSecondary, fontSize: 11, display: 'block', marginTop: 2 }}>{sub}</Text>
    )}
    {pct !== undefined && (
      <div style={{ margin: '6px auto 0', width: '80%', background: colors.bgBase, borderRadius: 3, height: 5, overflow: 'hidden' }}>
        <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: 3, transition: 'width 0.4s' }} />
      </div>
    )}
  </Card>
);

// ── Stacked daily bar chart ───────────────────────────────────────────────────
const DailyChart = ({ days, dailyTotals }) => {
  const STACK_KEYS = ['on_trip', 'idle', 'annual_leave', 'absent', 'sick_leave', 'other'];
  const STACK_COLORS = [
    STATUS_CFG.T.color, STATUS_CFG.I.color, STATUS_CFG.L.color,
    STATUS_CFG.A.color, STATUS_CFG.S.color, STATUS_CFG.O.color,
  ];

  const maxTotal = Math.max(...days.map(d => {
    const t = dailyTotals[String(d)] || {};
    return Object.values(t).reduce((a, b) => a + b, 0);
  }), 1);

  return (
    <div style={{ overflowX: 'auto' }}>
      <div style={{ display: 'flex', alignItems: 'flex-end', gap: 2, height: 90, minWidth: days.length * 22 }}>
        {days.map(d => {
          const dt = dailyTotals[String(d)] || {};
          const total = Object.values(dt).reduce((a, b) => a + b, 0);
          // compute other = sum of keys not in first 5
          const knownSum = (dt.on_trip || 0) + (dt.idle || 0) + (dt.annual_leave || 0) + (dt.absent || 0) + (dt.sick_leave || 0);
          const otherVal = Math.max(0, total - knownSum);
          const vals = [dt.on_trip || 0, dt.idle || 0, dt.annual_leave || 0, dt.absent || 0, dt.sick_leave || 0, otherVal];

          return (
            <div key={d} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', minWidth: 18 }}>
              <div style={{ display: 'flex', flexDirection: 'column-reverse', width: '100%', height: 72, gap: 1 }}>
                {vals.map((v, i) => (
                  <div key={i} style={{
                    width: '100%',
                    height: `${total ? (v / maxTotal) * 100 : 0}%`,
                    background: STACK_COLORS[i],
                    opacity: 0.85,
                    borderRadius: i === 0 ? '2px 2px 0 0' : 0,
                    transition: 'height 0.3s',
                  }} />
                ))}
              </div>
              <Text style={{ color: colors.textSecondary, fontSize: 9, marginTop: 2 }}>{d}</Text>
            </div>
          );
        })}
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 8 }}>
        {STACK_KEYS.map((k, i) => (
          <Space key={k} size={4}>
            <div style={{ width: 10, height: 10, borderRadius: 2, background: STACK_COLORS[i] }} />
            <Text style={{ color: colors.textSecondary, fontSize: 10 }}>
              {k === 'other' ? 'Other' : RAW_TO_CODE[k] ? STATUS_CFG[RAW_TO_CODE[k]]?.title : k}
            </Text>
          </Space>
        ))}
      </div>
    </div>
  );
};

// ── Attendance grid ───────────────────────────────────────────────────────────
const AttendanceGrid = ({ rows, days }) => {
  const CELL_W  = 28;
  const ROW_H   = 22;
  const LABEL_W = 160;
  const SUM_W   = 52;

  const SUM_COLS = [
    { key: 'on_trip',      code: 'T', color: STATUS_CFG.T.color },
    { key: 'idle',         code: 'I', color: STATUS_CFG.I.color },
    { key: 'annual_leave', code: 'L', color: STATUS_CFG.L.color },
    { key: 'absent',       code: 'A', color: STATUS_CFG.A.color },
    { key: 'sick_leave',   code: 'S', color: STATUS_CFG.S.color },
    { key: 'other',        code: 'O', color: STATUS_CFG.O.color },
  ];

  return (
    <div style={{ overflowX: 'auto', border: `1px solid ${colors.border}`, borderRadius: 6 }}>
      <div style={{ minWidth: LABEL_W + days.length * CELL_W + SUM_W * SUM_COLS.length }}>

        {/* Header */}
        <div style={{ display: 'flex', position: 'sticky', top: 0, zIndex: 10 }}>
          <div style={{
            position: 'sticky', left: 0, zIndex: 11,
            width: LABEL_W, minWidth: LABEL_W, height: ROW_H + 2,
            background: colors.bgElevated, borderRight: `1px solid ${colors.border}`,
            borderBottom: `1px solid ${colors.border}`,
            display: 'flex', alignItems: 'center', paddingLeft: 8,
          }}>
            <Text style={{ color: colors.textSecondary, fontSize: 10, fontWeight: 600 }}>Driver</Text>
          </div>
          {days.map(d => (
            <div key={d} style={{
              width: CELL_W, minWidth: CELL_W, height: ROW_H + 2,
              background: colors.bgElevated,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              borderRight: `1px solid ${colors.border}`, borderBottom: `1px solid ${colors.border}`,
              color: colors.textSecondary, fontSize: 10, fontWeight: 600, fontFamily: 'monospace',
            }}>{d}</div>
          ))}
          {SUM_COLS.map(c => (
            <div key={c.key} style={{
              width: SUM_W, minWidth: SUM_W, height: ROW_H + 2,
              background: colors.bgElevated,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              borderLeft: `1px solid ${colors.border}`, borderBottom: `1px solid ${colors.border}`,
              color: c.color, fontSize: 10, fontWeight: 700,
            }}>{c.code}</div>
          ))}
        </div>

        {/* Data rows */}
        {rows.map((row, ri) => {
          const otherCount = Object.entries(row.counts || {})
            .filter(([k]) => !['on_trip','idle','annual_leave','absent','sick_leave'].includes(k))
            .reduce((a, [, v]) => a + v, 0);

          return (
            <div key={ri} style={{ display: 'flex', alignItems: 'center', borderBottom: `1px solid ${colors.border}` }}>
              <div style={{
                position: 'sticky', left: 0, zIndex: 2,
                width: LABEL_W, minWidth: LABEL_W, height: ROW_H,
                background: ri % 2 === 0 ? colors.bgContainer : colors.bgBase,
                borderRight: `1px solid ${colors.border}`,
                display: 'flex', alignItems: 'center', paddingLeft: 8,
                overflow: 'hidden',
              }}>
                <Text style={{ color: colors.textPrimary, fontSize: 11, fontWeight: 600, whiteSpace: 'nowrap' }}>
                  {row.name}
                </Text>
              </div>

              {days.map(d => {
                const raw = row.days[String(d)];
                const isFuture = raw === '' || raw === undefined;
                const code = isFuture ? '' : (raw || 'I');
                const cfg = STATUS_CFG[code] || STATUS_CFG.O;
                return (
                  <div key={d} style={{
                    width: CELL_W, minWidth: CELL_W, height: ROW_H,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    background: isFuture ? 'transparent' : cfg.bg,
                    color: isFuture ? 'transparent' : cfg.color,
                    fontSize: 10, fontWeight: 700, fontFamily: 'monospace',
                    borderRight: `1px solid rgba(255,255,255,0.04)`,
                  }}>
                    {code}
                  </div>
                );
              })}

              {SUM_COLS.map(c => {
                const val = c.key === 'other' ? otherCount : (row.counts?.[c.key] || 0);
                return (
                  <div key={c.key} style={{
                    width: SUM_W, minWidth: SUM_W, height: ROW_H,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    background: colors.bgElevated,
                    color: val > 0 ? c.color : colors.textSecondary,
                    fontSize: 11, fontWeight: 700, fontFamily: 'monospace',
                    borderLeft: `1px solid ${colors.border}`,
                  }}>
                    {val || '—'}
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ── Excel export ──────────────────────────────────────────────────────────────
const exportToExcel = (data, monthLabel) => {
  const wb = XLSX.utils.book_new();
  const { days, drivers, summary, monthly_totals } = data;

  // Sheet 1: Grid
  const header = ['Driver', ...days.map(String), 'T (Trip)', 'I (Idle)', 'L (Leave)', 'A (Absent)', 'S (Sick)', 'O (Other)'];
  const gridRows = [header, ...drivers.map(row => {
    const other = Object.entries(row.counts || {})
      .filter(([k]) => !['on_trip','idle','annual_leave','absent','sick_leave'].includes(k))
      .reduce((a, [, v]) => a + v, 0);
    return [
      row.name,
      ...days.map(d => { const v = row.days[String(d)]; return (v === '' || v === undefined) ? '' : (v || 'I'); }),
      row.counts?.on_trip || 0,
      row.counts?.idle || 0,
      row.counts?.annual_leave || 0,
      row.counts?.absent || 0,
      row.counts?.sick_leave || 0,
      other,
    ];
  })];
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(gridRows), 'Attendance Grid');

  // Sheet 2: Summary
  const sumRows = [
    ['Metric', 'Value'],
    ['Month', monthLabel],
    ['Total Drivers', summary.total_drivers],
    ['Active Drivers', summary.active_drivers],
    ['On Annual Leave (status)', summary.on_leave_drivers],
    ['Avg On-Trip / Day', summary.avg_on_trip],
    ['Avg Idle / Day', summary.avg_idle],
    ['Avg Annual Leave / Day', summary.avg_leave],
    ['Total On-Trip Days', summary.on_trip_days],
    ['Total Idle Days', summary.idle_days],
    ['Total Annual Leave Days', summary.leave_days],
    ['Total Absent Days', summary.absent_days],
    ['Total Sick Leave Days', summary.sick_days],
    ['Total Other Days', summary.other_days],
    [],
    ['Status', 'Days', '% of Total'],
    ...Object.entries(monthly_totals || {}).map(([k, v]) => [
      k, v, `${((v / (Object.values(monthly_totals).reduce((a, b) => a + b, 0) || 1)) * 100).toFixed(1)}%`,
    ]),
  ];
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(sumRows), 'Summary');

  XLSX.writeFile(wb, `attendance_monthly_${monthLabel}.xlsx`);
};

// ── Main component ────────────────────────────────────────────────────────────
const MonthlyAttendanceReport = () => {
  const navigate = useNavigate();
  const [selectedMonth, setSelectedMonth] = useState(dayjs());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async (m) => {
    setLoading(true);
    setError(null);
    try {
      const res = await getMonthlyAttendanceReport(m.format('YYYY-MM'));
      setData(res.data);
    } catch {
      setError('Failed to load attendance data.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(selectedMonth); }, [selectedMonth, load]);

  const D = data;
  const S = D?.summary;

  const grid = useMemo(() => D ? (
    <AttendanceGrid rows={D.drivers} days={D.days} />
  ) : null, [D]);

  return (
    <div style={{ maxWidth: 1400, margin: '0 auto' }}>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Space>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/reports')}
            style={{ color: colors.textSecondary, padding: 0 }} />
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>
            Monthly Driver Attendance Report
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

        {D && S && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>

            {/* ── Row 1: Headcount cards ──────────────────────────────────── */}
            <Row gutter={[10, 10]}>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Total Drivers"
                  value={S.total_drivers}
                  sub={`${S.active_drivers} active · ${S.on_leave_drivers} on leave`}
                  color={colors.primary}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Avg On Trip / Day"
                  value={S.avg_on_trip}
                  sub={`${S.on_trip_pct}% of driver-days`}
                  color={STATUS_CFG.T.color}
                  pct={S.on_trip_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Avg Idle / Day"
                  value={S.avg_idle}
                  sub={`${S.idle_pct}% of driver-days`}
                  color={STATUS_CFG.I.color}
                  pct={S.idle_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Avg Annual Leave / Day"
                  value={S.avg_leave}
                  sub={`${S.leave_pct}% · ${S.leave_days} total days`}
                  color={STATUS_CFG.L.color}
                  pct={S.leave_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Total Absent Days"
                  value={S.absent_days}
                  sub={`${S.absent_pct}% of driver-days`}
                  color={STATUS_CFG.A.color}
                  pct={S.absent_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Total Sick Leave Days"
                  value={S.sick_days}
                  sub={`${S.sick_pct}% of driver-days`}
                  color={STATUS_CFG.S.color}
                  pct={S.sick_pct}
                />
              </Col>
            </Row>

            {/* ── Row 2: Other unavailability breakdown ───────────────────── */}
            {S.other_days > 0 && (
              <Row gutter={[10, 10]}>
                {['unfit', 'night_duty', 'shift_change', 'training'].map(k => {
                  const v = D.monthly_totals?.[k] || 0;
                  if (!v) return null;
                  const code = RAW_TO_CODE[k];
                  const cfg = STATUS_CFG[code] || STATUS_CFG.O;
                  const totalDays = Object.values(D.monthly_totals || {}).reduce((a, b) => a + b, 0) || 1;
                  return (
                    <Col key={k} xs={12} sm={6} md={3}>
                      <KpiCard
                        label={cfg.title}
                        value={v}
                        sub={`${((v / totalDays) * 100).toFixed(1)}%`}
                        color={cfg.color}
                        pct={(v / totalDays) * 100}
                      />
                    </Col>
                  );
                })}
              </Row>
            )}

            {/* ── Daily chart ─────────────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: '14px 16px' } }}
            >
              <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', display: 'block', marginBottom: 10 }}>
                Daily Driver Status Breakdown — {selectedMonth.format('MMMM YYYY')}
              </Text>
              <DailyChart days={D.days} dailyTotals={D.daily_totals} />
            </Card>

            {/* ── Status legend ────────────────────────────────────────────── */}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {Object.entries(STATUS_CFG).map(([code, cfg]) => (
                <Space key={code} size={4} style={{
                  background: cfg.bg, border: `1px solid ${cfg.color}33`,
                  borderRadius: 4, padding: '2px 8px',
                }}>
                  <Text style={{ color: cfg.color, fontSize: 11, fontWeight: 700, fontFamily: 'monospace' }}>{code}</Text>
                  <Text style={{ color: colors.textSecondary, fontSize: 11 }}>= {cfg.title}</Text>
                </Space>
              ))}
            </div>

            {/* ── Attendance grid ──────────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: '14px 16px' } }}
            >
              <Space align="center" style={{ marginBottom: 12 }}>
                <TeamOutlined style={{ color: colors.primary }} />
                <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  Driver Attendance Grid — {selectedMonth.format('MMM YYYY')}
                </Text>
                <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
                  ({D.drivers.length} drivers · {D.days.length} days)
                </Text>
              </Space>
              {grid}
              <Text style={{ color: colors.textSecondary, fontSize: 10, display: 'block', marginTop: 8 }}>
                Summary columns: T = On Trip · I = Idle · L = Annual Leave · A = Absent · S = Sick Leave · O = Other (Unfit, Night Duty, Shift Change, Training, etc.)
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

export default MonthlyAttendanceReport;
