import React, { useState, useEffect, useCallback } from 'react';
import {
  Row, Col, Card, DatePicker, Table, Tag, Typography,
  Space, Button, Spin,
} from 'antd';
import {
  ArrowLeftOutlined, ReloadOutlined, ToolOutlined, CarOutlined, DownloadOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import * as XLSX from 'xlsx';
import { useNavigate } from 'react-router-dom';
import { getMaintenanceDailyReport } from '../../api/operations';
import { colors } from '../../theme';

const { Text, Title } = Typography;

const TYPE_COLORS = {
  electrical: '#1677ff',
  mechanical:  '#fa8c16',
  reefer:      '#13c2c2',
  tires:       '#722ed1',
  others:      '#8c8c8c',
};

const StatCard = ({ label, value, color, sub }) => (
  <Card
    style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, textAlign: 'center', height: '100%' }}
    styles={{ body: { padding: '14px 10px' } }}
  >
    <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.07em', display: 'block', marginBottom: 6 }}>
      {label}
    </Text>
    <Text style={{ color: color || colors.textPrimary, fontSize: 28, fontWeight: 800, display: 'block', lineHeight: 1.1 }}>
      {value ?? '—'}
    </Text>
    {sub && <Text style={{ color: colors.textSecondary, fontSize: 11, display: 'block', marginTop: 2 }}>{sub}</Text>}
  </Card>
);

// Horizontal mini-bar for type breakdown
const TypeBar = ({ label, count, total, color }) => {
  const pct = total ? Math.round(count / total * 100) : 0;
  return (
    <div style={{ marginBottom: 10 }}>
      <Row justify="space-between" style={{ marginBottom: 3 }}>
        <Text style={{ color: colors.textPrimary, fontSize: 12, fontWeight: 600 }}>{label}</Text>
        <Space size={8}>
          <Text style={{ color, fontWeight: 700, fontFamily: 'monospace', fontSize: 12 }}>{count}</Text>
          <Text style={{ color: colors.textSecondary, fontSize: 11 }}>{pct}%</Text>
        </Space>
      </Row>
      <div style={{ background: colors.bgElevated, borderRadius: 4, height: 8 }}>
        <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: 4, transition: 'width 0.4s ease' }} />
      </div>
    </div>
  );
};

const DailyMaintenanceReport = () => {
  const navigate = useNavigate();
  const [selectedDate, setSelectedDate] = useState(dayjs());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (d) => {
    setLoading(true);
    try {
      const res = await getMaintenanceDailyReport(d.format('YYYY-MM-DD'));
      setData(res.data);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(selectedDate); }, [selectedDate, load]);

  const D = data;
  const S = D?.summary;
  const total = S?.total_vor ?? 0;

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
      key: 'vehicle',
      width: 140,
      render: (_, r) => (
        <Space size={6}>
          <Text style={{ color: colors.textPrimary, fontWeight: 700, fontFamily: 'monospace' }}>{r.vehicle}</Text>
          <Tag color={r.vehicle_type === 'truck' ? 'blue' : 'cyan'} style={{ fontSize: 10, padding: '0 4px' }}>
            {r.vehicle_type === 'truck' ? 'Truck' : 'Trailer'}
          </Tag>
        </Space>
      ),
    },
    {
      title: 'Make',
      dataIndex: 'make',
      key: 'make',
      width: 110,
      render: t => <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{t}</Text>,
    },
    {
      title: 'Type',
      dataIndex: 'type',
      key: 'type',
      width: 110,
      render: (v, r) => <Tag color={TYPE_COLORS[v]}>{r.type_label}</Tag>,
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
      dataIndex: 'workshop',
      key: 'workshop',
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
      title: 'Days',
      dataIndex: 'days',
      key: 'days',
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
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>Daily Maintenance Report</Title>
        </Space>
        <Space>
          <Button onClick={() => setSelectedDate(d => d.subtract(1, 'day'))} style={{ borderColor: colors.border, color: colors.textSecondary }}>← Prev</Button>
          <DatePicker
            value={selectedDate}
            onChange={d => d && setSelectedDate(d)}
            format="DD/MM/YYYY"
            allowClear={false}
            style={{ borderColor: colors.border }}
          />
          <Button onClick={() => setSelectedDate(d => { const next = d.add(1, 'day'); return next.isAfter(dayjs(), 'day') ? d : next; })} style={{ borderColor: colors.border, color: colors.textSecondary }}>Next →</Button>
          <Button icon={<ReloadOutlined />} onClick={() => load(selectedDate)} loading={loading} />
          {D && (
            <Button icon={<DownloadOutlined />} onClick={() => {
              const wb = XLSX.utils.book_new();
              const rows = [['Repair ID','Vehicle','Type','Type Label','Description','Workshop','VOR Date','Fix Date','Days'],
                ...(D.records || []).map(r => [r.repair_id, r.vehicle, r.vehicle_type, r.type_label, r.description, r.workshop || '—', r.vor_date, r.fix_date || 'Active', r.days])];
              XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(rows), 'Active Maintenance');
              XLSX.writeFile(wb, `maintenance_daily_${D.date}.xlsx`);
            }}>Export Excel</Button>
          )}
        </Space>
      </Row>

      <Spin spinning={loading}>
        {D && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>

            {/* ── KPI row ─────────────────────────────────────────────────── */}
            <Row gutter={[12, 12]}>
              <Col xs={12} sm={8} lg={4}>
                <StatCard label="Total VOR" value={S.total_vor}
                  color={S.total_vor > 0 ? colors.error : colors.success} />
              </Col>
              <Col xs={12} sm={8} lg={4}>
                <StatCard label="Trucks VOR" value={S.trucks_vor}
                  color={S.trucks_vor > 0 ? colors.error : colors.success}
                  sub={`of ${S.total_vor} total`} />
              </Col>
              <Col xs={12} sm={8} lg={4}>
                <StatCard label="Trailers VOR" value={S.trailers_vor}
                  color={S.trailers_vor > 0 ? colors.amber : colors.success} />
              </Col>
              <Col xs={12} sm={8} lg={4}>
                <StatCard label="New Today" value={S.new_today}
                  color={S.new_today > 0 ? colors.amber : colors.textSecondary} />
              </Col>
              <Col xs={12} sm={8} lg={4}>
                <StatCard label="Fixed Today" value={S.fixed_today}
                  color={S.fixed_today > 0 ? colors.success : colors.textSecondary} />
              </Col>
            </Row>

            {/* ── Type breakdown ────────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: 0 } }}
            >
              <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}`, display: 'flex', gap: 8, alignItems: 'center' }}>
                <ToolOutlined style={{ color: colors.primary, fontSize: 13 }} />
                <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  Breakdown by Type
                </Text>
              </div>
              <div style={{ padding: '14px 20px' }}>
                <Row gutter={40}>
                  {(D.type_breakdown || []).map(t => (
                    <Col key={t.type} xs={24} sm={12} lg={8} xl={4} style={{ marginBottom: 4 }}>
                      <TypeBar label={t.label} count={t.count} total={total} color={TYPE_COLORS[t.type]} />
                    </Col>
                  ))}
                </Row>
              </div>
            </Card>

            {/* ── Active VOR table ──────────────────────────────────────── */}
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }}
              styles={{ body: { padding: 0 } }}
            >
              <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}`, display: 'flex', gap: 8, alignItems: 'center' }}>
                <CarOutlined style={{ color: colors.primary, fontSize: 13 }} />
                <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                  Active VOR Records — {selectedDate.format('DD/MM/YYYY')}
                </Text>
                <Tag color="red" style={{ marginLeft: 4 }}>{D.records.length}</Tag>
              </div>
              <Table
                dataSource={(D.records || []).map((r, i) => ({ ...r, key: i }))}
                columns={columns}
                size="small"
                pagination={false}
                scroll={{ x: 900 }}
                style={{ borderRadius: 0 }}
                locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No active VOR records for this date.</Text> }}
              />
            </Card>

          </Space>
        )}
      </Spin>
    </div>
  );
};

export default DailyMaintenanceReport;
