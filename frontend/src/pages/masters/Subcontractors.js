import React, { useState, useEffect } from 'react';
import {
  Table, Button, Drawer, Form, Input, DatePicker, Switch,
  Space, Popconfirm, Tag, message,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import {
  createSubcontractor, updateSubcontractor, deleteSubcontractor,
} from '../../api/operations';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';

const Subcontractors = () => {
  const { canEdit } = useAccess();
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  useUnsavedWarning(drawerOpen);

  const load = async () => {
    setLoading(true);
    try {
      const res = await fetchAllPages('/operations/subcontractors/');
      setData(res);
    } catch {
      message.error('Failed to load subcontractors');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const openDrawer = (record = null) => {
    setEditing(record);
    form.resetFields();
    if (record) {
      form.setFieldsValue({
        ...record,
        onboarding_date: record.onboarding_date ? dayjs(record.onboarding_date) : null,
      });
    }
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
      const payload = {
        ...values,
        onboarding_date: values.onboarding_date?.format('YYYY-MM-DD'),
      };
      if (editing) {
        await updateSubcontractor(editing.id, payload);
      } else {
        await createSubcontractor(payload);
      }
      message.success('Saved');
      closeDrawer();
      load();
    } catch {
      message.error('Failed to save');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteSubcontractor(id);
      message.success('Deleted');
      load();
    } catch {
      message.error('Cannot delete — subcontractor may have trips logged');
    }
  };

  const columns = [
    {
      title: 'Subcontractor ID',
      dataIndex: 'subcontractor_id',
      key: 'subcontractor_id',
      width: 150,
      sorter: (a, b) => (a.subcontractor_id || '').localeCompare(b.subcontractor_id || ''),
      render: t => (
        <span style={{ color: colors.primary, fontWeight: 700, fontFamily: 'monospace' }}>{t}</span>
      ),
    },
    {
      title: 'Name',
      dataIndex: 'name',
      key: 'name',
      sorter: (a, b) => (a.name || '').localeCompare(b.name || ''),
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>,
    },
    {
      title: 'Onboarding Date',
      dataIndex: 'onboarding_date',
      key: 'onboarding_date',
      sorter: (a, b) => (a.onboarding_date || '').localeCompare(b.onboarding_date || ''),
    },
    {
      title: 'OPAL Certified',
      dataIndex: 'opal_certified',
      key: 'opal_certified',
      width: 120,
      render: v => v ? <Tag color="gold">OPAL</Tag> : <span style={{ color: colors.textSecondary }}>—</span>,
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this subcontractor?"
            onConfirm={() => handleDelete(record.id)}
            okText="Delete"
            okButtonProps={{ danger: true }}
          >
            <Button type="text" size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          SUBCONTRACTORS
        </span>
        {canEdit && (
          <Button type="primary" icon={<PlusOutlined />} onClick={() => openDrawer()}>
            Add Subcontractor
          </Button>
        )}
      </div>

      <Table
        columns={columns}
        dataSource={data}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} subcontractors`, showSizeChanger: false }}
      />

      <Drawer
        title={editing ? 'Edit Subcontractor' : 'Add Subcontractor'}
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
          {editing && (
            <Form.Item label="Subcontractor ID">
              <span style={{ color: colors.primary, fontWeight: 700, fontFamily: 'monospace' }}>
                {editing.subcontractor_id}
              </span>
            </Form.Item>
          )}
          <Form.Item name="name" label="Company Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Al Wadi Transport LLC" />
          </Form.Item>
          <Form.Item name="onboarding_date" label="Onboarding Date" rules={[{ required: true, message: 'Required' }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="opal_certified" label="OPAL Certified" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Subcontractors;
