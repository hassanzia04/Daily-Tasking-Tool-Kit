import React, { useState, useEffect, useCallback } from 'react';
import {
  Row, Card, Table, Tag, Typography, Space, Button, Spin, DatePicker,
  InputNumber, Modal, Switch, Tooltip, message, Alert, Tabs,
} from 'antd';
import {
  ArrowLeftOutlined, ReloadOutlined, DownloadOutlined, AimOutlined,
  LockOutlined, TeamOutlined, SaveOutlined, CalendarOutlined, FundOutlined, LineChartOutlined,
} from '@ant-design/icons';
import * as XLSX from 'xlsx';
import dayjs from 'dayjs';
import { useNavigate } from 'react-router-dom';
import {
  getKpiReport, saveKpiActuals, getKpiTargets, saveKpiTargets, getKpiAccess, setKpiAccess, getKpiYear,
} from '../../api/kpis';
import { useAccess } from '../../context/AuthContext';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';
import { colors } from '../../theme';
import KpiCharts from './KpiCharts';
import YearToDate, { YearControls } from './KpiYear';

const { Text, Title } = Typography;

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const fmt = (v) => (v === null || v === undefined
  ? '—'
  : `OMR ${Number(v).toLocaleString('en-US', { minimumFractionDigits: 3, maximumFractionDigits: 3 })}`);

const moneyInput = {
  min: 0,
  precision: 3,
  formatter: (v) => (v === '' || v === undefined || v === null ? '' : `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',')),
  parser: (v) => (v || '').replace(/,/g, ''),
};

const pct = (value, target) => (value === null || value === undefined || !target ? null : (value / target) * 100);

// Revenue: higher is better. Cost: staying at or under the target is good.
const pctColor = (p, kind) => {
  if (p === null) return colors.textSecondary;
  if (kind === 'cost') return p <= 100 ? colors.success : colors.error;
  return p >= 100 ? colors.success : p >= 90 ? colors.amber : colors.error;
};

const PctText = ({ value, target, kind }) => {
  const p = pct(value, target);
  return (
    <Text style={{ color: pctColor(p, kind), fontWeight: 700, fontFamily: 'monospace' }}>
      {p === null ? '—' : `${p.toFixed(1)}%`}
    </Text>
  );
};

const Variance = ({ value, target, kind }) => {
  if (value === null || value === undefined || target === null || target === undefined) {
    return <Text style={{ color: colors.textSecondary }}>—</Text>;
  }
  const diff = value - target;
  const good = kind === 'cost' ? diff <= 0 : diff >= 0;
  const label = kind === 'cost'
    ? (diff <= 0 ? 'under' : 'over')
    : (diff >= 0 ? 'above' : 'below');
  return (
    <Space direction="vertical" size={0}>
      <Text style={{ color: good ? colors.success : colors.error, fontWeight: 700, fontFamily: 'monospace' }}>
        {diff >= 0 ? '+' : '−'}{fmt(Math.abs(diff)).replace('OMR ', '')}
      </Text>
      <Text style={{ color: colors.textSecondary, fontSize: 11 }}>{label} target</Text>
    </Space>
  );
};

const cardStyle = { background: colors.bgContainer, border: `1px solid ${colors.border}`, borderRadius: 8 };

const SectionHeader = ({ icon, children, extra }) => (
  <div style={{ padding: '10px 16px', borderBottom: `1px solid ${colors.border}`, display: 'flex', gap: 8, alignItems: 'center' }}>
    {icon}
    <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.06em', flex: 1 }}>
      {children}
    </Text>
    {extra}
  </div>
);

// ── Yearly targets (HOD) ───────────────────────────────────────────────────
const TargetsModal = ({ open, onClose, onSaved, initialYear }) => {
  const [year, setYear] = useState(initialYear);
  const [data, setData] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async (y) => {
    setLoading(true);
    try {
      const res = await getKpiTargets(y);
      setData(res.data);
      setDirty(false);
    } catch (err) {
      message.error(err.response?.data?.error || 'Could not load targets.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      setYear(initialYear);
      load(initialYear);
    }
  }, [open, initialYear, load]);

  const confirmDiscard = (then) => {
    if (!dirty) return then();
    Modal.confirm({
      title: 'Unsaved targets',
      content: 'Your target changes will be lost.',
      okText: 'Discard changes',
      okButtonProps: { danger: true },
      cancelText: 'Keep editing',
      onOk: then,
    });
  };

  const setValue = (month, key, value) => {
    setData((d) => ({
      ...d,
      months: d.months.map((m) => (m.month === month ? { ...m, [key]: value ?? null } : m)),
    }));
    setDirty(true);
  };

  const fillRow = (key) => {
    const jan = data.months[0][key];
    setData((d) => ({ ...d, months: d.months.map((m) => ({ ...m, [key]: jan })) }));
    setDirty(true);
  };

  const save = async () => {
    setSaving(true);
    try {
      const res = await saveKpiTargets({ year, months: data.months });
      setData(res.data);
      setDirty(false);
      message.success(`Targets for ${year} saved.`);
      onSaved();
    } catch (err) {
      message.error(err.response?.data?.error || 'Could not save targets.');
    } finally {
      setSaving(false);
    }
  };

  const columns = [
    {
      title: 'KPI',
      dataIndex: 'label',
      fixed: 'left',
      width: 210,
      render: (label, row) => (
        <Space direction="vertical" size={0}>
          <Text style={{ color: colors.textPrimary, fontWeight: 600 }}>{label}</Text>
          <Button type="link" size="small" style={{ padding: 0, height: 'auto', fontSize: 11 }}
            onClick={() => fillRow(row.key)} disabled={data?.months[0][row.key] == null}>
            Copy Jan to every month
          </Button>
        </Space>
      ),
    },
    ...MONTHS.map((name, i) => ({
      title: name,
      key: name,
      width: 130,
      render: (_, row) => (
        <InputNumber {...moneyInput} size="small" style={{ width: '100%' }}
          value={data.months[i][row.key]}
          onChange={(v) => setValue(i + 1, row.key, v)} />
      ),
    })),
  ];

  return (
    <Modal
      open={open}
      title={<Space><AimOutlined />KPI targets</Space>}
      width={1200}
      onCancel={() => confirmDiscard(onClose)}
      footer={[
        <Button key="close" onClick={() => confirmDiscard(onClose)}>Close</Button>,
        <Button key="save" type="primary" icon={<SaveOutlined />} loading={saving} disabled={!dirty} onClick={save}>
          Save {year} targets
        </Button>,
      ]}
    >
      <Space style={{ marginBottom: 12 }}>
        <Text style={{ color: colors.textSecondary }}>Year</Text>
        <DatePicker
          picker="year"
          allowClear={false}
          value={dayjs(`${year}-01-01`)}
          onChange={(d) => d && confirmDiscard(() => { setYear(d.year()); load(d.year()); })}
        />
        <Text style={{ color: colors.textSecondary, fontSize: 12 }}>
          Monthly targets in OMR. Leave a month blank if there is no target.
        </Text>
      </Space>
      <Spin spinning={loading}>
        {data && (
          <Table
            dataSource={data.kpis.map((k) => ({ ...k, key: k.key }))}
            columns={columns}
            pagination={false}
            size="small"
            scroll={{ x: 210 + 12 * 130 }}
          />
        )}
      </Spin>
    </Modal>
  );
};

// ── Who sees the report (HOD) ──────────────────────────────────────────────
const ROLE_LABELS = { hod: 'HOD', management: 'Management', operations: 'Operations' };

const AccessModal = ({ open, onClose }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(null);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    getKpiAccess()
      .then((res) => setRows(res.data))
      .catch((err) => message.error(err.response?.data?.error || 'Could not load users.'))
      .finally(() => setLoading(false));
  }, [open]);

  const toggle = async (row, value) => {
    setBusy(row.id);
    try {
      const res = await setKpiAccess(row.id, value);
      setRows(res.data);
      message.success(`${row.full_name} ${value ? 'can now see' : 'no longer sees'} the KPI report.`);
    } catch (err) {
      message.error(err.response?.data?.error || 'Could not change access.');
    } finally {
      setBusy(null);
    }
  };

  const columns = [
    {
      title: 'User',
      dataIndex: 'full_name',
      render: (name, r) => (
        <Space direction="vertical" size={0}>
          <Text style={{ color: colors.textPrimary, fontWeight: 600 }}>{name}</Text>
          <Text style={{ color: colors.textSecondary, fontSize: 11 }}>{r.username}</Text>
        </Space>
      ),
    },
    { title: 'Role', dataIndex: 'role', width: 130, render: (r) => ROLE_LABELS[r] || r },
    {
      title: 'Can see KPIs',
      key: 'access',
      width: 170,
      render: (_, r) => {
        if (r.is_hod && r.eligible) return <Tag color="gold">Always (HOD)</Tag>;
        if (!r.eligible) {
          return (
            <Tooltip title="Limited to some departments. The KPI report shows every department's revenue, so give them all departments first (Admin page).">
              <Space><Switch size="small" checked={false} disabled /><Text style={{ color: colors.textSecondary, fontSize: 11 }}>Some departments only</Text></Space>
            </Tooltip>
          );
        }
        return <Switch size="small" checked={r.kpi_access} loading={busy === r.id} onChange={(v) => toggle(r, v)} />;
      },
    },
  ];

  return (
    <Modal
      open={open}
      title={<Space><TeamOutlined />Who can see the KPI report</Space>}
      width={620}
      onCancel={onClose}
      footer={<Button onClick={onClose}>Close</Button>}
    >
      <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block', marginBottom: 12 }}>
        Everyone ticked here can see the report and fill in the actual figures. Only HOD sets targets.
      </Text>
      <Table
        dataSource={rows.map((r) => ({ ...r, key: r.id }))}
        columns={columns}
        loading={loading}
        pagination={false}
        size="small"
        scroll={{ y: 420 }}
      />
    </Modal>
  );
};

// ── Main component ─────────────────────────────────────────────────────────
const KpiReport = () => {
  const navigate = useNavigate();
  const { canManageKpis } = useAccess();
  const [month, setMonth] = useState(dayjs());
  const [data, setData] = useState(null);
  const [actuals, setActuals] = useState({});
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [targetsOpen, setTargetsOpen] = useState(false);
  const [accessOpen, setAccessOpen] = useState(false);
  const [tab, setTab] = useState('month');
  // Year to Date and Charts share one year view; null through = last finished month
  const [year, setYear] = useState(dayjs().year());
  const [through, setThrough] = useState(null);
  const [yearData, setYearData] = useState(null);
  const [yearLoading, setYearLoading] = useState(false);
  const [yearStale, setYearStale] = useState(true);

  useUnsavedWarning(dirty, 'Your actual figures have not been saved.');

  const apply = (report) => {
    setData(report);
    setActuals(Object.fromEntries(report.kpis.map((k) => [k.key, k.actual])));
    setDirty(false);
  };

  const load = useCallback(async (m) => {
    setLoading(true);
    try {
      apply((await getKpiReport(m.format('YYYY-MM'))).data);
    } catch (err) {
      setData(null);
      message.error(err.response?.data?.error || 'Could not load the KPI report.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(month); }, [month, load]);

  const loadYear = useCallback(async (y, t) => {
    setYearLoading(true);
    try {
      setYearData((await getKpiYear(y, t)).data);
      setYearStale(false);
    } catch (err) {
      message.error(err.response?.data?.error || 'Could not load the year figures.');
    } finally {
      setYearLoading(false);
    }
  }, []);

  useEffect(() => {
    if (tab !== 'month' && yearStale) loadYear(year, through);
  }, [tab, year, through, yearStale, loadYear]);

  const changeYear = (y) => { setYear(y); setThrough(null); setYearStale(true); };
  const changeThrough = (t) => { setThrough(t); setYearStale(true); };

  const changeMonth = (next) => {
    if (!dirty) return setMonth(next);
    Modal.confirm({
      title: 'Unsaved Changes',
      content: 'Your actual figures have not been saved.',
      okText: 'Discard changes',
      okButtonProps: { danger: true },
      cancelText: 'Stay',
      onOk: () => setMonth(next),
    });
  };

  const save = async () => {
    setSaving(true);
    try {
      apply((await saveKpiActuals({ month: month.format('YYYY-MM'), ...actuals })).data);
      setYearStale(true);
      message.success('Actual figures saved.');
    } catch (err) {
      message.error(err.response?.data?.error || 'Could not save actual figures.');
    } finally {
      setSaving(false);
    }
  };

  const exportExcel = () => {
    const rows = [
      ['KPI', 'Target (OMR)', 'Estimated Achieved (OMR)', 'Estimated % of Target',
        'Actual (OMR)', 'Actual − Target (OMR)', 'Actual % of Target'],
      ...data.kpis.map((k) => {
        const actual = actuals[k.key];
        const ep = pct(k.estimated, k.target);
        const ap = pct(actual, k.target);
        return [
          k.label, k.target ?? '', k.has_estimate ? k.estimated : 'n/a',
          ep === null ? '' : Number(ep.toFixed(1)),
          actual ?? '', actual != null && k.target != null ? Number((actual - k.target).toFixed(3)) : '',
          ap === null ? '' : Number(ap.toFixed(1)),
        ];
      }),
    ];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(rows), 'KPIs');
    XLSX.writeFile(wb, `kpis_${month.format('YYYY-MM')}.xlsx`);
  };

  const columns = [
    {
      title: 'KPI',
      dataIndex: 'label',
      width: 230,
      render: (label, k) => (
        <Space direction="vertical" size={0}>
          <Text style={{ color: colors.textPrimary, fontWeight: 700 }}>{label}</Text>
          {k.kind === 'cost' && <Text style={{ color: colors.textSecondary, fontSize: 11 }}>lower is better</Text>}
        </Space>
      ),
    },
    {
      title: 'Target',
      dataIndex: 'target',
      width: 160,
      align: 'right',
      render: (v) => <Text style={{ fontFamily: 'monospace', color: v == null ? colors.textSecondary : colors.textPrimary }}>{v == null ? 'Not set' : fmt(v)}</Text>,
    },
    {
      title: (
        <Tooltip title="From the tracker: delivered trips by offloading date — the same revenue as the Monthly Operations Report.">
          <span>Estimated Achieved</span>
        </Tooltip>
      ),
      key: 'estimated',
      width: 190,
      align: 'right',
      render: (_, k) => (k.has_estimate ? (
        <Space direction="vertical" size={0} style={{ alignItems: 'flex-end' }}>
          <Text style={{ fontFamily: 'monospace', color: colors.primary, fontWeight: 600 }}>{fmt(k.estimated)}</Text>
          <PctText value={k.estimated} target={k.target} kind={k.kind} />
        </Space>
      ) : <Text style={{ color: colors.textSecondary, fontSize: 12 }}>Not in tracker</Text>),
    },
    {
      title: 'Actual',
      key: 'actual',
      width: 200,
      render: (_, k) => (
        <InputNumber
          {...moneyInput}
          addonBefore="OMR"
          style={{ width: '100%' }}
          placeholder="Enter actual"
          disabled={data?.is_future_month}
          value={actuals[k.key]}
          onChange={(v) => { setActuals((a) => ({ ...a, [k.key]: v ?? null })); setDirty(true); }}
        />
      ),
    },
    {
      title: 'Actual vs Target',
      key: 'variance',
      width: 160,
      align: 'right',
      render: (_, k) => <Variance value={actuals[k.key]} target={k.target} kind={k.kind} />,
    },
    {
      title: 'Achieved %',
      key: 'pct',
      width: 110,
      align: 'right',
      render: (_, k) => <PctText value={actuals[k.key]} target={k.target} kind={k.kind} />,
    },
  ];

  const monthTab = (
    <>
      <Space wrap style={{ marginBottom: 16 }}>
        <Button onClick={() => changeMonth(month.subtract(1, 'month'))}
          style={{ borderColor: colors.border, color: colors.textSecondary }}>← Prev</Button>
        <DatePicker
          picker="month"
          value={month}
          onChange={(m) => m && changeMonth(m)}
          format="MMM YYYY"
          allowClear={false}
          disabledDate={(d) => d && d.isAfter(dayjs(), 'month')}
        />
        <Button
          onClick={() => { const n = month.add(1, 'month'); if (!n.isAfter(dayjs(), 'month')) changeMonth(n); }}
          style={{ borderColor: colors.border, color: colors.textSecondary }}>Next →</Button>
        <Button icon={<ReloadOutlined />} onClick={() => changeMonth(month.clone())} loading={loading} />
        {data && <Button icon={<DownloadOutlined />} onClick={exportExcel}>Export Excel</Button>}
      </Space>

      <Spin spinning={loading}>
        {data && (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            {data.is_current_month && (
              <Alert
                type="info"
                showIcon
                message="This month is still running — the estimated figures are trips delivered so far."
              />
            )}
            {data.kpis.every((k) => k.target == null) && (
              <Alert
                type="warning"
                showIcon
                message={`No targets set for ${month.format('MMMM YYYY')}.`}
                description={canManageKpis ? 'Use Targets to set this year\'s monthly targets.' : 'HOD sets the targets for each year.'}
              />
            )}

            <Card style={cardStyle} styles={{ body: { padding: 0 } }}>
              <SectionHeader
                icon={<AimOutlined style={{ color: colors.primary, fontSize: 13 }} />}
                extra={(
                  <Button type="primary" icon={<SaveOutlined />} disabled={!dirty} loading={saving} onClick={save}>
                    Save actuals
                  </Button>
                )}
              >
                {month.format('MMMM YYYY')}
              </SectionHeader>
              <Table
                dataSource={data.kpis.map((k) => ({ ...k, key: k.key }))}
                columns={columns}
                pagination={false}
                size="middle"
                scroll={{ x: 1050 }}
              />
              <div style={{ padding: '10px 16px', borderTop: `1px solid ${colors.border}` }}>
                <Text style={{ color: colors.textSecondary, fontSize: 12 }}>
                  {data.actuals_updated_at
                    ? `Actuals last saved by ${data.actuals_updated_by || 'unknown'} on ${dayjs(data.actuals_updated_at).format('DD MMM YYYY, HH:mm')}.`
                    : 'No actual figures saved for this month yet.'}
                  {data.targets_updated_at && ` Targets set by ${data.targets_updated_by || 'unknown'} on ${dayjs(data.targets_updated_at).format('DD MMM YYYY')}.`}
                </Text>
              </div>
            </Card>
          </Space>
        )}
      </Spin>
    </>
  );

  // A refetch keeps the previous render, faded, instead of flashing a spinner
  const yearTab = (content) => (
    <>
      <YearControls
        year={year}
        data={yearData}
        loading={yearLoading}
        onYear={changeYear}
        onThrough={changeThrough}
        onReload={() => setYearStale(true)}
      />
      {yearData
        ? <div style={{ opacity: yearLoading ? 0.5 : 1, transition: 'opacity 0.15s' }}>{content(yearData)}</div>
        : <Spin spinning={yearLoading}><div style={{ minHeight: 200 }} /></Spin>}
    </>
  );

  return (
    <div style={{ maxWidth: 1200, margin: '0 auto' }}>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 12 }} gutter={[8, 8]}>
        <Space>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/reports')}
            style={{ color: colors.textSecondary, padding: 0 }} />
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>KPI Report</Title>
          <Tag icon={<LockOutlined />} color="gold">Confidential</Tag>
        </Space>
        {canManageKpis && (
          <Space wrap>
            <Button icon={<AimOutlined />} onClick={() => setTargetsOpen(true)}>Targets</Button>
            <Button icon={<TeamOutlined />} onClick={() => setAccessOpen(true)}>Access</Button>
          </Space>
        )}
      </Row>

      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          { key: 'month', label: <span><CalendarOutlined /> Month</span>, children: monthTab },
          { key: 'ytd', label: <span><FundOutlined /> Year to Date</span>, children: yearTab((d) => <YearToDate data={d} />) },
          { key: 'charts', label: <span><LineChartOutlined /> Charts</span>, children: yearTab((d) => <KpiCharts data={d} />) },
        ]}
      />

      {canManageKpis && (
        <>
          <TargetsModal
            open={targetsOpen}
            initialYear={tab === 'month' ? month.year() : year}
            onClose={() => setTargetsOpen(false)}
            // New targets only — unsaved actuals stay in their inputs
            onSaved={() => {
              setYearStale(true);
              getKpiReport(month.format('YYYY-MM')).then((res) => setData(res.data)).catch(() => {});
            }}
          />
          <AccessModal open={accessOpen} onClose={() => setAccessOpen(false)} />
        </>
      )}
    </div>
  );
};

export default KpiReport;
