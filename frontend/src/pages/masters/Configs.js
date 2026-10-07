import React, { useState, useEffect } from 'react';
import { Table, Button, Drawer, Form, Input, Select, Tabs, Space, Popconfirm, Tag, message } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import {
  createVehicleMake, updateVehicleMake, deleteVehicleMake,
  createVehicleConfig, updateVehicleConfig, deleteVehicleConfig,
  createVehicleSubType, updateVehicleSubType, deleteVehicleSubType,
} from '../../api/fleet';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';

const { Option } = Select;

const TYPE_TAG = { truck: 'blue', trailer: 'cyan' };
const TYPE_LABEL = { truck: 'Truck', trailer: 'Trailer' };

// Generic one-field + vehicle_type table with drawer
const TypeTable = ({ label, data, loading, onEdit, onDelete }) => {
  const { canEdit } = useAccess();
  const columns = [
    {
      title: 'Name',
      dataIndex: 'name',
      key: 'name',
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>,
    },
    {
      title: 'Applies To',
      dataIndex: 'vehicle_type',
      key: 'vehicle_type',
      width: 120,
      render: v => <Tag color={TYPE_TAG[v]}>{TYPE_LABEL[v]}</Tag>,
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => onEdit(record)} />
          <Popconfirm
            title={`Delete this ${label.toLowerCase()}?`}
            onConfirm={() => onDelete(record.id)}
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
    <Table
      columns={columns}
      dataSource={data}
      rowKey="id"
      loading={loading}
      size="small"
      pagination={{ pageSize: 30, showTotal: t => `${t} ${label.toLowerCase()}s`, showSizeChanger: false }}
    />
  );
};

const Configs = () => {
  const { canEdit } = useAccess();
  const [makes, setMakes] = useState([]);
  const [configs, setConfigs] = useState([]);
  const [subTypes, setSubTypes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('makes');

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [drawerMode, setDrawerMode] = useState('make');
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  const DRAWER_LABELS = { make: 'Make', config: 'Config', subtype: 'Sub Type' };
  const TAB_MODES = { makes: 'make', configs: 'config', subtypes: 'subtype' };

  const load = async () => {
    setLoading(true);
    try {
      const [m, c, s] = await Promise.all([
        fetchAllPages('/fleet/makes/'),
        fetchAllPages('/fleet/configs/'),
        fetchAllPages('/fleet/subtypes/'),
      ]);
      setMakes(m);
      setConfigs(c);
      setSubTypes(s);
    } catch {
      message.error('Failed to load data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const openDrawer = (mode, record = null) => {
    setDrawerMode(mode);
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
      const ops = {
        make:    [createVehicleMake, updateVehicleMake],
        config:  [createVehicleConfig, updateVehicleConfig],
        subtype: [createVehicleSubType, updateVehicleSubType],
      };
      const [create, update] = ops[drawerMode];
      if (editing) {
        await update(editing.id, values);
      } else {
        await create(values);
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

  const handleDelete = async (mode, id) => {
    try {
      const deleteFns = {
        make:    deleteVehicleMake,
        config:  deleteVehicleConfig,
        subtype: deleteVehicleSubType,
      };
      await deleteFns[mode](id);
      message.success('Deleted');
      load();
    } catch {
      message.error('Cannot delete — may be in use by a vehicle');
    }
  };

  const tabItems = [
    {
      key: 'makes',
      label: `Vehicle Makes (${makes.length})`,
      children: (
        <TypeTable
          label="Make"
          data={makes}
          loading={loading}
          onEdit={r => openDrawer('make', r)}
          onDelete={id => handleDelete('make', id)}
        />
      ),
    },
    {
      key: 'configs',
      label: `Vehicle Configs (${configs.length})`,
      children: (
        <TypeTable
          label="Config"
          data={configs}
          loading={loading}
          onEdit={r => openDrawer('config', r)}
          onDelete={id => handleDelete('config', id)}
        />
      ),
    },
    {
      key: 'subtypes',
      label: `Vehicle Sub Types (${subTypes.length})`,
      children: (
        <TypeTable
          label="Sub Type"
          data={subTypes}
          loading={loading}
          onEdit={r => openDrawer('subtype', r)}
          onDelete={id => handleDelete('subtype', id)}
        />
      ),
    },
  ];

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          VEHICLE TYPES
        </span>
        {canEdit && (
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => openDrawer(TAB_MODES[activeTab])}
          >
            Add {DRAWER_LABELS[TAB_MODES[activeTab]]}
          </Button>
        )}
      </div>

      <Tabs activeKey={activeTab} onChange={setActiveTab} items={tabItems} />

      <Drawer
        title={editing ? `Edit ${DRAWER_LABELS[drawerMode]}` : `Add ${DRAWER_LABELS[drawerMode]}`}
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
          <Form.Item name="name" label="Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder={
              drawerMode === 'make'    ? 'e.g. Volvo, MAN, Scania' :
              drawerMode === 'config'  ? 'e.g. 6x4, 2 Axle' :
                                        'e.g. Prime Mover, Flat Bed'
            } />
          </Form.Item>
          <Form.Item name="vehicle_type" label="Applies To" rules={[{ required: true, message: 'Required' }]}>
            <Select placeholder="Select type">
              <Option value="truck">Truck</Option>
              <Option value="trailer">Trailer</Option>
            </Select>
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Configs;
