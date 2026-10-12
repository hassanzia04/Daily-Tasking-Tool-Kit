import React from 'react';
import {
  Row, Col, Card, Table, Typography, Space, Button, DatePicker, Select, Progress, Tag,
} from 'antd';
import {
  DownloadOutlined, ReloadOutlined, CheckCircleFilled, WarningFilled, CloseCircleFilled,
} from '@ant-design/icons';
import * as XLSX from 'xlsx';
import dayjs from 'dayjs';
import { colors } from '../../theme';
import { MONTHS, SERIES, omr } from './KpiCharts';

const { Text } = Typography;

const pct = (value, target) => (value == null || !target ? null : (value / target) * 100);

// Status always comes with an icon and words, never colour alone
export const status = (p, kind) => {
  if (p === null) return null;
  if (kind === 'cost') {
    return p <= 100
      ? { color: colors.success, icon: <CheckCircleFilled />, text: 'Within budget' }
      : { color: colors.error, icon: <CloseCircleFilled />, text: 'Over budget' };
  }
  if (p >= 100) return { color: colors.success, icon: <CheckCircleFilled />, text: 'On target' };
  if (p >= 90) return { color: colors.amber, icon: <WarningFilled />, text: 'Slightly below' };
  return { color: colors.error, icon: <CloseCircleFilled />, text: 'Below target' };
};

const monthList = (nums) => nums.map((m) => MONTHS[m - 1]).join(', ');

// ── Year + "accumulate through" picker and the year's Excel export ─────────
export const YearControls = ({ year, data, loading, onYear, onThrough, onReload }) => {
  const today = dayjs();
  const lastSelectable = year < today.year() ? 12 : year === today.year() ? today.month() + 1 : 12;
  return (
    <Space wrap style={{ marginBottom: 16 }}>
      <Text style={{ color: colors.textSecondary }}>Year</Text>
      <DatePicker
        picker="year"
        allowClear={false}
        value={dayjs(`${year}-01-01`)}
        onChange={(d) => d && onYear(d.year())}
        disabledDate={(d) => d && d.year() > today.year() + 1}
      />
      <Text style={{ color: colors.textSecondary }}>January to</Text>
      <Select
        style={{ width: 170 }}
        value={data?.through}
        onChange={onThrough}
        options={MONTHS.map((name, i) => ({
          value: i + 1,
          label: year === today.year() && i === today.month() ? `${name} (in progress)` : name,
          disabled: i + 1 > lastSelectable,
        }))}
      />
      <Button icon={<ReloadOutlined />} onClick={onReload} loading={loading} />
      <Button icon={<DownloadOutlined />} disabled={!data} onClick={() => exportYearExcel(data)}>
        Export {year} Excel
      </Button>
    </Space>
  );
};

export const exportYearExcel = (data) => {
  const through = MONTHS[data.through - 1];
  const num = (v) => (v == null ? '' : v);
  const p1 = (v) => (v == null ? '' : Number(v.toFixed(1)));

  const summary = [
    [`KPIs ${data.year} — accumulated January to ${through}`],
    [],
    ['KPI', 'Target (OMR)', 'Estimated Achieved (OMR)', 'Estimated % of Target', 'Actual (OMR)',
      'Actual − Target (OMR)', 'Actual % of Target', 'Annual Target (OMR)', 'Actual % of Annual Target',
      'Months without actual'],
    ...data.kpis.map((k) => [
      k.label,
      num(k.ytd.target),
      k.has_estimate ? num(k.ytd.estimated) : 'n/a',
      p1(pct(k.ytd.estimated, k.ytd.target)),
      num(k.ytd.actual),
      k.ytd.actual != null && k.ytd.target != null ? Number((k.ytd.actual - k.ytd.target).toFixed(3)) : '',
      p1(pct(k.ytd.actual, k.ytd.target)),
      num(k.annual_target),
      p1(pct(k.ytd.actual, k.annual_target)),
      monthList(k.ytd.months_without_actual),
    ]),
  ];

  const sum = (vals) => (vals.some((v) => v != null) ? vals.reduce((a, v) => a + (v || 0), 0) : '');
  const monthly = [
    [`KPIs ${data.year} — by month (OMR)`],
    [],
    ['KPI', 'Figure', ...MONTHS, 'Year total'],
  ];
  data.kpis.forEach((k) => {
    const measures = [['Target', 'target'], ...(k.has_estimate ? [['Estimated', 'estimated']] : []), ['Actual', 'actual']];
    measures.forEach(([label, key], i) => {
      const vals = k.months.map((m) => m[key]);
      monthly.push([i === 0 ? k.label : '', label, ...vals.map(num), sum(vals)]);
    });
  });

  const wb = XLSX.utils.book_new();
  const ws1 = XLSX.utils.aoa_to_sheet(summary);
  ws1['!cols'] = [{ wch: 28 }, ...Array(9).fill({ wch: 18 })];
  XLSX.utils.book_append_sheet(wb, ws1, 'Year to Date');
  const ws2 = XLSX.utils.aoa_to_sheet(monthly);
  ws2['!cols'] = [{ wch: 28 }, { wch: 11 }, ...Array(13).fill({ wch: 13 })];
  XLSX.utils.book_append_sheet(wb, ws2, 'By Month');
  XLSX.writeFile(wb, `kpis_${data.year}.xlsx`);
};

// ── Stat tile per KPI ──────────────────────────────────────────────────────
const KpiTile = ({ k }) => {
  const p = pct(k.ytd.actual, k.ytd.target);
  const st = status(p, k.kind);
  const annual = pct(k.ytd.actual, k.annual_target);
  const est = pct(k.ytd.estimated, k.ytd.target);
  return (
    <Card style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8, height: '100%' }}
      styles={{ body: { padding: '14px 16px' } }}>
      <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block' }}>{k.label}</Text>
      <Text style={{ color: colors.textPrimary, fontSize: 22, fontWeight: 600, display: 'block', lineHeight: 1.3 }}>
        {k.ytd.actual == null ? 'No actuals yet' : omr(k.ytd.actual)}
      </Text>
      <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block' }}>
        {k.ytd.target == null ? 'No target set' : `of ${omr(k.ytd.target)} target`}
      </Text>
      {st && (
        <Text style={{ color: st.color, fontSize: 12, fontWeight: 600, display: 'block', marginTop: 6 }}>
          {st.icon} {p.toFixed(1)}% · {st.text}
        </Text>
      )}
      {k.has_estimate && (
        <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block', marginTop: 4 }}>
          Tracker: {omr(k.ytd.estimated)}{est != null ? ` (${est.toFixed(1)}%)` : ''}
        </Text>
      )}
      {k.annual_target != null && (
        <div style={{ marginTop: 10 }}>
          <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
            {annual == null ? '0' : annual.toFixed(1)}% of {k.kind === 'cost' ? 'annual budget' : 'annual target'}
          </Text>
          <Progress
            percent={Math.min(100, annual || 0)}
            showInfo={false}
            size="small"
            strokeColor={SERIES.actual.color}
            trailColor="rgba(57, 135, 229, 0.18)"
            style={{ margin: 0 }}
          />
          <Text style={{ color: colors.textSecondary, fontSize: 11 }}>Year: {omr(k.annual_target)}</Text>
        </div>
      )}
      {k.ytd.months_without_actual.length > 0 && (
        <Tag color="warning" style={{ marginTop: 8, whiteSpace: 'normal' }}>
          <WarningFilled /> Actual missing: {monthList(k.ytd.months_without_actual)}
        </Tag>
      )}
    </Card>
  );
};

// ── The Year to Date tab ───────────────────────────────────────────────────
const YearToDate = ({ data }) => {
  const through = MONTHS[data.through - 1];
  const columns = [
    { title: 'KPI', dataIndex: 'label', width: 210, fixed: 'left', render: (t) => <Text strong>{t}</Text> },
    { title: 'Target', key: 't', align: 'right', render: (_, k) => omr(k.ytd.target) },
    {
      title: 'Estimated Achieved', key: 'e', align: 'right',
      render: (_, k) => (k.has_estimate ? omr(k.ytd.estimated) : <Text style={{ color: colors.textSecondary }}>Not in tracker</Text>),
    },
    { title: 'Actual', key: 'a', align: 'right', render: (_, k) => omr(k.ytd.actual) },
    {
      title: 'Actual − Target', key: 'v', align: 'right',
      render: (_, k) => {
        if (k.ytd.actual == null || k.ytd.target == null) return '—';
        const d = k.ytd.actual - k.ytd.target;
        const good = k.kind === 'cost' ? d <= 0 : d >= 0;
        return <Text style={{ color: good ? colors.success : colors.error }}>{d >= 0 ? '+' : '−'}{omr(Math.abs(d))}</Text>;
      },
    },
    {
      title: 'Achieved %', key: 'p', align: 'right',
      render: (_, k) => {
        const p = pct(k.ytd.actual, k.ytd.target);
        const st = status(p, k.kind);
        return st ? <Text style={{ color: st.color }}>{st.icon} {p.toFixed(1)}%</Text> : '—';
      },
    },
    { title: 'Annual Target', key: 'at', align: 'right', render: (_, k) => omr(k.annual_target) },
    {
      title: '% of Annual', key: 'ap', align: 'right',
      render: (_, k) => {
        const p = pct(k.ytd.actual, k.annual_target);
        return p == null ? '—' : `${p.toFixed(1)}%`;
      },
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Text style={{ color: colors.textSecondary, fontSize: 12 }}>
        Accumulated January to {through} {data.year}. Actuals cover only the months they have been entered for;
        estimates are delivered trips from the tracker.
      </Text>
      <Row gutter={[12, 12]}>
        {data.kpis.map((k) => (
          <Col key={k.key} flex="1 1 220px">
            <KpiTile k={k} />
          </Col>
        ))}
      </Row>
      <Card style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 }} styles={{ body: { padding: 0 } }}>
        <Table
          dataSource={data.kpis.map((k) => ({ ...k, key: k.key }))}
          columns={columns}
          pagination={false}
          size="middle"
          scroll={{ x: 1100 }}
        />
      </Card>
    </Space>
  );
};

export default YearToDate;
