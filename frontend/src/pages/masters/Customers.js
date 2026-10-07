import React, { useState, useEffect } from 'react';
import { Table, Button, Drawer, Form, Input, Select, DatePicker, Space, Popconfirm, message } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UploadOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { createCustomer, updateCustomer, deleteCustomer, bulkCreateCustomers } from '../../api/projects';
import { fetchAllPages } from '../../api/pagination';
import CsvUploadModal from '../../components/CsvUploadModal';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';

const CSV_COLUMNS = [
  { key: 'name', label: 'Customer Name', required: true, hint: 'e.g. OQ Trading' },
  { key: 'onboarding_date', label: 'Onboarding Date', required: true, hint: 'YYYY-MM-DD' },
];

const { Option } = Select;

const Customers = () => {
  const { canEdit } = useAccess();
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  useUnsavedWarning(drawerOpen);

  const load = async () => {
    setLoading(true);
    try {
      const res = await fetchAllPages('/projects/customers/');
      setData(res);
    } catch {
      message.error('Failed to load customers');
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
        await updateCustomer(editing.id, payload);
      } else {
        await createCustomer(payload);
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
      await deleteCustomer(id);
      message.success('Deleted');
      load();
    } catch {
      message.error('Cannot delete — customer may have active projects');
    }
  };

  const columns = [
    {
      title: 'Customer',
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
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this customer?"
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

  const handleBulkUpload = async (rows) => {
    const res = await bulkCreateCustomers(rows);
    load();
    return res.data;
  };

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          CUSTOMERS
        </span>
        {canEdit && (
          <Space>
            <Button icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>Upload CSV</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openDrawer()}>Add Customer</Button>
          </Space>
        )}
      </div>

      <Table
        columns={columns}
        dataSource={data}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} customers`, showSizeChanger: false }}
      />

      <CsvUploadModal
        title="Upload Customers"
        columns={CSV_COLUMNS}
        onUpload={handleBulkUpload}
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
      />

      <Drawer
        title={editing ? 'Edit Customer' : 'Add Customer'}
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
          <Form.Item name="name" label="Customer Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. OQ Trading" />
          </Form.Item>
          <Form.Item name="onboarding_date" label="Onboarding Date" rules={[{ required: true, message: 'Required' }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Customers;
