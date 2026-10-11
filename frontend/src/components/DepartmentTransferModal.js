import React, { useEffect, useState } from 'react';
import { Modal, Form, Select, DatePicker, Input, Table, Tag, Typography, message } from 'antd';
import { SwapOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { transferAsset, getDepartmentHistory, errorText } from '../api/core';
import { colors } from '../theme';

const { Text } = Typography;

// Department history for a driver/vehicle, plus the transfer form when the user can edit.
// kind: 'vehicle' | 'driver'; asset: the row (needs id, department, department_name)
const DepartmentTransferModal = ({ kind, asset, departments, canEdit, onClose, onTransferred }) => {
  const [form] = Form.useForm();
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const label = asset ? (asset.reg_no || asset.full_name) : '';

  useEffect(() => {
    if (!asset) return;
    form.resetFields();
    form.setFieldsValue({ date: dayjs() });
    setLoading(true);
    getDepartmentHistory(kind, asset.id)
      .then(res => setHistory(res.data))
      .catch(() => message.error('Failed to load department history'))
      .finally(() => setLoading(false));
  }, [asset, kind, form]);

  const handleTransfer = async (values) => {
    setSaving(true);
    try {
      await transferAsset(kind, asset.id, {
        department: values.department,
        date: values.date.format('YYYY-MM-DD'),
        remarks: values.remarks || '',
      });
      message.success(`${label} transferred`);
      onTransferred();
    } catch (err) {
      message.error(errorText(err, 'Transfer failed'));
    } finally {
      setSaving(false);
    }
  };

  const columns = [
    { title: 'Department', dataIndex: 'department_name', key: 'department_name',
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span> },
    { title: 'From', dataIndex: 'start_date', key: 'start_date',
      render: v => v ? dayjs(v).format('DD/MM/YYYY') : <Text type="secondary">Start</Text> },
    { title: 'To', dataIndex: 'end_date', key: 'end_date',
      render: v => v ? dayjs(v).format('DD/MM/YYYY') : <Tag color="green">Current</Tag> },
    { title: 'By', dataIndex: 'transferred_by', key: 'transferred_by', render: v => v || '—' },
    { title: 'Remarks', dataIndex: 'remarks', key: 'remarks', render: v => v || '—' },
  ];

  return (
    <Modal
      title={<span><SwapOutlined style={{ color: colors.primary }} /> {label} — Department</span>}
      open={!!asset}
      onCancel={onClose}
      onOk={canEdit ? () => form.submit() : onClose}
      okText={canEdit ? 'Transfer' : 'Close'}
      cancelButtonProps={canEdit ? {} : { style: { display: 'none' } }}
      confirmLoading={saving}
      width={680}
      destroyOnClose
    >
      <Table
        columns={columns}
        dataSource={history}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={false}
        style={{ marginBottom: canEdit ? 20 : 0 }}
      />
      {canEdit && (
        <Form form={form} layout="vertical" onFinish={handleTransfer}>
          <Form.Item name="department" label="Move to" rules={[{ required: true, message: 'Required' }]}>
            <Select placeholder="Select department">
              {departments
                .filter(d => d.is_active && d.id !== asset?.department)
                .map(d => <Select.Option key={d.id} value={d.id}>{d.name}</Select.Option>)}
            </Select>
          </Form.Item>
          <Form.Item
            name="date"
            label="Effective from"
            rules={[{ required: true, message: 'Required' }]}
            extra={asset?.reg_no
              ? 'Reports count it in the new department from this date onwards.'
              : 'Reports count the driver in the new department from this date onwards. To move to a documents-only department, the driver must be idle from this date until today: no trips, leave or other attendance.'}
          >
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY"
              disabledDate={d => d && d.isAfter(dayjs(), 'day')} />
          </Form.Item>
          <Form.Item name="remarks" label="Remarks">
            <Input.TextArea rows={2} placeholder="Optional" />
          </Form.Item>
        </Form>
      )}
    </Modal>
  );
};

export default DepartmentTransferModal;
