import React, { useState, useMemo } from 'react';
import {
  Modal, Form, Select, DatePicker, InputNumber, Input, Checkbox, Button, Popconfirm, message,
} from 'antd';
import dayjs from 'dayjs';
import {
  createService, updateService, deleteService, milestoneLabel, planMilestones, tasksFor,
} from '../../api/preventive';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';

const { Option } = Select;

// Record (or edit) one preventive service for a truck
const ServiceModal = ({ truck, record, workshops, onClose, onSaved }) => {
  const { isWorkshop, workshop: myWorkshop } = useAccess();
  const [form] = Form.useForm();
  const [saving, setSaving] = useState(false);
  const editing = !!record?.id;
  const milestone = Form.useWatch('milestone_km', form);

  const done = useMemo(() => new Set(Object.keys(truck.services).map(Number)), [truck]);
  const options = useMemo(() => {
    const highest = Math.max(truck.current_km || 0, ...Object.values(truck.services).map(s => s.km));
    const list = new Set(planMilestones(truck.plan, highest));
    done.forEach(m => list.add(m));
    if (record) list.add(record.milestone_km);
    return [...list].sort((a, b) => a - b);
  }, [truck, done, record]);

  const taskOptions = useMemo(() => {
    const names = new Set(tasksFor(truck.plan, milestone ?? -1));
    (record?.tasks_done || []).forEach(n => names.add(n));
    return [...names];
  }, [truck, milestone, record]);

  const initial = editing ? {
    milestone_km: record.milestone_km,
    service_date: dayjs(record.date),
    odometer_km: record.km,
    workshop: record.workshop,
    tasks_done: record.tasks_done,
    remarks: record.remarks,
  } : {
    milestone_km: truck.next_service?.milestone_km,
    service_date: dayjs(),
    workshop: truck.workshop_id,
    tasks_done: truck.next_service?.tasks || [],
  };

  const handleSave = async (values) => {
    setSaving(true);
    const payload = {
      vehicle: truck.id,
      milestone_km: values.milestone_km,
      service_date: values.service_date.format('YYYY-MM-DD'),
      odometer_km: values.odometer_km,
      workshop: values.workshop || null,
      tasks_done: values.tasks_done || [],
      remarks: values.remarks || '',
    };
    try {
      if (editing) {
        await updateService(record.id, payload);
      } else {
        await createService(payload);
      }
      message.success(`${milestoneLabel(values.milestone_km)} saved for ${truck.reg_no}`);
      onSaved();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    try {
      await deleteService(record.id);
      message.success('Service entry deleted');
      onSaved();
    } catch (err) {
      message.error(errorText(err, 'Failed to delete'));
    }
  };

  return (
    <Modal
      open
      title={`${editing ? 'Edit' : 'Record'} service — ${truck.reg_no}`}
      onCancel={onClose}
      footer={[
        editing && (
          <Popconfirm key="del" title="Delete this service entry?" okText="Delete"
            okButtonProps={{ danger: true }} onConfirm={handleDelete}>
            <Button danger style={{ float: 'left' }}>Delete</Button>
          </Popconfirm>
        ),
        <Button key="cancel" onClick={onClose}>Cancel</Button>,
        <Button key="save" type="primary" loading={saving} onClick={() => form.submit()}>Save</Button>,
      ]}
    >
      <Form form={form} layout="vertical" initialValues={initial} onFinish={handleSave}>
        <Form.Item name="milestone_km" label="Service" rules={[{ required: true, message: 'Pick the service' }]}>
          <Select disabled={editing}>
            {options.map(m => (
              <Option key={m} value={m} disabled={!editing && done.has(m)}>
                {milestoneLabel(m)}
                {m === 0 && truck.plan?.first_service_km ? ` (~${truck.plan.first_service_km.toLocaleString()} km)` : ''}
                {!editing && done.has(m) ? ' — already recorded' : ''}
                {m === truck.next_service?.milestone_km ? ' — next due' : ''}
              </Option>
            ))}
          </Select>
        </Form.Item>
        <Form.Item name="service_date" label="Service date" rules={[{ required: true, message: 'Required' }]}>
          <DatePicker format="DD.MM.YYYY" style={{ width: '100%' }}
            disabledDate={d => d && d.isAfter(dayjs(), 'day')} />
        </Form.Item>
        <Form.Item
          name="odometer_km"
          label="Dashboard km at service"
          rules={[{ required: true, message: 'Enter the km on the dashboard' }]}
          extra={truck.current_km !== null
            ? <span style={{ color: colors.textSecondary }}>Estimated now: {truck.current_km.toLocaleString()} km</span>
            : null}
        >
          <InputNumber min={1} style={{ width: '100%' }}
            formatter={v => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : '')}
            parser={v => v.replace(/[^\d]/g, '')} />
        </Form.Item>
        {isWorkshop ? (
          <div style={{ color: colors.textSecondary, marginBottom: 16 }}>Workshop: {myWorkshop?.name}</div>
        ) : (
          <Form.Item name="workshop" label="Workshop">
            <Select allowClear placeholder="Select workshop" showSearch optionFilterProp="children">
              {workshops.map(w => <Option key={w.id} value={w.id}>{w.name}</Option>)}
            </Select>
          </Form.Item>
        )}
        {taskOptions.length > 0 && (
          <Form.Item name="tasks_done" label="Also done">
            <Checkbox.Group options={taskOptions} />
          </Form.Item>
        )}
        <Form.Item name="remarks" label="Remarks">
          <Input.TextArea rows={2} placeholder="e.g. Filters and oil changed, brake check" />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default ServiceModal;
