import React, { useState, useEffect } from 'react';
import {
  Drawer, Descriptions, Select, Switch, Input, Button, Table, Tag, Space, Popconfirm, Alert, message,
} from 'antd';
import { PlusOutlined, DashboardOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { getReadings, deleteReading, updateTruckSettings, milestoneLabel } from '../../api/preventive';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';
import { STATUS, fmtDate, fmtKm, kmBasis } from './format';

const { Option } = Select;

const TruckDrawer = ({ truck, workshops, canConfigure, onClose, onChanged, onRecordService, onEnterReading }) => {
  const { canEdit } = useAccess();
  const [readings, setReadings] = useState([]);
  const [comments, setComments] = useState('');
  const [savingComments, setSavingComments] = useState(false);

  const truckId = truck?.id;
  const truckComments = truck?.comments;

  useEffect(() => {
    if (!truckId) return;
    setComments(truckComments || '');
    getReadings({ vehicle: truckId })
      .then(res => setReadings(res.data.results || res.data))
      .catch(() => setReadings([]));
  }, [truckId, truckComments]);

  if (!truck) return null;

  const saveSettings = async (data, done) => {
    try {
      await updateTruckSettings(truck.id, data);
      message.success(done || 'Saved');
      onChanged();
    } catch (err) {
      message.error(errorText(err));
    }
  };

  const saveComments = async () => {
    setSavingComments(true);
    await saveSettings({ comments }, 'Comments saved');
    setSavingComments(false);
  };

  const removeReading = async (id) => {
    try {
      await deleteReading(id);
      setReadings(readings.filter(r => r.id !== id));
      message.success('Reading deleted');
      onChanged();
    } catch (err) {
      message.error(errorText(err, 'Failed to delete'));
    }
  };

  const services = Object.entries(truck.services)
    .map(([m, s]) => ({ ...s, milestone_km: Number(m) }))
    .sort((a, b) => (a.milestone_km === 0 ? -1 : b.milestone_km === 0 ? 1 : a.milestone_km - b.milestone_km));

  const label = (text) => <span style={{ color: colors.textSecondary }}>{text}</span>;
  const section = (text) => (
    <div style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 12, letterSpacing: '0.05em', margin: '20px 0 8px' }}>
      {text}
    </div>
  );

  return (
    <Drawer
      open={!!truck}
      onClose={onClose}
      width={620}
      title={<Space>{truck.reg_no}<Tag color={STATUS[truck.status]?.color}>{STATUS[truck.status]?.label}</Tag></Space>}
      extra={canEdit && (
        <Space>
          <Button icon={<DashboardOutlined />} onClick={() => onEnterReading(truck)}>Enter km</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => onRecordService(truck)}>Record service</Button>
        </Space>
      )}
    >
      {truck.warning && <Alert type="warning" showIcon message={truck.warning} style={{ marginBottom: 12 }} />}

      <Descriptions column={1} size="small" bordered labelStyle={{ width: 170 }}>
        <Descriptions.Item label={label('Make / Department')}>{truck.make} · {truck.department}</Descriptions.Item>
        <Descriptions.Item label={label('Current km')}>
          <b>{fmtKm(truck.current_km)}</b>
          <div style={{ color: colors.textSecondary, fontSize: 12 }}>{kmBasis(truck)}</div>
        </Descriptions.Item>
        <Descriptions.Item label={label('Next service')}>
          {truck.next_service ? (
            <>
              {truck.next_service.label} at {fmtKm(truck.next_service.due_km)} km
              {truck.next_service.remaining_km !== null && (
                <span style={{ color: colors.textSecondary }}>
                  {' '}— {truck.next_service.remaining_km < 0
                    ? `${fmtKm(-truck.next_service.remaining_km)} km overdue`
                    : `${fmtKm(truck.next_service.remaining_km)} km to go`}
                  {truck.next_service.projected_date && `, ~${dayjs(truck.next_service.projected_date).format('DD MMM YYYY')}`}
                </span>
              )}
            </>
          ) : '—'}
        </Descriptions.Item>
        <Descriptions.Item label={label('Service plan')}>
          {truck.plan
            ? `${truck.plan.name}: ${truck.plan.first_service_km ? `free service ${fmtKm(truck.plan.first_service_km)} km, ` : ''}every ${fmtKm(truck.plan.interval_km)} km`
            : 'No plan for this make'}
        </Descriptions.Item>
        <Descriptions.Item label={label('IVMS')}>
          {truck.telematics
            ? <>
                {truck.telematics.provider} — {truck.telematics.name}
                {truck.telematics.last_trip_at && (
                  <div style={{ color: colors.textSecondary, fontSize: 12 }}>
                    Last trip {dayjs(truck.telematics.last_trip_at).format('DD.MM.YYYY HH:mm')}
                  </div>
                )}
              </>
            : <span style={{ color: colors.textSecondary }}>Not linked — km comes from service entries and manual readings</span>}
        </Descriptions.Item>
        <Descriptions.Item label={label('Workshop')}>
          {canConfigure ? (
            <Select allowClear placeholder="Not assigned" style={{ width: '100%' }} value={truck.workshop_id}
              showSearch optionFilterProp="children"
              onChange={v => saveSettings({ workshop: v ?? null }, 'Workshop updated')}>
              {workshops.map(w => <Option key={w.id} value={w.id}>{w.name}</Option>)}
            </Select>
          ) : (truck.workshop_name || '—')}
        </Descriptions.Item>
        {canConfigure && truck.telematics && (
          <Descriptions.Item label={label('Use IVMS km')}>
            <Switch checked={truck.use_telematics}
              onChange={v => saveSettings({ use_telematics: v }, v ? 'IVMS km switched on' : 'IVMS km switched off')} />
            <span style={{ color: colors.textSecondary, fontSize: 12, marginLeft: 8 }}>
              Off if this truck's IVMS is unreliable — then only manual readings count.
            </span>
          </Descriptions.Item>
        )}
      </Descriptions>

      {section('PLAN / COMMENTS')}
      {canEdit ? (
        <>
          <Input.TextArea rows={2} value={comments} onChange={e => setComments(e.target.value)}
            placeholder="e.g. Service due but vehicle under repair after accident" />
          {comments !== (truck.comments || '') && (
            <Button size="small" type="primary" style={{ marginTop: 6 }} loading={savingComments} onClick={saveComments}>
              Save comments
            </Button>
          )}
        </>
      ) : (truck.comments || <span style={{ color: colors.textSecondary }}>—</span>)}

      {section('SERVICE HISTORY')}
      <Table
        size="small"
        rowKey="id"
        dataSource={services}
        pagination={false}
        locale={{ emptyText: 'No services recorded yet' }}
        columns={[
          { title: 'Service', dataIndex: 'milestone_km', render: m => milestoneLabel(m) },
          { title: 'Date', dataIndex: 'date', render: fmtDate },
          { title: 'KM', dataIndex: 'km', align: 'right', render: fmtKm },
          {
            title: 'Workshop / Tasks',
            key: 'ws',
            render: (_, s) => (
              <>
                <span style={{ fontSize: 12 }}>{s.workshop_name || ''}</span>
                {s.tasks_done.map(n => <Tag key={n} color="green" style={{ marginLeft: 4 }}>{n}</Tag>)}
                {s.remarks && <div style={{ color: colors.textSecondary, fontSize: 11 }}>{s.remarks}</div>}
              </>
            ),
          },
          canEdit && {
            title: '', key: 'edit', width: 40,
            render: (_, s) => <Button type="text" size="small" icon={<EditOutlined />}
              onClick={() => onRecordService(truck, s)} />,
          },
        ].filter(Boolean)}
      />

      {section('DASHBOARD READINGS')}
      <Table
        size="small"
        rowKey="id"
        dataSource={readings}
        pagination={{ pageSize: 10, hideOnSinglePage: true }}
        locale={{ emptyText: 'No manual readings' }}
        columns={[
          { title: 'Date', dataIndex: 'reading_date', render: fmtDate },
          { title: 'KM', dataIndex: 'odometer_km', align: 'right', render: fmtKm },
          { title: 'By', dataIndex: 'entered_by_name', render: v => <span style={{ fontSize: 12 }}>{v || '—'}</span> },
          { title: 'Note', dataIndex: 'note', render: v => <span style={{ fontSize: 12 }}>{v}</span> },
          canEdit && {
            title: '', key: 'del', width: 40,
            render: (_, r) => (
              <Popconfirm title="Delete this reading?" okText="Delete" okButtonProps={{ danger: true }}
                onConfirm={() => removeReading(r.id)}>
                <Button type="text" size="small" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            ),
          },
        ].filter(Boolean)}
      />
    </Drawer>
  );
};

export default TruckDrawer;
