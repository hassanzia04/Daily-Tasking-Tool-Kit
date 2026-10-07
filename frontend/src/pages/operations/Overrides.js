import React, { useState, useEffect, useCallback } from 'react';
import { Table, Segmented, Space, Tag, Button, Popconfirm, Modal, Input, Alert, message } from 'antd';
import { CheckOutlined, CloseOutlined, DeleteOutlined, ReloadOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { fetchAllPages } from '../../api/pagination';
import { errorText } from '../../api/core';
import { approveOverride, rejectOverride, withdrawOverride, getComplianceSettings } from '../../api/documents';
import { useAuth, useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';

const STATUS = {
  pending: { color: 'gold', label: 'Waiting for HOD' },
  approved: { color: 'blue', label: 'Approved — save the trip' },
  rejected: { color: 'red', label: 'Rejected' },
  used: { color: 'green', label: 'Used' },
};
const ISSUE = { missing: 'not on file', expired: 'expired', invalid: 'no accepted category' };

const Overrides = () => {
  const { user } = useAuth();
  const { isHod, canEdit } = useAccess();
  const [filter, setFilter] = useState('pending');
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState(null);
  const [rejecting, setRejecting] = useState(null);
  const [note, setNote] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchAllPages('/documents/overrides/', filter === 'all' ? {} : { status: filter }));
    } catch {
      message.error('Failed to load overrides');
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { getComplianceSettings().then((r) => setMode(r.data.trip_check)).catch(() => {}); }, []);

  const act = async (fn, okText) => {
    try {
      await fn();
      message.success(okText);
      load();
    } catch (err) {
      message.error(errorText(err, 'Failed'));
    }
  };

  const columns = [
    { title: 'Trip date', dataIndex: 'date', width: 100, render: (v) => dayjs(v).format('DD/MM/YYYY') },
    {
      title: 'Truck / Driver', key: 'who', width: 200,
      render: (_, r) => (
        <Space direction="vertical" size={0}>
          <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{r.truck_reg}{r.trailer_reg ? ` + ${r.trailer_reg}` : ''}</span>
          <span style={{ color: colors.textSecondary, fontSize: 12 }}>{r.driver_name}{r.project_name ? ` · ${r.project_name}` : ''}</span>
        </Space>
      ),
    },
    {
      title: 'Document problems', dataIndex: 'issues',
      render: (issues) => issues.map((i) => (
        <div key={`${i.asset}${i.document_type}`} style={{ fontSize: 12 }}>
          <b>{i.asset}</b> · {i.document_type} <span style={{ color: colors.error }}>{ISSUE[i.status] || i.status}</span>
          {i.expiry_date && <span style={{ color: colors.textSecondary }}> ({dayjs(i.expiry_date).format('DD/MM/YYYY')})</span>}
        </div>
      )),
    },
    {
      title: 'Reason', dataIndex: 'reason',
      render: (t, r) => (
        <Space direction="vertical" size={0}>
          <span style={{ fontSize: 12 }}>{t}</span>
          <span style={{ color: colors.textSecondary, fontSize: 11 }}>{r.requested_by_name} · {dayjs(r.requested_at).format('DD/MM HH:mm')}</span>
        </Space>
      ),
    },
    {
      title: 'Status', dataIndex: 'status', width: 190,
      render: (v, r) => (
        <Space direction="vertical" size={0}>
          <Tag color={STATUS[v]?.color}>{STATUS[v]?.label || v}</Tag>
          {r.decided_by_name && <span style={{ color: colors.textSecondary, fontSize: 11 }}>by {r.decided_by_name}</span>}
          {r.decision_note && <span style={{ fontSize: 11 }}>{r.decision_note}</span>}
          {r.trip_no && <span style={{ color: colors.primary, fontSize: 11 }}>{r.trip_no}</span>}
        </Space>
      ),
    },
    {
      title: '', key: 'actions', width: 170,
      render: (_, r) => r.status === 'pending' && (
        <Space>
          {isHod && (
            <>
              <Popconfirm title="Allow this one trip?" onConfirm={() => act(() => approveOverride(r.id), 'Approved')}>
                <Button size="small" type="primary" icon={<CheckOutlined />}>Approve</Button>
              </Popconfirm>
              <Button size="small" danger icon={<CloseOutlined />} onClick={() => { setRejecting(r); setNote(''); }}>Reject</Button>
            </>
          )}
          {!isHod && canEdit && r.requested_by === user?.user_id && (
            <Popconfirm title="Withdraw this request?" onConfirm={() => act(() => withdrawOverride(r.id), 'Withdrawn')}>
              <Button size="small" icon={<DeleteOutlined />}>Withdraw</Button>
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          DOCUMENT OVERRIDES
        </span>
        <Space>
          <Segmented value={filter} onChange={setFilter} options={[
            { label: 'Pending', value: 'pending' }, { label: 'Approved', value: 'approved' },
            { label: 'Used', value: 'used' }, { label: 'Rejected', value: 'rejected' }, { label: 'All', value: 'all' },
          ]} />
          <Button icon={<ReloadOutlined />} onClick={load} />
        </Space>
      </div>

      {mode && mode !== 'block' && (
        <Alert type="info" showIcon style={{ marginBottom: 12 }}
          message={mode === 'warn'
            ? 'The trip check is in “warn only” mode — trips are saved with a warning, so overrides are not needed yet.'
            : 'The trip check is off.'} />
      )}

      <Table columns={columns} dataSource={data} rowKey="id" loading={loading} size="small"
        pagination={{ pageSize: 30, showTotal: (t) => `${t} overrides`, showSizeChanger: false }} />

      <Modal open={!!rejecting} title="Reject override" okText="Reject" okButtonProps={{ danger: true, disabled: !note.trim() }}
        onCancel={() => setRejecting(null)}
        onOk={() => act(() => rejectOverride(rejecting.id, note), 'Rejected').then(() => setRejecting(null))}>
        <Input.TextArea rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Tell the team why (e.g. renew the Mulkiya first)" />
      </Modal>
    </>
  );
};

export default Overrides;
