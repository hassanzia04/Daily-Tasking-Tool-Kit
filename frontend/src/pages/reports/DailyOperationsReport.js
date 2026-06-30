import React, { useState, useEffect, useCallback } from 'react';
import {
  Row, Col, Card, DatePicker, Table, Tag, Typography,
  Space, Button, Spin, Collapse, Popconfirm, message,
} from 'antd';
import {
  ArrowLeftOutlined, ReloadOutlined, CarOutlined, DownloadOutlined,
  TeamOutlined, DollarOutlined, InfoCircleOutlined, SendOutlined,
  CheckCircleFilled, ExclamationCircleFilled, CloseCircleFilled,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import * as XLSX from 'xlsx';
import { useNavigate } from 'react-router-dom';
import { getDailyReport, getAISummary, sendDailyReportEmail } from '../../api/operations';
import { colors } from '../../theme';

const { Text, Title } = Typography;

const fmt = (n, dec = 0) =>
  n == null ? '—' : Number(n).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });

const fmtOMR = (n) => n == null ? '—' : `OMR ${fmt(n, 3)}`;

// ── Stat cell ─────────────────────────────────────────────────────────────
const StatBox = ({ label, value, color, small }) => (
  <div style={{ textAlign: 'center', padding: small ? '8px 4px' : '12px 8px' }}>
    <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.07em', display: 'block', marginBottom: 4 }}>
      {label}
    </Text>
    <Text style={{ color: color || colors.textPrimary, fontSize: small ? 20 : 28, fontWeight: 700, display: 'block', lineHeight: 1.1 }}>
      {value ?? '—'}
    </Text>
  </div>
);

// ── Trend badge ────────────────────────────────────────────────────────────
const TrendBadge = ({ pct }) => {
  if (pct === null || pct === undefined) return null;
  const up = pct >= 0;
  return (
    <Text style={{ fontSize: 11, fontWeight: 700, color: up ? colors.success : colors.error, display: 'block', marginTop: 4 }}>
      {up ? '↑' : '↓'} {Math.abs(pct).toFixed(1)}% vs daily avg
    </Text>
  );
};

// ── Health row ─────────────────────────────────────────────────────────────
const HEALTH_COLOR = { good: colors.success, warn: colors.amber, bad: colors.error };
const HEALTH_LABEL = { good: 'Healthy', warn: 'Caution', bad: 'Alert' };
const HEALTH_ICON = {
  good: <CheckCircleFilled style={{ color: colors.success, fontSize: 16 }} />,
  warn: <ExclamationCircleFilled style={{ color: colors.amber, fontSize: 16 }} />,
  bad:  <CloseCircleFilled style={{ color: colors.error, fontSize: 16 }} />,
};

const HealthRow = ({ label, status, detail, last }) => (
  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '11px 0', borderBottom: last ? 'none' : `1px solid ${colors.border}` }}>
    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
      {HEALTH_ICON[status]}
      <div>
        <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 13, display: 'block' }}>{label}</Text>
        <Text style={{ color: colors.textSecondary, fontSize: 11 }}>{detail}</Text>
      </div>
    </div>
    <Text style={{ color: HEALTH_COLOR[status], fontWeight: 700, fontSize: 12 }}>{HEALTH_LABEL[status]}</Text>
  </div>
);

// ── Section card ───────────────────────────────────────────────────────────
const SectionCard = ({ title, icon, children, style }) => (
  <Card
    style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, ...style }}
    styles={{ body: { padding: 0 } }}
  >
    {title && (
      <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}`, display: 'flex', alignItems: 'center', gap: 8 }}>
        {icon && React.cloneElement(icon, { style: { color: colors.primary, fontSize: 13 } })}
        <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          {title}
        </Text>
      </div>
    )}
    <div style={{ padding: '12px 16px' }}>{children}</div>
  </Card>
);

const tableStyle = { background: colors.bgContainer, borderRadius: 6, overflow: 'hidden' };
const colStyle  = { color: colors.textSecondary, fontSize: 11 };
const numStyle  = { color: colors.textPrimary, fontWeight: 600, fontFamily: 'monospace' };
const pctColor  = (p) => p > 50 ? colors.error : p > 25 ? colors.amber : colors.success;

// ── Main component ─────────────────────────────────────────────────────────
const DailyOperationsReport = () => {
  const navigate = useNavigate();
  const [selectedDate, setSelectedDate] = useState(dayjs());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [sendingEmail, setSendingEmail] = useState(false);

  const load = useCallback(async (d) => {
    setLoading(true); setError(null); setSummary(null);
    try {
      const res = await getDailyReport(d.format('YYYY-MM-DD'));
      setData(res.data);
    } catch {
      setError('Failed to load report data.');
    } finally {
      setLoading(false);
    }
  }, []);

  const generateSummary = async () => {
    if (!data) return;
    setSummaryLoading(true); setSummary(null);
    try {
      const res = await getAISummary('daily', data);
      setSummary(res.data.summary);
    } catch (err) {
      setSummary(`Error: ${err?.response?.data?.error || err?.message || 'Request failed.'}`);
    } finally {
      setSummaryLoading(false);
    }
  };

  const handleSendNow = async () => {
    setSendingEmail(true);
    try {
      const res = await sendDailyReportEmail(selectedDate.format('YYYY-MM-DD'));
      message.success(res.data.detail || 'Report sent.');
    } catch (err) {
      message.error(err.response?.data?.error || 'Failed to send report.');
    } finally {
      setSendingEmail(false);
    }
  };

  useEffect(() => { load(selectedDate); }, [selectedDate, load]);

  const D = data;

  // ── Derived metrics ───────────────────────────────────────────────────────
  const daysElapsed      = selectedDate.date();
  const daysInMonth      = selectedDate.daysInMonth();
  const mtdTotalRevenue  = D ? (D.mtd.amls_revenue || 0) + (D.mtd.subcon_revenue || 0) : 0;
  const mtdTotalTrips    = D ? (D.mtd.amls_trips || 0) + (D.mtd.subcon_trips || 0) : 0;
  const avgRevPerDay     = daysElapsed > 1 ? mtdTotalRevenue / daysElapsed : null;
  const avgTripsPerDay   = daysElapsed > 1 ? mtdTotalTrips / daysElapsed : null;
  const todayRevenue     = D ? (D.trips.amls_revenue || 0) + (D.trips.subcon_revenue || 0) : 0;
  const todayTrips       = D ? (D.trips.amls_on_trip || 0) + (D.trips.subcon_on_trip || 0) : 0;
  const revTrend         = avgRevPerDay ? ((todayRevenue - avgRevPerDay) / avgRevPerDay * 100) : null;
  const tripTrend        = avgTripsPerDay ? ((todayTrips - avgTripsPerDay) / avgTripsPerDay * 100) : null;
  const projectedRevenue = avgRevPerDay ? avgRevPerDay * daysInMonth : null;

  const fleetOnTrip    = D ? D.fleet.total_trucks - D.fleet.idle_trucks - D.fleet.vor_trucks : 0;
  const fleetUtilPct   = D && D.fleet.total_trucks > 0 ? Math.round(fleetOnTrip / D.fleet.total_trucks * 100) : 0;
  const driverOnTripPct = D && D.drivers.total_active > 0 ? Math.round(D.drivers.on_trip / D.drivers.total_active * 100) : 0;

  const idlePct      = D && D.fleet.total_trucks > 0 ? D.fleet.idle_trucks / D.fleet.total_trucks * 100 : 0;
  const unavailPct   = D && D.drivers.total_active > 0 ? D.drivers.unavailable / D.drivers.total_active * 100 : 0;
  const fleetHealth  = idlePct < 20 ? 'good' : idlePct < 40 ? 'warn' : 'bad';
  const driverHealth = unavailPct < 10 ? 'good' : unavailPct < 25 ? 'warn' : 'bad';
  const revHealth    = revTrend === null ? 'good' : revTrend >= -10 ? 'good' : revTrend >= -30 ? 'warn' : 'bad';

  // ── Table columns ──────────────────────────────────────────────────────────
  const truckCols = [
    { title: '#', key: 'idx', width: 36, render: (_, __, i) => <Text style={colStyle}>{i + 1}</Text> },
    { title: 'Make', dataIndex: 'make', key: 'make', render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 12 }}>{t}</Text> },
    { title: 'Total', dataIndex: 'total', key: 'total', width: 60, align: 'center', render: v => <Text style={numStyle}>{v}</Text> },
    { title: 'On Trip', dataIndex: 'on_trip', key: 'on_trip', width: 65, align: 'center', render: v => <Text style={{ ...numStyle, color: colors.info }}>{v}</Text> },
    { title: 'Idle', dataIndex: 'idle', key: 'idle', width: 55, align: 'center', render: v => <Text style={{ ...numStyle, color: v > 0 ? colors.amber : colors.success }}>{v}</Text> },
    { title: 'VOR', dataIndex: 'vor', key: 'vor', width: 50, align: 'center', render: v => <Text style={{ ...numStyle, color: v > 0 ? colors.error : colors.textSecondary }}>{v}</Text> },
    { title: '%Idle', dataIndex: 'pct_idle', key: 'pct_idle', width: 60, align: 'center', render: v => <Text style={{ fontSize: 11, fontWeight: 700, color: pctColor(v) }}>{v}%</Text> },
  ];

  const truckTotal = D ? {
    make: 'Total', key: 'total_row',
    total: D.fleet.total_trucks,
    on_trip: D.truck_breakdown.reduce((a, r) => a + r.on_trip, 0),
    idle: D.fleet.idle_trucks, vor: D.fleet.vor_trucks,
    pct_idle: D.fleet.total_trucks ? Math.round(D.fleet.idle_trucks / D.fleet.total_trucks * 100) : 0,
  } : null;

  const trailerCols = [
    { title: '#', key: 'idx', width: 36, render: (_, __, i) => <Text style={colStyle}>{i + 1}</Text> },
    { title: 'Sub Type', dataIndex: 'sub_type', key: 'sub_type', render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 12 }}>{t}</Text> },
    { title: 'Total', dataIndex: 'total', key: 'total', width: 60, align: 'center', render: v => <Text style={numStyle}>{v}</Text> },
    { title: 'On Trip', dataIndex: 'on_trip', key: 'on_trip', width: 65, align: 'center', render: v => <Text style={{ ...numStyle, color: colors.info }}>{v}</Text> },
    { title: 'Idle', dataIndex: 'idle', key: 'idle', width: 55, align: 'center', render: v => <Text style={{ ...numStyle, color: v > 0 ? colors.amber : colors.success }}>{v}</Text> },
    { title: 'VOR', dataIndex: 'vor', key: 'vor', width: 50, align: 'center', render: v => <Text style={{ ...numStyle, color: v > 0 ? colors.error : colors.textSecondary }}>{v}</Text> },
    { title: '%Idle', dataIndex: 'pct_idle', key: 'pct_idle', width: 60, align: 'center', render: v => <Text style={{ fontSize: 11, fontWeight: 700, color: pctColor(v) }}>{v}%</Text> },
  ];

  const custCols = [
    { title: '#', key: 'idx', width: 36, render: (_, __, i) => <Text style={colStyle}>{i + 1}</Text> },
    { title: 'Customer', dataIndex: 'customer', key: 'customer', render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 12 }}>{t}</Text> },
    { title: 'AMLS Loaded', dataIndex: 'amls_loaded', key: 'al', width: 100, align: 'center', render: v => <Text style={numStyle}>{v}</Text> },
    { title: 'AMLS Delivered', dataIndex: 'amls_delivered', key: 'ad', width: 110, align: 'center', render: v => <Text style={{ ...numStyle, color: colors.success }}>{v}</Text> },
    { title: 'Subcon Loaded', dataIndex: 'subcon_loaded', key: 'sl', width: 100, align: 'center', render: v => <Text style={numStyle}>{v}</Text> },
    { title: 'Subcon Delivered', dataIndex: 'subcon_delivered', key: 'sd', width: 115, align: 'center', render: v => <Text style={{ ...numStyle, color: colors.success }}>{v}</Text> },
  ];

  const subconDailyCols = [
    { title: '#', key: 'idx', width: 36, render: (_, __, i) => <Text style={colStyle}>{i + 1}</Text> },
    { title: 'Subcontractor', dataIndex: 'name', key: 'name', render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 12 }}>{t}</Text> },
    { title: 'Loaded', dataIndex: 'loaded', key: 'loaded', width: 80, align: 'center', render: v => <Text style={numStyle}>{v}</Text> },
    { title: 'Delivered', dataIndex: 'delivered', key: 'delivered', width: 90, align: 'center', render: v => <Text style={{ ...numStyle, color: colors.success }}>{v}</Text> },
    { title: 'Revenue (OMR)', dataIndex: 'revenue', key: 'revenue', align: 'right', render: v => <Text style={{ ...numStyle, color: colors.success }}>{fmt(v, 3)}</Text> },
  ];

  const unavailableItems = D?.drivers?.unavailable_breakdown?.length
    ? [{
        key: '1',
        label: <Text style={{ color: colors.amber, fontWeight: 600, fontSize: 12 }}>{D.drivers.unavailable} Unavailable Drivers — click to expand</Text>,
        children: (
          <Table
            dataSource={D.drivers.unavailable_breakdown} rowKey={(r, i) => i}
            size="small" pagination={false} style={tableStyle}
            columns={[
              { title: 'Driver', dataIndex: 'driver', key: 'driver', render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 12 }}>{t}</Text> },
              { title: 'Status', dataIndex: 'status', key: 'status', width: 140, render: t => <Tag color="orange">{t}</Tag> },
              { title: 'Remarks', dataIndex: 'remarks', key: 'remarks', render: t => <Text style={{ color: colors.textSecondary, fontSize: 11 }}>{t || '—'}</Text> },
            ]}
          />
        ),
      }]
    : null;

  // ── Multi-segment donut (CSS conic-gradient) ──────────────────────────────
const DonutChart = ({ segments, size = 108 }) => {
  const total = segments.reduce((s, g) => s + (g.value || 0), 0) || 1;
  const onTripPct = Math.round((segments[0]?.value || 0) / total * 100);
  let cum = 0;
  const stops = segments.map(g => {
    const start = (cum / total) * 360;
    cum += g.value || 0;
    const end = (cum / total) * 360;
    return `${g.color} ${start}deg ${end}deg`;
  }).join(', ');
  const hole = size * 0.62;
  return (
    <div style={{ position: 'relative', width: size, height: size, flexShrink: 0 }}>
      <div style={{ width: size, height: size, borderRadius: '50%', background: `conic-gradient(${stops})` }} />
      <div style={{
        position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%, -50%)',
        width: hole, height: hole, borderRadius: '50%', background: colors.bgContainer,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        <Text style={{ color: colors.textPrimary, fontSize: Math.round(size * 0.155), fontWeight: 800 }}>{onTripPct}%</Text>
      </div>
    </div>
  );
};

// ── Utilization ring legend row ────────────────────────────────────────────
  const RingLegend = ({ items, total }) => (
    <div style={{ flex: 1 }}>
      {items.map(({ label, value, color }) => (
        <div key={label} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <div style={{ width: 8, height: 8, borderRadius: '50%', background: color, flexShrink: 0 }} />
            <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{label}</Text>
          </div>
          <Text style={{ color, fontWeight: 700, fontSize: 13, fontFamily: 'monospace' }}>
            {value} <Text style={{ color: colors.textSecondary, fontSize: 11 }}>/ {total}</Text>
          </Text>
        </div>
      ))}
    </div>
  );

  return (
    <div style={{ maxWidth: 1400, margin: '0 auto' }}>
      {/* ── Header ──────────────────────────────────────────────────────────── */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Space>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/reports')}
            style={{ color: colors.textSecondary, padding: 0 }} />
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>Daily Operations Report</Title>
        </Space>
        <Space>
          <Button onClick={() => setSelectedDate(d => d.subtract(1, 'day'))} style={{ borderColor: colors.border, color: colors.textSecondary }}>← Prev</Button>
          <DatePicker value={selectedDate} onChange={d => d && setSelectedDate(d)} format="DD/MM/YYYY" allowClear={false}
            disabledDate={d => d && d.isAfter(dayjs(), 'day')} style={{ borderColor: colors.border }} />
          <Button onClick={() => setSelectedDate(d => { const n = d.add(1, 'day'); return n.isAfter(dayjs(), 'day') ? d : n; })}
            style={{ borderColor: colors.border, color: colors.textSecondary }}>Next →</Button>
          <Button icon={<ReloadOutlined />} onClick={() => load(selectedDate)} loading={loading} />
          {D && (
            <Button icon={<DownloadOutlined />} onClick={() => {
              const wb = XLSX.utils.book_new();
              XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([
                ['Metric', 'Value'],
                ['Date', D.date],
                ['Total Revenue (OMR)', todayRevenue],
                ['AMLS Revenue (OMR)', D.trips.amls_revenue],
                ['Subcon Revenue (OMR)', D.trips.subcon_revenue],
                ['Active Trips', todayTrips],
                ['AMLS Trucks on Trip', D.trips.amls_on_trip],
                ['Subcon on Trip', D.trips.subcon_on_trip],
                ['KMs Covered', D.trips.total_kms],
                ['Revenue per KM', D.trips.revenue_per_km],
                ['Total Trucks', D.fleet.total_trucks],
                ['Trucks On Trip', fleetOnTrip],
                ['Trucks Idle', D.fleet.idle_trucks],
                ['Trucks VOR', D.fleet.vor_trucks],
                ['Fleet Utilization %', fleetUtilPct],
                ['Active Drivers', D.drivers.total_active],
                ['Drivers on Trip', D.drivers.on_trip],
                ['Drivers Idle', D.drivers.idle],
                ['Annual Leave', D.drivers.annual_leave ?? 0],
                ['Unavailable', D.drivers.unavailable],
                ['MTD Total Trips', mtdTotalTrips],
                ['MTD Total Revenue (OMR)', mtdTotalRevenue],
                ['Projected Monthly Revenue (OMR)', projectedRevenue ? Math.round(projectedRevenue) : '—'],
              ]), 'Summary');
              XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([
                ['Customer', 'AMLS Loaded', 'AMLS Delivered', 'Subcon Loaded', 'Subcon Delivered'],
                ...(D.customer_breakdown || []).map(r => [r.customer, r.amls_loaded, r.amls_delivered, r.subcon_loaded, r.subcon_delivered]),
              ]), 'Customer Breakdown');
              XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet([
                ['Subcontractor', 'Loaded', 'Delivered', 'Revenue (OMR)'],
                ...(D.subcon_breakdown || []).map(r => [r.name, r.loaded, r.delivered, r.revenue]),
              ]), 'Subcon Breakdown');
              XLSX.writeFile(wb, `daily_ops_${D.date}.xlsx`);
            }}>Export Excel</Button>
          )}
          {D && (
            <Popconfirm
              title="Send daily report email now?"
              description={`This will email the ${selectedDate.format('DD MMM YYYY')} report to all configured recipients.`}
              onConfirm={handleSendNow}
              okText="Send"
              okButtonProps={{ loading: sendingEmail }}
            >
              <Button icon={<SendOutlined />} loading={sendingEmail}
                style={{ borderColor: colors.primary, color: colors.primary }}>
                Send Report Now
              </Button>
            </Popconfirm>
          )}
        </Space>
      </Row>

      <Spin spinning={loading}>
        {error && <Text style={{ color: colors.error }}>{error}</Text>}

        {D && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>

            {/* ── MTD Strip ──────────────────────────────────────────────────── */}
            <Card style={{ background: colors.bgElevated, border: `1px solid ${colors.border}`, borderRadius: 8, overflow: 'hidden' }} styles={{ body: { padding: 0 } }}>
              <div style={{ padding: '7px 18px', borderBottom: `1px solid ${colors.border}`, background: colors.bgBase }}>
                <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.12em', fontWeight: 700 }}>Month-to-Date</Text>
              </div>
              <div style={{ display: 'flex', minHeight: 88 }}>
                {/* Trips */}
                <div style={{ flex: '0 0 30%', borderRight: `1px solid ${colors.border}`, borderTop: `3px solid ${colors.info}`, display: 'flex', flexDirection: 'column' }}>
                  <Text style={{ color: colors.info, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.09em', fontWeight: 700, textAlign: 'center', padding: '8px 0 6px', display: 'block' }}>Trips Completed</Text>
                  <div style={{ display: 'flex', flex: 1 }}>
                    <div style={{ flex: 1, textAlign: 'center', background: colors.bgBase, borderRight: `1px solid ${colors.border}`, padding: '2px 8px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 4 }}>Total</Text>
                      <Text style={{ color: colors.textPrimary, fontSize: 28, fontWeight: 800, display: 'block', lineHeight: 1 }}>{mtdTotalTrips}</Text>
                    </div>
                    <div style={{ flex: 1, textAlign: 'center', borderRight: `1px solid ${colors.border}`, padding: '2px 8px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 4 }}>AMLS</Text>
                      <Text style={{ color: colors.info, fontSize: 26, fontWeight: 700, display: 'block', lineHeight: 1 }}>{D.mtd.amls_trips ?? '—'}</Text>
                    </div>
                    <div style={{ flex: 1, textAlign: 'center', padding: '2px 8px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 4 }}>Subcon</Text>
                      <Text style={{ color: colors.primary, fontSize: 26, fontWeight: 700, display: 'block', lineHeight: 1 }}>{D.mtd.subcon_trips ?? '—'}</Text>
                    </div>
                  </div>
                </div>
                {/* Revenue */}
                <div style={{ flex: '1', borderRight: `1px solid ${colors.border}`, borderTop: `3px solid ${colors.success}`, display: 'flex', flexDirection: 'column' }}>
                  <Text style={{ color: colors.success, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.09em', fontWeight: 700, textAlign: 'center', padding: '8px 0 6px', display: 'block' }}>Revenue</Text>
                  <div style={{ display: 'flex', flex: 1 }}>
                    <div style={{ flex: 1, textAlign: 'center', background: colors.bgBase, borderRight: `1px solid ${colors.border}`, padding: '2px 12px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 2 }}>Total</Text>
                      <Text style={{ color: colors.success, fontSize: 22, fontWeight: 800, display: 'block', lineHeight: 1.1, fontFamily: 'monospace' }}>OMR {fmt(mtdTotalRevenue, 0)}</Text>
                      {projectedRevenue && (
                        <Text style={{ color: colors.textSecondary, fontSize: 10, display: 'block', marginTop: 2 }}>~OMR {fmt(projectedRevenue, 0)} projected</Text>
                      )}
                    </div>
                    <div style={{ flex: 1, textAlign: 'center', borderRight: `1px solid ${colors.border}`, padding: '2px 12px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 4 }}>AMLS</Text>
                      <Text style={{ color: colors.success, fontSize: 20, fontWeight: 700, display: 'block', lineHeight: 1, fontFamily: 'monospace' }}>OMR {fmt(D.mtd.amls_revenue, 0)}</Text>
                    </div>
                    <div style={{ flex: 1, textAlign: 'center', padding: '2px 12px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 4 }}>Subcon</Text>
                      <Text style={{ color: colors.success, fontSize: 20, fontWeight: 700, display: 'block', lineHeight: 1, fontFamily: 'monospace' }}>OMR {fmt(D.mtd.subcon_revenue, 0)}</Text>
                    </div>
                  </div>
                </div>
                {/* Driver Averages */}
                <div style={{ flex: '0 0 20%', borderTop: `3px solid ${colors.amber}`, display: 'flex', flexDirection: 'column' }}>
                  <Text style={{ color: colors.amber, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.09em', fontWeight: 700, textAlign: 'center', padding: '8px 0 6px', display: 'block' }}>Driver Averages</Text>
                  <div style={{ display: 'flex', flex: 1 }}>
                    <div style={{ flex: 1, textAlign: 'center', borderRight: `1px solid ${colors.border}`, padding: '2px 8px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 4 }}>Avg Idle / Day</Text>
                      <Text style={{ color: colors.amber, fontSize: 26, fontWeight: 700, display: 'block', lineHeight: 1 }}>{D.mtd.avg_idle_drivers ?? '—'}</Text>
                    </div>
                    <div style={{ flex: 1, textAlign: 'center', padding: '2px 8px 10px' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', display: 'block', marginBottom: 4 }}>Avg Unavail. / Day</Text>
                      <Text style={{ color: colors.textSecondary, fontSize: 26, fontWeight: 700, display: 'block', lineHeight: 1 }}>{D.mtd.avg_unavailable_drivers ?? '—'}</Text>
                    </div>
                  </div>
                </div>
              </div>
            </Card>

            {/* ── Today label ────────────────────────────────────────────────── */}
            <div style={{ paddingLeft: 4 }}>
              <Text style={{ color: colors.primary, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.12em', fontWeight: 700 }}>
                Today — {selectedDate.format('DD MMM YYYY')}
              </Text>
            </div>

            {/* ── Hero KPIs ──────────────────────────────────────────────────── */}
            <Row gutter={[12, 12]}>
              {[
                {
                  label: 'Total Revenue',
                  value: `OMR ${fmt(todayRevenue, 0)}`,
                  sub: `AMLS: OMR ${fmt(D.trips.amls_revenue, 0)}  ·  Subcon: OMR ${fmt(D.trips.subcon_revenue, 0)}`,
                  color: colors.success, trend: revTrend,
                },
                {
                  label: 'Active Trips',
                  value: todayTrips,
                  sub: `AMLS: ${D.trips.amls_on_trip}  ·  Subcon: ${D.trips.subcon_on_trip}`,
                  color: colors.info, trend: tripTrend,
                },
                {
                  label: 'KMs Covered',
                  value: `${fmt(D.trips.total_kms)} km`,
                  sub: `OMR ${fmt(D.trips.revenue_per_km, 3)} per km`,
                  color: colors.textPrimary, trend: null,
                },
                {
                  label: 'Drivers on Trip',
                  value: D.drivers.on_trip,
                  sub: `of ${D.drivers.total_active} active drivers`,
                  color: colors.primary, trend: null,
                },
              ].map(({ label, value, sub, color, trend }) => (
                <Col xs={12} sm={6} key={label}>
                  <Card
                    style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, height: '100%' }}
                    styles={{ body: { padding: '16px 14px', textAlign: 'center' } }}
                  >
                    <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.07em', display: 'block', marginBottom: 8 }}>
                      {label}
                    </Text>
                    <Text style={{ color, fontSize: 30, fontWeight: 800, display: 'block', lineHeight: 1.1, fontFamily: 'monospace' }}>
                      {value}
                    </Text>
                    <Text style={{ color: colors.textSecondary, fontSize: 11, display: 'block', marginTop: 5 }}>{sub}</Text>
                    <TrendBadge pct={trend} />
                  </Card>
                </Col>
              ))}
            </Row>

            {/* ── Operations Health + Utilization Rings ──────────────────────── */}
            <Row gutter={[12, 12]}>
              {/* Health */}
              <Col xs={24} lg={8}>
                <Card style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, height: '100%' }} styles={{ body: { padding: 0 } }}>
                  <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}` }}>
                    <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>Operations Health</Text>
                  </div>
                  <div style={{ padding: '4px 16px' }}>
                    <HealthRow label="Fleet" status={fleetHealth}
                      detail={`${D.fleet.idle_trucks} idle · ${D.fleet.vor_trucks} VOR of ${D.fleet.total_trucks} trucks`} />
                    <HealthRow label="Driver Availability" status={driverHealth}
                      detail={`${D.drivers.unavailable} unavailable of ${D.drivers.total_active} drivers`} />
                    <HealthRow label="Revenue" status={revHealth} last
                      detail={revTrend !== null ? `${revTrend >= 0 ? '+' : ''}${revTrend.toFixed(1)}% vs daily avg` : 'First day of month'} />
                  </div>
                </Card>
              </Col>

              {/* Fleet Utilization Ring */}
              <Col xs={24} lg={8}>
                <Card style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, height: '100%' }} styles={{ body: { padding: 0 } }}>
                  <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}` }}>
                    <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>Fleet Utilization</Text>
                  </div>
                  <div style={{ padding: '16px 20px', display: 'flex', alignItems: 'center', gap: 20 }}>
                    <DonutChart segments={[
                      { value: fleetOnTrip,          color: colors.success },
                      { value: D.fleet.idle_trucks,  color: colors.amber },
                      { value: D.fleet.vor_trucks,   color: colors.error },
                    ]} />
                    <RingLegend total={D.fleet.total_trucks} items={[
                      { label: 'On Trip', value: fleetOnTrip, color: colors.success },
                      { label: 'Idle',    value: D.fleet.idle_trucks, color: colors.amber },
                      { label: 'VOR',     value: D.fleet.vor_trucks,  color: colors.error },
                    ]} />
                  </div>
                </Card>
              </Col>

              {/* Driver Utilization Ring */}
              <Col xs={24} lg={8}>
                <Card style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, height: '100%' }} styles={{ body: { padding: 0 } }}>
                  <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}` }}>
                    <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>Driver Utilization</Text>
                  </div>
                  <div style={{ padding: '16px 20px', display: 'flex', alignItems: 'center', gap: 20 }}>
                    <DonutChart segments={[
                      { value: D.drivers.on_trip,           color: colors.success },
                      { value: D.drivers.idle,              color: colors.amber },
                      { value: D.drivers.annual_leave ?? 0, color: colors.info },
                      { value: D.drivers.unavailable,       color: colors.error },
                    ]} />
                    <RingLegend total={D.drivers.total_active} items={[
                      { label: 'On Trip',     value: D.drivers.on_trip,          color: colors.success },
                      { label: 'Idle',        value: D.drivers.idle,             color: colors.amber },
                      { label: 'On Leave',    value: D.drivers.annual_leave ?? 0, color: colors.info },
                      { label: 'Unavailable', value: D.drivers.unavailable,      color: colors.error },
                    ]} />
                  </div>
                  {/* Local vs Expat breakdown */}
                  <div style={{ margin: '0 20px 16px', borderTop: `1px solid ${colors.border}`, paddingTop: 12 }}>
                    <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em', fontWeight: 700, display: 'block', marginBottom: 10 }}>
                      Workforce Composition
                    </Text>
                    {[
                      { label: 'Local', total: D.drivers.local_total, onTrip: D.drivers.local_on_trip, idle: D.drivers.local_idle, color: colors.primary },
                      { label: 'Expat', total: D.drivers.expat_total, onTrip: D.drivers.expat_on_trip, idle: D.drivers.expat_idle, color: colors.amber },
                    ].map(({ label, total, onTrip, idle, color }) => {
                      const pct = total > 0 ? Math.round(onTrip / total * 100) : 0;
                      return (
                        <div key={label} style={{ marginBottom: 10 }}>
                          <Row justify="space-between" style={{ marginBottom: 4 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                              <div style={{ width: 8, height: 8, borderRadius: '50%', background: color }} />
                              <Text style={{ color: colors.textPrimary, fontSize: 12, fontWeight: 600 }}>{label}</Text>
                              <Text style={{ color: colors.textSecondary, fontSize: 11 }}>({total} total)</Text>
                            </div>
                            <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
                              <span style={{ color, fontWeight: 700 }}>{onTrip}</span> on trip · <span style={{ color: colors.amber, fontWeight: 600 }}>{idle}</span> idle
                            </Text>
                          </Row>
                          <div style={{ background: colors.bgElevated, borderRadius: 4, height: 6, overflow: 'hidden' }}>
                            <div style={{ height: '100%', width: `${pct}%`, background: color, borderRadius: 4, transition: 'width 0.5s ease' }} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </Card>
              </Col>
            </Row>

            {/* ── Top Performers + AI Summary ────────────────────────────────── */}
            <Row gutter={16}>
              <Col xs={24} lg={8}>
                <SectionCard title="Top Performing Customers MTD" icon={<DollarOutlined />} style={{ height: '100%' }}>
                  <Table
                    dataSource={(D.top_customers_mtd || []).slice(0, 3)} rowKey={(r, i) => i}
                    size="small" pagination={false} style={tableStyle}
                    columns={[
                      { title: 'Customer', dataIndex: 'name', key: 'name', render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 12 }}>{t}</Text> },
                      { title: 'Trips MTD', dataIndex: 'trips', key: 'trips', align: 'right', width: 80, render: v => <Text style={{ color: colors.info, fontWeight: 700, fontFamily: 'monospace', fontSize: 12 }}>{v ?? '—'}</Text> },
                      { title: 'Revenue MTD', dataIndex: 'revenue', key: 'revenue', align: 'right', render: v => <Text style={{ color: colors.success, fontWeight: 700, fontFamily: 'monospace', fontSize: 12 }}>{fmtOMR(v)}</Text> },
                    ]}
                    locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No data</Text> }}
                  />
                </SectionCard>
              </Col>
              <Col xs={24} lg={8}>
                <SectionCard title="Top Performing Drivers MTD" icon={<TeamOutlined />} style={{ height: '100%' }}>
                  <Table
                    dataSource={(D.top_drivers_mtd || []).slice(0, 3)} rowKey={(r, i) => i}
                    size="small" pagination={false} style={tableStyle}
                    columns={[
                      { title: 'Driver', dataIndex: 'name', key: 'name', render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 12 }}>{t}</Text> },
                      { title: 'Trips MTD', dataIndex: 'trips', key: 'trips', align: 'right', width: 80, render: v => <Text style={{ color: colors.info, fontWeight: 700, fontFamily: 'monospace', fontSize: 12 }}>{v}</Text> },
                      { title: 'Revenue MTD', dataIndex: 'revenue', key: 'revenue', align: 'right', render: v => <Text style={{ color: colors.success, fontWeight: 700, fontFamily: 'monospace', fontSize: 12 }}>{fmtOMR(v)}</Text> },
                    ]}
                    locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No data</Text> }}
                  />
                </SectionCard>
              </Col>
              <Col xs={24} lg={8}>
                <SectionCard title="AI Summary" icon={<InfoCircleOutlined />} style={{ height: '100%' }}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {summary ? (
                      <div style={{ background: colors.bgElevated, borderRadius: 6, padding: '12px 14px', border: `1px solid ${colors.border}` }}>
                        <Text style={{ color: colors.textPrimary, fontSize: 12, lineHeight: 1.7 }}>{summary}</Text>
                      </div>
                    ) : (
                      <div style={{ minHeight: 72, display: 'flex', alignItems: 'center', justifyContent: 'center', border: `1px dashed ${colors.border}`, borderRadius: 6, padding: 12 }}>
                        <Text style={{ color: colors.textSecondary, fontSize: 12, textAlign: 'center' }}>
                          Click below to generate an AI summary of today's operations.
                        </Text>
                      </div>
                    )}
                    <Button type="primary" loading={summaryLoading} disabled={!data} onClick={generateSummary}
                      style={{ background: colors.primary, borderColor: colors.primary, color: colors.bgBase, fontWeight: 600 }}>
                      {summary ? 'Regenerate Summary' : 'Generate AI Summary'}
                    </Button>
                  </div>
                </SectionCard>
              </Col>
            </Row>

            {/* ── Detail Tables (collapsed) ───────────────────────────────────── */}
            <Collapse
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              items={[
                {
                  key: 'fleet',
                  label: <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                    <CarOutlined style={{ marginRight: 8, color: colors.primary }} />Fleet Details
                  </Text>,
                  children: (
                    <Space direction="vertical" size={12} style={{ width: '100%' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', fontWeight: 700 }}>Truck — Make Wise</Text>
                      <Table
                        dataSource={[...(D.truck_breakdown || []).map((r, i) => ({ ...r, key: i })), truckTotal ? { ...truckTotal, _isTotalRow: true } : null].filter(Boolean)}
                        columns={truckCols} size="small" pagination={false} style={tableStyle}
                        rowClassName={r => r._isTotalRow ? 'report-total-row' : ''}
                      />
                      <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', fontWeight: 700, marginTop: 4 }}>Trailer — Sub Type Wise</Text>
                      <Table dataSource={(D.trailer_breakdown || []).map((r, i) => ({ ...r, key: i }))}
                        columns={trailerCols} size="small" pagination={false} style={tableStyle} />
                    </Space>
                  ),
                },
                {
                  key: 'drivers',
                  label: <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                    <TeamOutlined style={{ marginRight: 8, color: colors.primary }} />Driver Details
                  </Text>,
                  children: (
                    <Space direction="vertical" style={{ width: '100%' }} size={8}>
                      {[
                        { label: 'Total Active Drivers', value: D.drivers.total_active, color: colors.textPrimary },
                        { label: 'On Trip',              value: D.drivers.on_trip,       color: colors.info },
                        { label: 'Idle',                 value: D.drivers.idle,          color: colors.amber },
                      ].map(({ label, value, color }) => (
                        <Row key={label} justify="space-between" align="middle" style={{ padding: '6px 0', borderBottom: `1px solid ${colors.border}` }}>
                          <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{label}</Text>
                          <Text style={{ color, fontWeight: 700, fontSize: 16, fontFamily: 'monospace' }}>{value}</Text>
                        </Row>
                      ))}
                      <Row justify="space-between" align="middle" style={{ padding: '6px 0', borderBottom: `1px solid ${colors.border}` }}>
                        <Text style={{ color: colors.textSecondary, fontSize: 12 }}>Annual Leave</Text>
                        <Text style={{ color: colors.success, fontWeight: 700, fontSize: 16, fontFamily: 'monospace' }}>{D.drivers.annual_leave ?? 0}</Text>
                      </Row>
                      {unavailableItems ? (
                        <Collapse ghost items={unavailableItems} style={{ border: `1px solid ${colors.amber}`, borderRadius: 6, marginTop: 4 }} />
                      ) : (
                        <Row justify="space-between" align="middle" style={{ padding: '6px 0' }}>
                          <Text style={{ color: colors.textSecondary, fontSize: 12 }}>Unavailable</Text>
                          <Text style={{ color: colors.success, fontWeight: 700, fontSize: 16, fontFamily: 'monospace' }}>0</Text>
                        </Row>
                      )}
                    </Space>
                  ),
                },
                {
                  key: 'trips',
                  label: <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                    <DollarOutlined style={{ marginRight: 8, color: colors.primary }} />Trip Breakdown
                  </Text>,
                  children: (
                    <Space direction="vertical" size={12} style={{ width: '100%' }}>
                      <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', fontWeight: 700 }}>Customer Breakdown</Text>
                      <Table dataSource={(D.customer_breakdown || []).map((r, i) => ({ ...r, key: i }))}
                        columns={custCols} size="small" pagination={false} style={tableStyle}
                        locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No trips logged for this date.</Text> }} />
                      {(D.subcon_breakdown || []).length > 0 && (<>
                        <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', fontWeight: 700, marginTop: 4 }}>Subcontractor Breakdown</Text>
                        <Table dataSource={(D.subcon_breakdown || []).map((r, i) => ({ ...r, key: i }))}
                          columns={subconDailyCols} size="small" pagination={false} style={tableStyle} />
                      </>)}
                    </Space>
                  ),
                },
              ]}
            />

          </Space>
        )}

        {!loading && !D && !error && (
          <Text style={{ color: colors.textSecondary }}>Select a date to load the report.</Text>
        )}
      </Spin>

      <style>{`
        .report-total-row td { background: ${colors.bgElevated} !important; font-weight: 700; }
        .ant-collapse > .ant-collapse-item > .ant-collapse-header { padding: 12px 16px; }
        .ant-collapse > .ant-collapse-item > .ant-collapse-content > .ant-collapse-content-box { padding: 0 16px 16px; }
      `}</style>
    </div>
  );
};

export default DailyOperationsReport;
