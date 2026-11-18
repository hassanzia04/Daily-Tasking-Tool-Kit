import React, { useState, useEffect } from 'react';
import { Table, Button, Drawer, Form, Input, Switch, Space, Popconfirm, Tag, message } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import { createDepartment, updateDepartment, deleteDepartment, errorText } from '../../api/core';
import { fetchAllPages } from '../../api/pagination';
import { useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';

const Departments = () => {
  const { isHod } = useAccess();
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  const load = async () => {
    setLoading(true);
    try {
      setData(await fetchAllPages('/core/departments/'));
    } catch {
      message.error('Failed to load departments');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const openDrawer = (record = null) => {
    setEditing(record);
    form.resetFields();
    form.setFieldsValue(record || { is_active: true });
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditing(null);
    form.resetFields();
  };

  const handleSave = async (values) => {
    setSaving(true);
    try {
      if (editing) {
        await updateDepartment(editing.id, values);
      } else {
        await createDepartment(values);
      }
      message.success('Saved');
      closeDrawer();
      load();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteDepartment(id);
      message.success('Deleted');
      load();
    } catch (err) {
      message.error(errorText(err, 'Cannot delete — department is in use'));
    }
  };

  const yes = (v, label, color) => (v ? <Tag color={color}>{label}</Tag> : null);

  const columns = [
    {
      title: 'Department',
      dataIndex: 'name',
      key: 'name',
      sorter: (a, b) => (a.name || '').localeCompare(b.name || ''),
      render: (t, r) => (
        <span style={{ color: r.is_active ? colors.textPrimary : colors.textSecondary, fontWeight: 600 }}>
          {t}{!r.is_active && <Tag style={{ marginLeft: 6 }}>Inactive</Tag>}
        </span>
      ),
    },
    {
      title: 'Tracking',
      dataIndex: 'logs_operations',
      key: 'logs_operations',
      render: v => v
        ? <Tag color="blue">Operations + Documents</Tag>
        : <Tag>Documents only</Tag>,
    },
    { title: 'OPAL', dataIndex: 'opal_only', key: 'opal_only', width: 90, render: v => yes(v, 'OPAL only', 'gold') },
    {
      title: 'Maint. Plan',
      dataIndex: 'preventive_maintenance',
      key: 'preventive_maintenance',
      width: 100,
      render: v => yes(v, 'Plan on', 'purple'),
    },
    {
      title: 'Owner/Driver',
      dataIndex: 'owner_details',
      key: 'owner_details',
      width: 110,
      render: v => yes(v, 'Owner details', 'cyan'),
    },
    { title: 'Default', dataIndex: 'is_default', key: 'is_default', width: 80, render: v => yes(v, 'Default', 'green') },
    { title: 'Drivers', dataIndex: 'driver_count', key: 'driver_count', width: 80 },
    { title: 'Vehicles', dataIndex: 'vehicle_count', key: 'vehicle_count', width: 80 },
    {
      title: 'Expiry Alerts To',
      dataIndex: 'alert_recipients',
      key: 'alert_recipients',
      render: t => t || <span style={{ color: colors.textSecondary }}>—</span>,
    },
    isHod && {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this department?"
            onConfirm={() => handleDelete(record.id)}
            okText="Delete"
            okButtonProps={{ danger: true }}
          >
            <Button type="text" size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ].filter(Boolean);

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          DEPARTMENTS
        </span>
        {isHod && (
          <Button type="primary" icon={<PlusOutlined />} onClick={() => openDrawer()}>Add Department</Button>
        )}
      </div>

      <Table
        columns={columns}
        dataSource={data}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} departments`, showSizeChanger: false }}
      />

      <Drawer
        title={editing ? 'Edit Department' : 'Add Department'}
        open={drawerOpen}
        onClose={closeDrawer}
        width={440}
        footer={
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={closeDrawer}>Cancel</Button>
              <Button type="primary" loading={saving} onClick={() => form.submit()}>Save</Button>
            </Space>
          </div>
        }
      >
        <Form form={form} layout="vertical" onFinish={handleSave}>
          <Form.Item name="name" label="Department Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Sohar OPAL Project" />
          </Form.Item>
          <Form.Item
            name="logs_operations"
            label="Logs operations"
            valuePropName="checked"
            extra="On: drivers and vehicles appear in trips, attendance, maintenance and reports. Off: documents only."
          >
            <Switch />
          </Form.Item>
          <Form.Item
            name="opal_only"
            label="OPAL only"
            valuePropName="checked"
            extra="Every driver and vehicle here is held to the OPAL document set."
          >
            <Switch />
          </Form.Item>
          <Form.Item
            name="preventive_maintenance"
            label="Preventive maintenance plan"
            valuePropName="checked"
            extra="On: this department's trucks appear in the maintenance plan (service schedule, km tracking)."
          >
            <Switch />
          </Form.Item>
          <Form.Item
            name="owner_details"
            label="Owner/Driver details"
            valuePropName="checked"
            extra="On: trucks and trailers here record an Owner/Driver name and phone number (e.g. subcontracted vehicles), shown on the Vehicles list and the Trucks/Trailers documents view."
          >
            <Switch />
          </Form.Item>
          <Form.Item
            name="is_default"
            label="Default department"
            valuePropName="checked"
            extra="Used for new drivers and vehicles when none is chosen (e.g. CSV uploads)."
          >
            <Switch />
          </Form.Item>
          <Form.Item name="alert_recipients" label="Expiry Alert Recipients" extra="Comma-separated emails.">
            <Input.TextArea rows={2} placeholder="e.g. hod@company.com, ops@company.com" />
          </Form.Item>
          <Form.Item name="is_active" label="Active" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Departments;
