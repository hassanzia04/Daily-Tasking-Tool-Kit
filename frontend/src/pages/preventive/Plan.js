import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import {
  Table, Button, Input, Select, Space, Tag, Tooltip, Switch, Popconfirm, Modal, Alert, message,
} from 'antd';
import {
  FileExcelOutlined, PlusOutlined, DashboardOutlined, WarningOutlined, ReloadOutlined,
  EditOutlined, InfoCircleOutlined, TeamOutlined, CheckOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { getPlan, exportPlan, setJobStatus, assignWorkshop, createReading } from '../../api/preventive';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';
import ServiceModal from './ServiceModal';
import ReadingModal from './ReadingModal';
import TruckDrawer from './TruckDrawer';
import KmInput from './KmInput';
import { STATUS, fmtDate, fmtKm, kmBasis } from './format';

const { Option } = Select;

const Plan = () => {
  const { canEdit, isWorkshop } = useAccess();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState([]);
  const [department, setDepartment] = useState();
  const [workshop, setWorkshop] = useState();
  const [showHistory, setShowHistory] = useState(() => {
    try { return localStorage.getItem('pm_show_history') !== 'false'; } catch { return true; }
  });
  const [exporting, setExporting] = useState(false);
  const [serviceModal, setServiceModal] = useState(null);   // { truck, record?, milestone? }
  const [readingTruck, setReadingTruck] = useState(null);
  const [drawerTruckId, setDrawerTruckId] = useState(null);
  const [selected, setSelected] = useState([]);
  const [assignOpen, setAssignOpen] = useState(false);
  const [assignTo, setAssignTo] = useState(null);
  // Quick km entry: one truck (clicked) or every truck ("Update km" mode)
  const [kmMode, setKmMode] = useState(false);
  const [kmEditId, setKmEditId] = useState(null);
  const [kmFocusId, setKmFocusId] = useState(null);
  const kmInputs = useRef({});
  const kmSaved = useRef(false);
  const registerKmInput = useCallback((id, el) => {
    if (el) kmInputs.current[id] = el; else delete kmInputs.current[id];
  }, []);

  const params = useMemo(() => ({
    department: department || undefined,
    workshop: workshop || undefined,
  }), [department, workshop]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getPlan(params);
      setData(res.data);
    } catch (err) {
      message.error(errorText(err, 'Failed to load the maintenance plan'));
    } finally {
      setLoading(false);
    }
  }, [params]);

  useEffect(() => { load(); }, [load]);

  const toggleHistory = (v) => {
    setShowHistory(v);
    try { localStorage.setItem('pm_show_history', String(v)); } catch { /* private mode */ }
  };

  const trucks = useMemo(() => {
    const rows = data?.trucks || [];
    const q = search.trim().toUpperCase().replace(/[^A-Z0-9]/g, '');
    return rows.filter(t =>
      (!q || t.reg_no.toUpperCase().replace(/[^A-Z0-9]/g, '').includes(q))
      && (!statusFilter.length || statusFilter.includes(t.status)));
  }, [data, search, statusFilter]);

  const counts = useMemo(() => {
    const c = {};
    (data?.trucks || []).forEach(t => { c[t.status] = (c[t.status] || 0) + 1; });
    return c;
  }, [data]);

  const handleExport = async () => {
    setExporting(true);
    try {
      await exportPlan({ ...params, status: statusFilter.join(',') || undefined });
    } catch {
      message.error('Export failed');
    } finally {
      setExporting(false);
    }
  };

  const toggleJob = async (truck, job, done) => {
    try {
      await setJobStatus({ job: job.id, vehicle: truck.id, done });
      message.success(`${job.name}: ${done ? 'Done' : 'Pending'} for ${truck.reg_no}`);
      load();
    } catch (err) {
      message.error(errorText(err));
    }
  };

  // Saved as a reading dated today. The row updates in place (no re-sorting
  // under the cursor); the full plan reloads when km entry ends.
  const saveKm = async (truck, km) => {
    const today = dayjs().format('YYYY-MM-DD');
    try {
      await createReading({ vehicle: truck.id, reading_date: today, odometer_km: km });
    } catch (err) {
      message.error(`${truck.reg_no}: ${errorText(err)}`);
      return false;
    }
    kmSaved.current = true;
    setData(d => ({
      ...d,
      trucks: d.trucks.map(t => {
        if (t.id !== truck.id) return t;
        const next = t.next_service && { ...t.next_service, remaining_km: t.next_service.due_km - km, projected_date: null };
        const remaining = next?.remaining_km;
        const status = t.status === 'no_plan' || remaining == null ? t.status
          : remaining < 0 ? 'overdue' : remaining <= d.due_soon_km ? 'due_soon' : 'ok';
        return {
          ...t, current_km: km, current_as_of: today, warning: '', ivms_km_since: null, ivms_direct: false,
          anchor: { kind: 'reading', date: today, km, label: 'Manual reading' },
          next_service: next, status,
        };
      }),
    }));
    return true;
  };

  // Km boxes in the order they appear on screen, whatever the table is sorted by
  const kmBoxesOnScreen = () => Object.entries(kmInputs.current).sort(([, a], [, b]) =>
    (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));

  useEffect(() => {
    if (!kmMode) return undefined;
    const frame = requestAnimationFrame(() => kmBoxesOnScreen()[0]?.[1].querySelector('input')?.focus());
    return () => cancelAnimationFrame(frame);
  }, [kmMode]);

  const nextKmTruck = (truck) => {
    if (!kmMode) {
      setKmEditId(null);
      if (kmSaved.current) {
        kmSaved.current = false;
        load();
      }
      return;
    }
    const boxes = kmBoxesOnScreen();
    const i = boxes.findIndex(([id]) => Number(id) === truck.id);
    const next = boxes[i + 1];
    if (next) {
      next[1].querySelector('input')?.focus();
      setKmFocusId(Number(next[0]));
    } else {
      message.success('Last truck — press Done to refresh the plan');
    }
  };

  const endKmEntry = () => {
    setKmMode(false);
    setKmEditId(null);
    setKmFocusId(null);
    if (kmSaved.current) {
      kmSaved.current = false;
      load();
    }
  };

  const handleAssign = async () => {
    try {
      await assignWorkshop(selected, assignTo);
      message.success(`Workshop updated for ${selected.length} truck(s)`);
      setAssignOpen(false);
      setSelected([]);
      load();
    } catch (err) {
      message.error(errorText(err));
    }
  };

  const canConfigure = !!data?.can_configure;

  const muted = { color: colors.textSecondary, fontSize: 11 };

  const baseColumns = [
    {
      title: 'Truck',
      key: 'truck',
      fixed: 'left',
      width: 150,
      sorter: (a, b) => a.reg_no.localeCompare(b.reg_no),
      render: (_, t) => (
        <div>
          <Button type="link" style={{ padding: 0, fontWeight: 700, height: 'auto' }}
            onClick={() => setDrawerTruckId(t.id)}>
            {t.reg_no}
          </Button>
          <div style={muted}>{t.make}{t.workshop_name ? ` · ${t.workshop_name}` : ''}</div>
        </div>
      ),
    },
    {
      title: 'Current km',
      key: 'current_km',
      width: 120,
      align: 'right',
      sorter: (a, b) => (a.current_km ?? -1) - (b.current_km ?? -1),
      render: (_, t) => {
        if (canEdit && (kmMode || kmEditId === t.id)) {
          return (
            <KmInput
              truck={t}
              registerRef={registerKmInput}
              autoFocus={kmEditId === t.id || kmFocusId === t.id}
              onSave={saveKm}
              onNext={nextKmTruck}
              onCancel={() => (kmMode ? endKmEntry() : setKmEditId(null))}
            />
          );
        }
        const display = (
          <>
            <span style={{ fontWeight: 600 }}>
              {t.warning && <WarningOutlined style={{ color: colors.amber, marginRight: 4 }} />}
              {fmtKm(t.current_km)}
              {canEdit && <EditOutlined style={{ color: colors.textSecondary, fontSize: 11, marginLeft: 6 }} />}
            </span>
            <div style={muted}>{t.current_as_of ? fmtDate(t.current_as_of) : ''}</div>
          </>
        );
        return (
          <Tooltip title={<div>{kmBasis(t)}{t.warning && t.anchor ? <div style={{ marginTop: 6 }}>{t.warning}</div> : null}
            {canEdit && <div style={{ marginTop: 6 }}>Click to enter today's dashboard km</div>}</div>}>
            {canEdit
              ? <div style={{ cursor: 'pointer' }} onClick={() => setKmEditId(t.id)}>{display}</div>
              : display}
          </Tooltip>
        );
      },
    },
    {
      title: 'Next Service',
      key: 'next',
      width: 160,
      render: (_, t) => t.next_service ? (
        <div>
          <span style={{ fontWeight: 600 }}>{t.next_service.label}</span>
          {t.next_service.tasks.map(name => <Tag key={name} style={{ marginLeft: 4 }} color="purple">{name}</Tag>)}
          <div style={muted}>at {fmtKm(t.next_service.due_km)} km</div>
        </div>
      ) : <span style={muted}>{t.status === 'no_plan' ? 'No service plan for this make' : '—'}</span>,
    },
    {
      title: 'Km to Go',
      key: 'remaining',
      width: 110,
      align: 'right',
      sorter: (a, b) => (a.next_service?.remaining_km ?? 1e9) - (b.next_service?.remaining_km ?? 1e9),
      render: (_, t) => {
        const r = t.next_service?.remaining_km;
        if (r === null || r === undefined) return <span style={muted}>—</span>;
        const color = r < 0 ? colors.error : r <= (data?.due_soon_km ?? 3000) ? colors.amber : colors.textPrimary;
        return (
          <div>
            <span style={{ color, fontWeight: 700 }}>{r < 0 ? `${fmtKm(-r)} over` : fmtKm(r)}</span>
            {t.next_service.projected_date && (
              <Tooltip title={`At ~${fmtKm(t.avg_km_per_day)} km/day over the last 30 days`}>
                <div style={muted}>~{dayjs(t.next_service.projected_date).format('DD MMM')}</div>
              </Tooltip>
            )}
          </div>
        );
      },
    },
    {
      title: 'Status',
      key: 'status',
      width: 95,
      render: (_, t) => (
        <Space size={2} direction="vertical">
          <Tag color={STATUS[t.status]?.color}>{STATUS[t.status]?.label || t.status}</Tag>
          {t.no_history && <Tooltip title="No services recorded — the next service is a guess from current km. Record the last service done."><Tag>No history</Tag></Tooltip>}
        </Space>
      ),
    },
    ...(data?.jobs || []).map(job => ({
      title: <Tooltip title={job.description || undefined}>{job.name}</Tooltip>,
      key: `job_${job.id}`,
      width: 120,
      align: 'center',
      render: (_, t) => {
        const st = t.jobs[String(job.id)];
        const done = !!st?.done;
        const tag = (
          <Tooltip title={done ? `Done ${fmtDate(st.done_date)}${st.remarks ? ` — ${st.remarks}` : ''}` : st?.remarks}>
            <Tag color={done ? 'green' : 'gold'} style={{ cursor: canEdit ? 'pointer' : 'default' }}>
              {done ? 'Done' : 'PENDING'}
            </Tag>
          </Tooltip>
        );
        if (!canEdit) return tag;
        return (
          <Popconfirm
            title={done ? `Mark ${job.name} pending for ${t.reg_no}?` : `Mark ${job.name} done for ${t.reg_no}?`}
            onConfirm={() => toggleJob(t, job, !done)}
            okText={done ? 'Mark pending' : 'Mark done'}
          >
            {tag}
          </Popconfirm>
        );
      },
    })),
    {
      title: 'Plan / Comments',
      key: 'comments',
      width: 200,
      render: (_, t) => (
        <span style={{ color: t.comments ? colors.textPrimary : colors.textSecondary, fontSize: 12 }}>
          {t.comments || '—'}
        </span>
      ),
    },
  ];

  const serviceCell = (t, col, field) => {
    const s = t.services[String(col.milestone_km)];
    if (!s) {
      const isNext = t.next_service?.milestone_km === col.milestone_km;
      return isNext && field === 'date'
        ? <span style={{ color: STATUS[t.status]?.color === 'red' ? colors.error : colors.amber, fontSize: 11 }}>next</span>
        : null;
    }
    const text = field === 'date' ? fmtDate(s.date) : fmtKm(s.km);
    if (!canEdit) return <span style={{ fontSize: 12 }}>{text}</span>;
    return (
      <Tooltip title={`${col.label}${s.workshop_name ? ` · ${s.workshop_name}` : ''}${s.remarks ? ` — ${s.remarks}` : ''} (click to edit)`}>
        <span style={{ fontSize: 12, cursor: 'pointer' }}
          onClick={() => setServiceModal({ truck: t, record: { ...s, milestone_km: col.milestone_km } })}>
          {text}
        </span>
      </Tooltip>
    );
  };

  // Sheet-style history: one Date / KM group per service milestone
  const historyColumns = !showHistory ? [] : (data?.columns || []).map(col => ({
    title: col.label,
    key: `m_${col.milestone_km}`,
    align: 'center',
    children: [
      { title: 'Date', key: `m_${col.milestone_km}_d`, width: 92, align: 'center',
        render: (_, t) => serviceCell(t, col, 'date') },
      { title: 'KM', key: `m_${col.milestone_km}_k`, width: 82, align: 'right',
        render: (_, t) => serviceCell(t, col, 'km') },
      ...col.tasks.map(name => ({
        title: name, key: `m_${col.milestone_km}_${name}`, width: 90, align: 'center',
        render: (_, t) => {
          const s = t.services[String(col.milestone_km)];
          return s?.tasks_done.includes(name) ? <Tag color="green">Done</Tag> : null;
        },
      })),
    ],
  }));

  const actionColumn = canEdit ? [{
    title: '',
    key: 'actions',
    fixed: 'right',
    width: 92,
    render: (_, t) => (
      <Space size={0}>
        <Tooltip title="Record a service">
          <Button type="text" size="small" icon={<PlusOutlined />} onClick={() => setServiceModal({ truck: t })} />
        </Tooltip>
        <Tooltip title="Enter dashboard km">
          <Button type="text" size="small" icon={<DashboardOutlined />} onClick={() => setReadingTruck(t)} />
        </Tooltip>
        <Tooltip title="Details, comments and history">
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => setDrawerTruckId(t.id)} />
        </Tooltip>
      </Space>
    ),
  }] : [];

  const columns = [...baseColumns, ...historyColumns, ...actionColumn];
  const drawerTruck = data?.trucks.find(t => t.id === drawerTruckId) || null;
  const showDepartmentFilter = (data?.departments || []).length > 1;

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, gap: 12, flexWrap: 'wrap' }}>
        <Space align="center" size={12} wrap>
          <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
            MAINTENANCE PLAN
          </span>
          {['overdue', 'due_soon', 'ok', 'unknown', 'no_plan'].filter(s => counts[s]).map(s => (
            <Tag.CheckableTag
              key={s}
              checked={statusFilter.includes(s)}
              onChange={(on) => setStatusFilter(on ? [...statusFilter, s] : statusFilter.filter(x => x !== s))}
              style={{ border: `1px solid ${colors.border}` }}
            >
              {STATUS[s].label}: {counts[s]}
            </Tag.CheckableTag>
          ))}
        </Space>
        <Space wrap>
          <Input.Search placeholder="Truck no." allowClear style={{ width: 150 }}
            onChange={e => setSearch(e.target.value)} />
          {showDepartmentFilter && (
            <Select allowClear placeholder="Department" style={{ width: 170 }} value={department} onChange={setDepartment}>
              {data.departments.map(d => <Option key={d.id} value={d.id}>{d.name}</Option>)}
            </Select>
          )}
          {!isWorkshop && (
            <Select allowClear placeholder="Workshop" style={{ width: 170 }} value={workshop} onChange={setWorkshop}
              showSearch optionFilterProp="children">
              {(data?.workshops || []).map(w => <Option key={w.id} value={w.id}>{w.name}</Option>)}
            </Select>
          )}
          <Space size={6}>
            <Switch size="small" checked={showHistory} onChange={toggleHistory} />
            <span style={{ color: colors.textSecondary, fontSize: 12 }}>Service history</span>
          </Space>
          {canEdit && (kmMode
            ? <Button type="primary" icon={<CheckOutlined />} onClick={endKmEntry}>Done</Button>
            : <Tooltip title="Type today's dashboard km for each truck — Enter saves and moves to the next">
                <Button icon={<DashboardOutlined />} onClick={() => {
                  setKmEditId(null);
                  setKmFocusId(null);
                  setKmMode(true);
                }}>Update km</Button>
              </Tooltip>)}
          <Button icon={<ReloadOutlined />} onClick={load} />
          <Button icon={<FileExcelOutlined />} loading={exporting} onClick={handleExport}>Export Excel</Button>
        </Space>
      </div>

      {data?.last_sync_error && canConfigure && (
        <Alert type="warning" showIcon style={{ marginBottom: 12 }}
          message={`The last IVMS km refresh failed: ${data.last_sync_error}`} />
      )}

      {canConfigure && selected.length > 0 && (
        <Space style={{ marginBottom: 8 }}>
          <span style={{ color: colors.textSecondary }}>{selected.length} selected</span>
          <Button size="small" icon={<TeamOutlined />} onClick={() => { setAssignTo(null); setAssignOpen(true); }}>
            Assign workshop
          </Button>
          <Button size="small" type="text" onClick={() => setSelected([])}>Clear</Button>
        </Space>
      )}

      <Table
        columns={columns}
        dataSource={trucks}
        rowKey="id"
        loading={loading}
        size="small"
        bordered={showHistory}
        scroll={{ x: 'max-content' }}
        rowSelection={canConfigure ? { selectedRowKeys: selected, onChange: setSelected, fixed: true } : undefined}
        pagination={kmMode ? false : { pageSize: 50, showTotal: t => `${t} trucks`, showSizeChanger: false }}
        locale={{
          emptyText: isWorkshop
            ? 'No trucks are assigned to your workshop yet.'
            : (data && !data.trucks.length
              ? 'No trucks yet — switch the plan on for a department (Masters → Departments).'
              : undefined),
        }}
      />

      <div style={{ ...muted, marginTop: 8 }}>
        <InfoCircleOutlined /> Current km = the last dashboard km recorded (service or manual reading) plus the km
        the IVMS has logged since; for CueTrans trucks, the CueTrans odometer itself (a manual reading still
        overrides it). Due soon = within {fmtKm(data?.due_soon_km)} km.
        {data?.last_sync_at && ` IVMS last refreshed ${dayjs(data.last_sync_at).format('DD.MM.YYYY HH:mm')}.`}
      </div>

      {serviceModal && (
        <ServiceModal
          truck={serviceModal.truck}
          record={serviceModal.record}
          workshops={data?.workshops || []}
          onClose={() => setServiceModal(null)}
          onSaved={() => { setServiceModal(null); load(); }}
        />
      )}
      {readingTruck && (
        <ReadingModal
          truck={readingTruck}
          onClose={() => setReadingTruck(null)}
          onSaved={() => { setReadingTruck(null); load(); }}
        />
      )}
      <TruckDrawer
        truck={drawerTruck}
        workshops={data?.workshops || []}
        canConfigure={canConfigure}
        onClose={() => setDrawerTruckId(null)}
        onChanged={load}
        onRecordService={(t, record) => setServiceModal({ truck: t, record })}
        onEnterReading={(t) => setReadingTruck(t)}
      />

      <Modal
        title={`Assign workshop — ${selected.length} truck(s)`}
        open={assignOpen}
        onCancel={() => setAssignOpen(false)}
        onOk={handleAssign}
        okText="Assign"
      >
        <p style={{ color: colors.textSecondary }}>
          Outsourced Maintenance users of this workshop will see and service these trucks.
        </p>
        <Select allowClear placeholder="No workshop" style={{ width: '100%' }} value={assignTo}
          onChange={setAssignTo} showSearch optionFilterProp="children">
          {(data?.workshops || []).map(w => <Option key={w.id} value={w.id}>{w.name}</Option>)}
        </Select>
        {assignTo === null && selected.some(id => data?.trucks.find(t => t.id === id)?.workshop_id) && (
          <div style={{ ...muted, marginTop: 8 }}>
            Leaving this empty removes the workshop from the selected trucks.
          </div>
        )}
      </Modal>
    </>
  );
};

export default Plan;
