import React, { useState, useEffect, useCallback } from 'react';
import {
  Row, Col, Card, Table, Tag, Typography,
  Space, Button, Spin, Select,
} from 'antd';
import { ArrowLeftOutlined, ReloadOutlined, ToolOutlined, DownloadOutlined } from '@ant-design/icons';
import * as XLSX from 'xlsx';
import { useNavigate } from 'react-router-dom';
import { getMaintenanceMonthlyReport } from '../../api/operations';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';

const { Text, Title } = Typography;

const TYPE_COLORS = {
  electrical: '#1677ff',
  mechanical:  '#fa8c16',
  reefer:      '#13c2c2',
  tires:       '#722ed1',
  others:      '#8c8c8c',
};

const TYPE_LABELS = {
  electrical: 'Electrical',
  mechanical: 'Mechanical',
  reefer:     'Reefer',
  tires:      'Tires',
  others:     'Others',
};

// ── SVG Line Chart ─────────────────────────────────────────────────────────
const LineChart = ({ data }) => {
  if (!data || data.length === 0) {
    return (
      <div style={{ height: 180, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <Text style={{ color: colors.textSecondary }}>No trend data available.</Text>
      </div>
    );
  }

  const W = 700, H = 200;
  const pad = { top: 20, right: 24, bottom: 44, left: 36 };
  const iW = W - pad.left - pad.right;
  const iH = H - pad.top - pad.bottom;
  const maxVal = Math.max(...data.map(d => d.count), 1);
  const n = data.length;

  const cx = (i) => pad.left + (n === 1 ? iW / 2 : (i / (n - 1)) * iW);
  const cy = (v) => pad.top + iH - (v / maxVal) * iH;

  const linePts  = data.map((d, i) => `${cx(i)},${cy(d.count)}`).join(' ');
  const areaPts  = n === 1
    ? `${cx(0) - 1},${cy(0)} ${cx(0)},${cy(0)} ${cx(0) + 1},${cy(0)} ${cx(0) + 1},${cy(0) + iH} ${cx(0) - 1},${cy(0) + iH}`
    : `${cx(0)},${pad.top + iH} ${linePts} ${cx(n - 1)},${pad.top + iH}`;

  const yTicks = [0, Math.round(maxVal / 2), maxVal];

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }}>
      <defs>
        <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={colors.primary} stopOpacity="0.25" />
          <stop offset="100%" stopColor={colors.primary} stopOpacity="0.02" />
        </linearGradient>
      </defs>

      {/* Grid lines */}
      {yTicks.map(v => (
        <line key={v}
          x1={pad.left} y1={cy(v)} x2={W - pad.right} y2={cy(v)}
          stroke={colors.border} strokeWidth={0.6} strokeDasharray="3 3"
        />
      ))}

      {/* Y axis labels */}
      {yTicks.map(v => (
        <text key={v} x={pad.left - 6} y={cy(v) + 4}
          textAnchor="end" fill={colors.textSecondary} fontSize={10}>
          {v}
        </text>
      ))}

      {/* Area fill */}
      <polygon points={areaPts} fill="url(#areaGrad)" />

      {/* Line */}
      <polyline points={linePts} fill="none"
        stroke={colors.primary} strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />

      {/* Dots + value labels */}
      {data.map((d, i) => (
        <g key={i}>
          <circle cx={cx(i)} cy={cy(d.count)} r={4} fill={colors.primary} />
          <circle cx={cx(i)} cy={cy(d.count)} r={7} fill={colors.primary} fillOpacity={0.15} />
          {d.count > 0 && (
            <text x={cx(i)} y={cy(d.count) - 10}
              textAnchor="middle" fill={colors.primary} fontSize={10} fontWeight="700">
              {d.count}
            </text>
          )}
        </g>
      ))}

      {/* X axis labels */}
      {data.map((d, i) => (
        <text key={i} x={cx(i)} y={H - 6}
          textAnchor="middle" fill={colors.textSecondary} fontSize={10}>
          {d.label}
        </text>
      ))}
    </svg>
  );
};

// ── Type stat card ─────────────────────────────────────────────────────────
const TypeCard = ({ label, count, pct, color }) => (
  <Card
    style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, textAlign: 'center' }}
    styles={{ body: { padding: '12px 8px' } }}
  >
    <Text style={{ color, fontSize: 24, fontWeight: 800, display: 'block', lineHeight: 1.1 }}>{count}</Text>
    <Text style={{ color, fontSize: 12, fontWeight: 600, display: 'block' }}>{pct}%</Text>
    <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.06em', marginTop: 4, display: 'block' }}>
      {label}
    </Text>
    <div style={{ height: 3, background: color, borderRadius: 2, marginTop: 8, opacity: 0.7 }} />
  </Card>
);

// ── Main component ─────────────────────────────────────────────────────────
const MonthlyMaintenanceReport = () => {
  const navigate = useNavigate();
  const [selectedMonths, setSelectedMonths] = useState([]);    // [] = all
  const [availableMonths, setAvailableMonths] = useState([]);
  const [data, setData] = useState(null);
  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (months) => {
    setLoading(true);
    try {
      const monthsParam = months.length > 0 ? months.join(',') : undefined;
      const [res, recordResults] = await Promise.all([
        getMaintenanceMonthlyReport(monthsParam),
        fetchAllPages('/operations/maintenance/', monthsParam ? { months: monthsParam } : {}),
      ]);
      setData(res.data);
      setRecords(recordResults);
      if (res.data.available_months?.length && availableMonths.length === 0) {
        setAvailableMonths(res.data.available_months);
      }
    } catch {
      setData(null);
      setRecords([]);
    } finally {
      setLoading(false);
    }
  }, [availableMonths.length]);

  useEffect(() => { load(selectedMonths); }, []); // eslint-disable-line

  const handleMonthChange = (val) => {
    setSelectedMonths(val);
    load(val);
  };

  const D = data;

  const columns = [
    {
      title: 'Repair ID',
      dataIndex: 'repair_id',
      key: 'repair_id',
      width: 130,
      render: t => <Text style={{ color: colors.primary, fontFamily: 'monospace', fontWeight: 600, fontSize: 12 }}>{t}</Text>,
    },
    {
      title: 'Vehicle',
      dataIndex: 'vehicle_reg',
      key: 'vehicle_reg',
      width: 130,
      render: (t, r) => (
        <Space size={6}>
          <Text style={{ color: colors.textPrimary, fontWeight: 700, fontFamily: 'monospace' }}>{t}</Text>
          <Tag color={r.vehicle_type === 'truck' ? 'blue' : 'cyan'} style={{ fontSize: 10, padding: '0 4px' }}>
            {r.vehicle_type === 'truck' ? 'T' : 'TR'}
          </Tag>
        </Space>
      ),
    },
    {
      title: 'Type',
      dataIndex: 'type',
      key: 'type',
      width: 110,
      render: v => <Tag color={TYPE_COLORS[v]}>{TYPE_LABELS[v] || v}</Tag>,
    },
    {
      title: 'Description',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
      render: t => <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{t}</Text>,
    },
    {
      title: 'Workshop',
      dataIndex: 'workshop_name',
      key: 'workshop_name',
      width: 150,
      render: t => t || <Text style={{ color: colors.textSecondary }}>—</Text>,
    },
    {
      title: 'VOR Date',
      dataIndex: 'vor_date',
      key: 'vor_date',
      width: 100,
      render: t => <Text style={{ fontSize: 12 }}>{t}</Text>,
    },
    {
      title: 'Fix Date',
      dataIndex: 'fix_date',
      key: 'fix_date',
      width: 100,
      render: (t, r) => r.is_active
        ? <Tag color="red" style={{ fontSize: 11 }}>Active</Tag>
        : <Text style={{ fontSize: 12 }}>{t}</Text>,
    },
    {
      title: 'Days',
      dataIndex: 'days_in_maintenance',
      key: 'days_in_maintenance',
      width: 60,
      align: 'center',
      render: v => (
        <Text style={{ fontWeight: 700, fontFamily: 'monospace', color: v > 7 ? colors.error : v > 3 ? colors.amber : colors.textSecondary }}>
          {v}
        </Text>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1300, margin: '0 auto' }}>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Space>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/reports')}
            style={{ color: colors.textSecondary, padding: 0 }} />
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>Monthly Maintenance Report</Title>
        </Space>
        <Space>
          <Select
            mode="multiple"
            placeholder="All months included"
            style={{ minWidth: 280 }}
            value={selectedMonths}
            onChange={handleMonthChange}
            allowClear
            maxTagCount={3}
            options={availableMonths}
          />
          <Button icon={<ReloadOutlined />} onClick={() => load(selectedMonths)} loading={loading} />
          {D && (
            <Button icon={<DownloadOutlined />} onClick={() => {
              const wb = XLSX.utils.book_new();
              const rows = [['Repair ID','Vehicle','Type','Type Label','Description','Workshop','VOR Date','Fix Date','Days','Active'],
                ...records.map(r => [r.repair_id, r.vehicle_reg, r.vehicle_type, TYPE_LABELS[r.type] || r.type, r.description, r.workshop_name || '—', r.vor_date, r.fix_date || 'Active', r.days_in_maintenance, r.is_active ? 'Yes' : 'No'])];
              XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(rows), 'Maintenance Records');
              const typeRows = [['Type','Label','Count','%'], ...(D.type_breakdown || []).map(r => [r.type, r.label, r.count, r.pct])];
              XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(typeRows), 'Type Breakdown');
              XLSX.writeFile(wb, `maintenance_monthly.xlsx`);
            }}>Export Excel</Button>
          )}
        </Space>
      </Row>

      <Spin spinning={loading}>
        {D && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>

            {/* ── Summary strip ────────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: '16px 20px' } }}
            >
              <Row align="middle" gutter={24} wrap={false}>
                <Col flex="none">
                  <div style={{ textAlign: 'center', paddingRight: 24, borderRight: `1px solid ${colors.border}` }}>
                    <Text style={{ color: colors.error, fontSize: 40, fontWeight: 800, display: 'block', lineHeight: 1 }}>
                      {D.total}
                    </Text>
                    <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.07em' }}>
                      Total Repair IDs
                    </Text>
                  </div>
                </Col>
                <Col flex="1">
                  <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.07em', display: 'block', marginBottom: 10 }}>
                    Breakdown by Maintenance Type
                  </Text>
                  <Row gutter={[12, 12]}>
                    {(D.type_breakdown || []).map(t => (
                      <Col key={t.type} xs={12} sm={8} md={4}>
                        <TypeCard label={t.label} count={t.count} pct={t.pct} color={TYPE_COLORS[t.type] || colors.textSecondary} />
                      </Col>
                    ))}
                  </Row>
                </Col>
              </Row>
            </Card>

            {/* ── Line chart ────────────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: 0 } }}
            >
              <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}`, display: 'flex', gap: 8, alignItems: 'center' }}>
                <ToolOutlined style={{ color: colors.primary, fontSize: 13 }} />
                <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  Repair Count vs Month
                </Text>
              </div>
              <div style={{ padding: '16px 20px' }}>
                <LineChart data={D.monthly_trend} />
              </div>
            </Card>

            {/* ── All records table ─────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: 0 } }}
            >
              <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}`, display: 'flex', gap: 8, alignItems: 'center' }}>
                <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  All Records
                </Text>
                <Tag color="default">{records.length}</Tag>
              </div>
              <Table
                dataSource={records.map((r, i) => ({ ...r, key: i }))}
                columns={columns}
                size="small"
                pagination={{ pageSize: 20, showSizeChanger: true, showTotal: (t) => `${t} records` }}
                scroll={{ x: 900 }}
                style={{ borderRadius: 0 }}
                locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No records for the selected period.</Text> }}
              />
            </Card>

          </Space>
        )}
      </Spin>
    </div>
  );
};

export default MonthlyMaintenanceReport;
