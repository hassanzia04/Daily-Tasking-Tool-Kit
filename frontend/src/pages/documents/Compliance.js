import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { Table, Segmented, Select, Input, Switch, Space, Button, Tag, Tooltip, Popconfirm, Row, Col, Modal, message } from 'antd';
import { FileExcelOutlined, MailOutlined, EyeOutlined, SendOutlined, ReloadOutlined } from '@ant-design/icons';
import * as XLSX from 'xlsx';
import dayjs from 'dayjs';
import api from '../../api/axios';
import { openDocument, blobErrorText, getComplianceSettings, setTripCheck } from '../../api/documents';
import { fetchAllPages } from '../../api/pagination';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import AssetDocumentsModal from '../../components/AssetDocumentsModal';
import { colors } from '../../theme';

// Cell look per status
const CELL = {
  valid: { bg: '#10B98126', fg: '#34D399', label: 'Valid' },
  no_expiry: { bg: '#10B98126', fg: '#34D399', label: 'Valid' },
  expiring: { bg: '#F59E0B2e', fg: '#FBBF24', label: 'Expiring' },
  expired: { bg: '#EF444433', fg: '#F87171', label: 'Expired' },
  invalid: { bg: '#EF444433', fg: '#F87171', label: 'No accepted category' },
  missing: { bg: 'transparent', fg: '#F87171', label: 'Missing', dashed: true },
  not_held: { bg: 'transparent', fg: colors.textSecondary, label: 'Not held (optional)' },
  na: { bg: 'transparent', fg: '#4B5563', label: 'Not required' },
};

const KINDS = [
  { value: 'truck', label: 'Trucks' },
  { value: 'trailer', label: 'Trailers' },
  { value: 'driver', label: 'Drivers' },
];

const Tile = ({ label, value, color, active, onClick }) => (
  <div onClick={onClick} style={{
    background: colors.bgContainer, borderRadius: 8, padding: '12px 16px', cursor: onClick ? 'pointer' : 'default',
    border: `1px solid ${active ? color : colors.border}`,
  }}>
    <div style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em' }}>{label}</div>
    <div style={{ color, fontSize: 26, fontWeight: 700 }}>{value}</div>
  </div>
);

const Compliance = () => {
  const { isHod, departments: myDepartments } = useAccess();
  const [kind, setKind] = useState('truck');
  const [department, setDepartment] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [data, setData] = useState({ types: [], rows: [], summary: {} });
  const [loading, setLoading] = useState(true);
  const [onlyProblems, setOnlyProblems] = useState(false);
  const [focus, setFocus] = useState(null);   // 'expired' | 'expiring' | 'missing'
  const [q, setQ] = useState('');
  const [assetModal, setAssetModal] = useState(null);
  const [sending, setSending] = useState(false);
  const [tripCheck, setTripCheckState] = useState(null);

  useEffect(() => { getComplianceSettings().then((r) => setTripCheckState(r.data.trip_check)).catch(() => {}); }, []);

  const changeTripCheck = async (value) => {
    try {
      const res = await setTripCheck(value);
      setTripCheckState(res.data.trip_check);
      message.success({ off: 'Trip check turned off', warn: 'Trips now save with a warning', block: 'Trips with expired or missing documents are now blocked' }[value]);
    } catch (err) {
      message.error(errorText(err, 'Failed to change the trip check'));
    }
  };

  useEffect(() => { fetchAllPages('/core/departments/').then(setDepartments).catch(() => {}); }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/documents/dashboard/', { params: { kind, ...(department ? { department } : {}) } });
      setData(res.data);
    } catch (err) {
      message.error(errorText(err, 'Failed to load compliance'));
    } finally {
      setLoading(false);
    }
  }, [kind, department]);

  useEffect(() => { load(); }, [load]);

  const matches = (status) => {
    if (focus === 'expired') return ['expired', 'invalid'].includes(status);
    if (focus === 'expiring') return status === 'expiring';
    if (focus === 'missing') return status === 'missing';
    return false;
  };

  const rows = useMemo(() => data.rows
    .filter((r) => !onlyProblems || r.worst < 2)
    .filter((r) => !focus || Object.values(r.cells).some((c) => matches(c.status)))
    .filter((r) => !q || [r.label, r.owner_name, r.owner_phone].some((v) => v && v.toLowerCase().includes(q.toLowerCase())))
    .sort((a, b) => a.worst - b.worst || a.label.localeCompare(b.label)),
  [data, onlyProblems, focus, q]); // eslint-disable-line

  const openDoc = async (id) => {
    try {
      await openDocument(id);
    } catch (err) {
      message.error(await blobErrorText(err, 'Could not open the document'));
    }
  };

  // Digest: preview / send for the selected (or only) department
  const digestDept = department || (departments.length === 1 ? departments[0].id : null);

  const previewDigest = async () => {
    try {
      const res = await api.get('/documents/digest/', { params: { department: digestDept }, responseType: 'blob' });
      window.open(URL.createObjectURL(res.data), '_blank', 'noopener');
    } catch (err) {
      message.error(await blobErrorText(err, 'Preview failed'));
    }
  };

  const sendDigest = async () => {
    setSending(true);
    try {
      const res = await api.post('/documents/digest/', { department: digestDept });
      message.success(res.data.detail);
    } catch (err) {
      message.error(errorText(err, 'Sending failed'), 6);
    } finally {
      setSending(false);
    }
  };

  const exportExcel = () => {
    const out = rows.map((r) => {
      const line = { [kind === 'driver' ? 'Driver' : 'Vehicle']: r.label, Department: r.department, OPAL: r.opal ? 'Yes' : '' };
      if (showOwner) {
        line['Owner/Driver'] = r.owner_name || '';
        line['Phone Number'] = r.owner_phone || '';
      }
      data.types.forEach((t) => {
        const c = r.cells[t.id];
        if (!c) return;
        const meta = CELL[c.status];
        line[t.name] = c.expiry_date ? `${meta.label} ${dayjs(c.expiry_date).format('DD/MM/YYYY')}` : meta.label;
      });
      return line;
    });
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(out), 'Compliance');
    XLSX.writeFile(wb, `compliance_${kind}_${dayjs().format('YYYY-MM-DD')}.xlsx`);
  };

  const renderCell = (cell) => {
    if (!cell) return null;
    const meta = CELL[cell.status] || CELL.na;
    const dim = focus && !matches(cell.status);
    const text = cell.status === 'na' ? '—'
      : cell.expiry_date ? dayjs(cell.expiry_date).format('DD/MM/YY')
        : cell.status === 'missing' ? 'Missing' : cell.status === 'not_held' ? '—' : meta.label;
    const days = cell.expiry_date ? dayjs(cell.expiry_date).diff(dayjs().startOf('day'), 'day') : null;
    const tip = [meta.label, cell.number, days !== null && (days < 0 ? `expired ${-days} days ago` : `${days} days left`)]
      .filter(Boolean).join(' · ');
    return (
      <Tooltip title={tip}>
        <div
          onClick={cell.document ? () => openDoc(cell.document) : undefined}
          style={{
            background: meta.bg, color: meta.fg, borderRadius: 4, padding: '3px 6px', textAlign: 'center',
            fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap', cursor: cell.document ? 'pointer' : 'default',
            border: meta.dashed ? `1px dashed ${meta.fg}` : '1px solid transparent', opacity: dim ? 0.25 : 1,
          }}
        >
          {text}
        </div>
      </Tooltip>
    );
  };

  // Owner/Driver columns for trucks and trailers in departments that record them
  const showOwner = kind !== 'driver' && !!data.owner_details;
  const OWNER_WIDTH = 150 + 130;
  const dash = <span style={{ color: colors.textSecondary }}>—</span>;

  const columns = [
    {
      title: kind === 'driver' ? 'Driver' : 'Vehicle',
      dataIndex: 'label',
      fixed: 'left',
      width: 190,
      render: (t, r) => (
        <div style={{ cursor: 'pointer' }} onClick={() => setAssetModal({
          title: `${t} — Documents`,
          assets: r.kind === 'driver' ? { drivers: [r.id] } : { vehicles: [r.id] },
        })}>
          <div style={{ color: colors.textPrimary, fontWeight: 600 }}>
            <span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: '50%', marginRight: 6,
              background: r.worst === 0 ? '#EF4444' : r.worst === 1 ? '#F59E0B' : '#10B981' }} />
            {t}
            {r.opal && <Tag color="gold" style={{ marginLeft: 6, fontSize: 10 }}>OPAL</Tag>}
          </div>
          <div style={{ color: colors.textSecondary, fontSize: 11 }}>{r.department}</div>
        </div>
      ),
    },
    ...(showOwner ? [
      {
        title: <span style={{ fontSize: 11 }}>Owner/Driver</span>,
        dataIndex: 'owner_name',
        width: 150,
        render: (t) => (t ? <span style={{ color: colors.textPrimary, fontSize: 12 }}>{t}</span> : dash),
      },
      {
        title: <span style={{ fontSize: 11 }}>Phone Number</span>,
        dataIndex: 'owner_phone',
        width: 130,
        render: (t) => (t ? <span style={{ color: colors.textPrimary, fontSize: 12, whiteSpace: 'nowrap' }}>{t}</span> : dash),
      },
    ] : []),
    ...data.types.map((t) => ({
      title: <Tooltip title={t.opal_only ? 'OPAL only' : 'Required for all'}>
        <span style={{ fontSize: 11 }}>{t.name}{t.opal_only ? ' ◆' : ''}</span>
      </Tooltip>,
      key: t.id,
      width: 112,
      align: 'center',
      render: (_, r) => renderCell(r.cells[t.id]),
    })),
  ];

  const s = data.summary;
  const showDepartments = departments.length > 1 || (myDepartments || []).length > 1;

  return (
    <>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }} gutter={[8, 8]}>
        <Col>
          <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
            DOCUMENT COMPLIANCE
          </span>
        </Col>
        <Col>
          <Space wrap>
            {tripCheck && (
              <Space size={6}>
                <span style={{ color: colors.textSecondary, fontSize: 12 }}>Trip check</span>
                {isHod ? (
                  <Segmented size="small" value={tripCheck} onChange={(v) => Modal.confirm({
                      title: { off: 'Turn the trip check off?', warn: 'Warn only?', block: 'Block trips?' }[v],
                      content: {
                        off: 'Trips will be saved without looking at documents.',
                        warn: 'Trips with expired or missing documents are saved, with a warning on the trip.',
                        block: 'Trips with expired or missing documents (types marked “blocks trips”) cannot be saved without a one-trip HOD override.',
                      }[v],
                      onOk: () => changeTripCheck(v),
                    })}
                    options={[{ value: 'off', label: 'Off' }, { value: 'warn', label: 'Warn' }, { value: 'block', label: 'Block' }]} />
                ) : (
                  <Tag color={{ off: 'default', warn: 'gold', block: 'red' }[tripCheck]}>
                    {{ off: 'Off', warn: 'Warn only', block: 'Blocking' }[tripCheck]}
                  </Tag>
                )}
              </Space>
            )}
            <Segmented value={kind} onChange={(v) => { setKind(v); setFocus(null); }} options={KINDS} />
            {showDepartments && (
              <Select allowClear placeholder="All departments" style={{ width: 190 }} value={department}
                onChange={(v) => setDepartment(v ?? null)}
                options={departments.map((d) => ({ value: d.id, label: d.name }))} />
            )}
            <Button icon={<ReloadOutlined />} onClick={load} />
          </Space>
        </Col>
      </Row>

      <Row gutter={[10, 10]} style={{ marginBottom: 14 }}>
        <Col xs={12} md={4}><Tile label={kind === 'driver' ? 'Drivers' : 'Vehicles'} value={s.assets ?? '—'} color={colors.textPrimary}
          active={!focus} onClick={() => setFocus(null)} /></Col>
        <Col xs={12} md={5}><Tile label="Fully in date" value={s.compliant ?? '—'} color="#34D399" /></Col>
        <Col xs={8} md={5}><Tile label="Expired" value={s.expired ?? '—'} color="#F87171"
          active={focus === 'expired'} onClick={() => setFocus(focus === 'expired' ? null : 'expired')} /></Col>
        <Col xs={8} md={5}><Tile label="Expiring soon" value={s.expiring ?? '—'} color="#FBBF24"
          active={focus === 'expiring'} onClick={() => setFocus(focus === 'expiring' ? null : 'expiring')} /></Col>
        <Col xs={8} md={5}><Tile label="Missing" value={s.missing ?? '—'} color={colors.textSecondary}
          active={focus === 'missing'} onClick={() => setFocus(focus === 'missing' ? null : 'missing')} /></Col>
      </Row>

      <Row justify="space-between" align="middle" style={{ marginBottom: 10 }} gutter={[8, 8]}>
        <Col>
          <Space wrap>
            <Input.Search allowClear placeholder={kind === 'driver' ? 'Search driver' : data.owner_details ? 'Search plate or owner' : 'Search plate'}
              style={{ width: 200 }} onChange={(e) => setQ(e.target.value)} />
            <Space size={6}>
              <Switch size="small" checked={onlyProblems} onChange={setOnlyProblems} />
              <span style={{ color: colors.textSecondary, fontSize: 12 }}>Only with problems</span>
            </Space>
            <span style={{ color: colors.textSecondary, fontSize: 12 }}>◆ OPAL only · click a date to open the document · click a name for its documents</span>
          </Space>
        </Col>
        <Col>
          <Space wrap>
            <Button icon={<FileExcelOutlined />} onClick={exportExcel} disabled={!rows.length}>Excel</Button>
            <Tooltip title={digestDept ? null : 'Choose a department'}>
              <Button icon={<EyeOutlined />} onClick={previewDigest} disabled={!digestDept}>Digest preview</Button>
            </Tooltip>
            {isHod && (
              <Popconfirm title="Email this department's expiry digest now?" onConfirm={sendDigest} disabled={!digestDept}>
                <Button icon={<SendOutlined />} loading={sending} disabled={!digestDept}>
                  <MailOutlined /> Send digest
                </Button>
              </Popconfirm>
            )}
          </Space>
        </Col>
      </Row>

      <Table
        columns={columns}
        dataSource={rows}
        rowKey={(r) => `${r.kind}-${r.id}`}
        loading={loading}
        size="small"
        scroll={{ x: 190 + (showOwner ? OWNER_WIDTH : 0) + data.types.length * 112 }}
        pagination={{ pageSize: 50, showTotal: (t) => `${t} ${kind === 'driver' ? 'drivers' : 'vehicles'}`, showSizeChanger: false }}
      />

      <AssetDocumentsModal
        open={!!assetModal}
        title={assetModal?.title}
        assets={assetModal?.assets}
        onClose={() => setAssetModal(null)}
      />
    </>
  );
};

export default Compliance;
