import React, { useState, useEffect } from 'react';
import { Table, Button, Drawer, Form, Input, Space, Popconfirm, message } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UploadOutlined } from '@ant-design/icons';
import { createWorkshop, updateWorkshop, deleteWorkshop, bulkCreateWorkshops } from '../../api/operations';
import { fetchAllPages } from '../../api/pagination';
import CsvUploadModal from '../../components/CsvUploadModal';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';

const CSV_COLUMNS = [
  { key: 'name', label: 'Workshop Name', required: true, hint: 'e.g. Al Maha Workshop' },
  { key: 'location', label: 'Location', hint: 'e.g. Muscat Industrial Area' },
];

const Workshops = () => {
  const { canEdit } = useAccess();
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  const load = async () => {
    setLoading(true);
    try {
      const res = await fetchAllPages('/operations/workshops/');
      setData(res);
    } catch {
      message.error('Failed to load workshops');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const openDrawer = (record = null) => {
    setEditing(record);
    form.resetFields();
    if (record) form.setFieldsValue(record);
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
        await updateWorkshop(editing.id, values);
      } else {
        await createWorkshop(values);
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
      await deleteWorkshop(id);
      message.success('Deleted');
      load();
    } catch {
      message.error('Cannot delete — workshop may be in use');
    }
  };

  const columns = [
    {
      title: 'Workshop Name',
      dataIndex: 'name',
      key: 'name',
      sorter: (a, b) => (a.name || '').localeCompare(b.name || ''),
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>,
    },
    {
      title: 'Location',
      dataIndex: 'location',
      key: 'location',
      sorter: (a, b) => (a.location || '').localeCompare(b.location || ''),
      render: t => t || <span style={{ color: colors.textSecondary }}>—</span>,
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this workshop?"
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
    const res = await bulkCreateWorkshops(rows);
    load();
    return res.data;
  };

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          WORKSHOPS
        </span>
        {canEdit && (
          <Space>
            <Button icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>Upload CSV</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openDrawer()}>Add Workshop</Button>
          </Space>
        )}
      </div>

      <Table
        columns={columns}
        dataSource={data}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} workshops`, showSizeChanger: false }}
      />

      <CsvUploadModal
        title="Upload Workshops"
        columns={CSV_COLUMNS}
        onUpload={handleBulkUpload}
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
      />

      <Drawer
        title={editing ? 'Edit Workshop' : 'Add Workshop'}
        open={drawerOpen}
        onClose={closeDrawer}
        width={400}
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
          <Form.Item name="name" label="Workshop Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Al Maha Workshop" />
          </Form.Item>
          <Form.Item name="location" label="Location">
            <Input placeholder="e.g. Muscat Industrial Area" />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Workshops;
