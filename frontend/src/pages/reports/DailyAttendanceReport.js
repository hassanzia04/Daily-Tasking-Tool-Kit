import React, { useState, useEffect, useCallback } from 'react';
import {
  Row, Col, Card, DatePicker, Typography, Space, Button, Spin, Table, Tag,
} from 'antd';
import {
  ArrowLeftOutlined, ReloadOutlined, DownloadOutlined, TeamOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import * as XLSX from 'xlsx';
import { useNavigate } from 'react-router-dom';
import { getDailyAttendanceReport } from '../../api/operations';
import { colors } from '../../theme';

const { Text, Title } = Typography;

// ── Status config ─────────────────────────────────────────────────────────────
const STATUS_CFG = {
  T: { label: 'T', title: 'On Trip',       bg: '#0f2a3a', color: '#38bdf8',  tag: 'blue'     },
  I: { label: 'I', title: 'Idle',          bg: '#1e1e1e', color: '#6b7280',  tag: 'default'  },
  L: { label: 'L', title: 'Annual Leave',  bg: '#2a1f3a', color: '#a78bfa',  tag: 'purple'   },
  A: { label: 'A', title: 'Absent',        bg: '#3a0f0f', color: '#f87171',  tag: 'error'    },
  S: { label: 'S', title: 'Sick Leave',    bg: '#3a200f', color: '#fb923c',  tag: 'orange'   },
  U: { label: 'U', title: 'Unfit',         bg: '#2a0f0f', color: '#ef4444',  tag: 'volcano'  },
  N: { label: 'N', title: 'Night Duty',    bg: '#0f1a3a', color: '#818cf8',  tag: 'geekblue' },
  C: { label: 'C', title: 'Shift Change',  bg: '#1a0f3a', color: '#c084fc',  tag: 'purple'   },
  R: { label: 'R', title: 'Training',      bg: '#0f2a2a', color: '#2dd4bf',  tag: 'cyan'     },
  O: { label: 'O', title: 'Other',         bg: '#1e1e1e', color: '#9ca3af',  tag: 'default'  },
};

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

// ── Excel export ──────────────────────────────────────────────────────────────
const exportToExcel = (data, dateLabel) => {
  const wb = XLSX.utils.book_new();
  const { drivers, summary } = data;

  // Sheet 1: Driver list
  const header = ['Driver', 'Status Code', 'Status', 'Remarks'];
  const driverRows = [
    header,
    ...drivers.map(d => [
      d.name,
      d.code,
      STATUS_CFG[d.code]?.title || d.code,
      d.remarks || '',
    ]),
  ];
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(driverRows), 'Drivers');

  // Sheet 2: Summary
  const sumRows = [
    ['Metric', 'Count', '%'],
    ['Date', dateLabel, ''],
    ['Total Drivers', summary.total_drivers, ''],
    ['On Trip',       summary.on_trip,       `${summary.on_trip_pct}%`],
    ['Idle',          summary.idle,          `${summary.idle_pct}%`],
    ['Annual Leave',  summary.annual_leave,  `${summary.leave_pct}%`],
    ['Absent',        summary.absent,        `${summary.absent_pct}%`],
    ['Sick Leave',    summary.sick_leave,    `${summary.sick_leave_pct}%`],
    ['Unfit',         summary.unfit || 0,    ''],
    ['Night Duty',    summary.night_duty || 0, ''],
    ['Shift Change',  summary.shift_change || 0, ''],
    ['Training',      summary.training || 0, ''],
    ['Other',         summary.other || 0,    ''],
  ];
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(sumRows), 'Summary');

  XLSX.writeFile(wb, `attendance_daily_${dateLabel}.xlsx`);
};

// ── Main component ────────────────────────────────────────────────────────────
const DailyAttendanceReport = () => {
  const navigate = useNavigate();
  const [selectedDate, setSelectedDate] = useState(dayjs());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async (d) => {
    setLoading(true);
    setError(null);
    try {
      const res = await getDailyAttendanceReport(d.format('YYYY-MM-DD'));
      setData(res.data);
    } catch {
      setError('Failed to load attendance data.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(selectedDate); }, [selectedDate, load]);

  const D = data;
  const S = D?.summary;

  const columns = [
    {
      title: 'Driver',
      dataIndex: 'name',
      key: 'name',
      sorter: (a, b) => a.name.localeCompare(b.name),
      render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</Text>,
    },
    {
      title: 'Status',
      dataIndex: 'code',
      key: 'status',
      width: 160,
      sorter: (a, b) => a.code.localeCompare(b.code),
      render: (code) => {
        const cfg = STATUS_CFG[code] || STATUS_CFG.O;
        return (
          <Tag color={cfg.tag} style={{ fontWeight: 600 }}>
            {cfg.title}
          </Tag>
        );
      },
    },
    {
      title: 'Remarks',
      dataIndex: 'remarks',
      key: 'remarks',
      render: t => t ? <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{t}</Text> : null,
    },
  ];

  return (
    <div style={{ maxWidth: 900, margin: '0 auto' }}>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Space>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/reports')}
            style={{ color: colors.textSecondary, padding: 0 }} />
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>
            Daily Driver Attendance Report
          </Title>
        </Space>
        <Space>
          <Button onClick={() => setSelectedDate(d => d.subtract(1, 'day'))} style={{ borderColor: colors.border, color: colors.textSecondary }}>← Prev</Button>
          <DatePicker
            value={selectedDate}
            onChange={d => d && setSelectedDate(d)}
            format="DD/MM/YYYY"
            allowClear={false}
            disabledDate={d => d && d.isAfter(dayjs(), 'day')}
            style={{ borderColor: colors.border }}
          />
          <Button onClick={() => setSelectedDate(d => { const next = d.add(1, 'day'); return next.isAfter(dayjs(), 'day') ? d : next; })} style={{ borderColor: colors.border, color: colors.textSecondary }}>Next →</Button>
          <Button icon={<ReloadOutlined />} onClick={() => load(selectedDate)} loading={loading} />
          {D && (
            <Button
              icon={<DownloadOutlined />}
              type="primary"
              onClick={() => exportToExcel(D, selectedDate.format('YYYY-MM-DD'))}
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

            {/* ── KPI cards ────────────────────────────────────────────────── */}
            <Row gutter={[10, 10]}>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Total Drivers"
                  value={S.total_drivers}
                  color={colors.primary}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="On Trip"
                  value={S.on_trip}
                  sub={`${S.on_trip_pct}%`}
                  color={STATUS_CFG.T.color}
                  pct={S.on_trip_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Idle"
                  value={S.idle}
                  sub={`${S.idle_pct}%`}
                  color={STATUS_CFG.I.color}
                  pct={S.idle_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Annual Leave"
                  value={S.annual_leave}
                  sub={`${S.leave_pct}%`}
                  color={STATUS_CFG.L.color}
                  pct={S.leave_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Absent"
                  value={S.absent}
                  sub={`${S.absent_pct}%`}
                  color={STATUS_CFG.A.color}
                  pct={S.absent_pct}
                />
              </Col>
              <Col xs={12} sm={8} md={4}>
                <KpiCard
                  label="Sick Leave"
                  value={S.sick_leave}
                  sub={`${S.sick_leave_pct}%`}
                  color={STATUS_CFG.S.color}
                  pct={S.sick_leave_pct}
                />
              </Col>
            </Row>

            {/* ── Status legend ─────────────────────────────────────────────── */}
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

            {/* ── Driver table ──────────────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: '14px 16px' } }}
            >
              <Space align="center" style={{ marginBottom: 12 }}>
                <TeamOutlined style={{ color: colors.primary }} />
                <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  Driver Attendance — {selectedDate.format('DD MMM YYYY')}
                </Text>
                <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
                  ({D.drivers.length} drivers)
                </Text>
              </Space>
              <Table
                dataSource={D.drivers}
                columns={columns}
                rowKey="name"
                pagination={false}
                size="small"
                style={{ background: 'transparent' }}
                locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No data.</Text> }}
              />
            </Card>

          </Space>
        )}

        {!loading && !D && !error && (
          <Text style={{ color: colors.textSecondary }}>Select a date to load the report.</Text>
        )}
      </Spin>
    </div>
  );
};

export default DailyAttendanceReport;
