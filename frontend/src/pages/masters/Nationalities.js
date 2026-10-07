import React, { useState, useEffect } from 'react';
import { Table, Button, Drawer, Form, Input, Select, Space, Popconfirm, Tag, message } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UploadOutlined } from '@ant-design/icons';
import { createNationality, updateNationality, deleteNationality, bulkCreateNationalities } from '../../api/drivers';
import { fetchAllPages } from '../../api/pagination';
import CsvUploadModal from '../../components/CsvUploadModal';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';

const { Option } = Select;

const CSV_COLUMNS = [
  { key: 'name', label: 'Nationality', required: true, hint: 'e.g. Omani' },
  { key: 'category', label: 'Category', required: true, hint: 'local or expat' },
];

const Nationalities = () => {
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
      const res = await fetchAllPages('/drivers/nationalities/');
      setData(res);
    } catch {
      message.error('Failed to load nationalities');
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
        await updateNationality(editing.id, values);
      } else {
        await createNationality(values);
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
      await deleteNationality(id);
      message.success('Deleted');
      load();
    } catch {
      message.error('Cannot delete — nationality may be in use');
    }
  };

  const columns = [
    {
      title: 'Nationality',
      dataIndex: 'name',
      key: 'name',
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>,
    },
    {
      title: 'Category',
      dataIndex: 'category',
      key: 'category',
      render: v => (
        <Tag color={v === 'local' ? 'blue' : 'purple'}>
          {v === 'local' ? 'Local' : 'Expat'}
        </Tag>
      ),
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this nationality?"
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
    const res = await bulkCreateNationalities(rows);
    load();
    return res.data;
  };

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          NATIONALITIES
        </span>
        {canEdit && (
          <Space>
            <Button icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>Upload CSV</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openDrawer()}>Add Nationality</Button>
          </Space>
        )}
      </div>

      <Table
        columns={columns}
        dataSource={data}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} nationalities`, showSizeChanger: false }}
      />

      <CsvUploadModal
        title="Upload Nationalities"
        columns={CSV_COLUMNS}
        onUpload={handleBulkUpload}
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
      />

      <Drawer
        title={editing ? 'Edit Nationality' : 'Add Nationality'}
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
          <Form.Item name="name" label="Nationality" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Omani, Indian, Pakistani" />
          </Form.Item>
          <Form.Item name="category" label="Category" rules={[{ required: true, message: 'Required' }]}>
            <Select placeholder="Select category">
              <Option value="local">Local</Option>
              <Option value="expat">Expat</Option>
            </Select>
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Nationalities;
