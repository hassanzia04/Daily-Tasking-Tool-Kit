import React, { useState, useEffect } from 'react';
import {
  Table, Button, Drawer, Form, Input, InputNumber, Select,
  DatePicker, Space, Popconfirm, Tag, message, Typography,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, RightOutlined, UploadOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import {
  createProject, updateProject, deleteProject,
  createRoute, updateRoute, deleteRoute, bulkCreateProjects, bulkCreateRoutes,
} from '../../api/projects';
import { fetchAllPages } from '../../api/pagination';
import CsvUploadModal from '../../components/CsvUploadModal';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';

const PROJECT_CSV_COLUMNS = [
  { key: 'name', label: 'Project Name', required: true, hint: 'e.g. OQ Salalah Supply' },
  { key: 'customer', label: 'Customer', required: true, hint: 'exact customer name' },
  { key: 'opal_requirement', label: 'OPAL Requirement', required: true, hint: 'opal_only / non_opal_only' },
  { key: 'kickoff_date', label: 'Kickoff Date', required: true, hint: 'YYYY-MM-DD' },
  { key: 'end_date', label: 'End Date', hint: 'YYYY-MM-DD (leave blank if ongoing)' },
  { key: 'contract_value', label: 'Contract Value', hint: 'e.g. 150000.000' },
];

const OPAL_LABELS = {
  opal_only: 'OPAL Only',
  non_opal_only: 'Non-OPAL Only',
};

const OPAL_COLORS = {
  opal_only: 'gold',
  non_opal_only: 'default',
};

const { Option } = Select;
const { Text } = Typography;

// Routes sub-table rendered inside expandable row
const ROUTE_CSV_COLUMNS = [
  { key: 'name', label: 'Route Name', required: true, hint: 'e.g. Muscat → Salalah' },
  { key: 'estimated_distance', label: 'Distance (km)', required: true, hint: 'e.g. 1020' },
  { key: 'revenue', label: 'Revenue per Trip (OMR)', required: true, hint: 'e.g. 450.000' },
];

const RoutesTable = ({ projectId, projectName, routes: initialRoutes, onProjectRefresh }) => {
  const { canEdit } = useAccess();
  const [routes, setRoutes] = useState(initialRoutes || []);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [routeUploadOpen, setRouteUploadOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  useUnsavedWarning(drawerOpen);

  const loadRoutes = async () => {
    const res = await fetchAllPages('/projects/routes/', { project: projectId });
    setRoutes(res);
    onProjectRefresh();
  };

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
      const payload = { ...values, project: projectId };
      if (editing) {
        await updateRoute(editing.id, payload);
      } else {
        await createRoute(payload);
      }
      message.success('Route saved');
      closeDrawer();
      loadRoutes();
    } catch {
      message.error('Failed to save route');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteRoute(id);
      message.success('Deleted');
      loadRoutes();
    } catch {
      message.error('Cannot delete — route may have trip records');
    }
  };

  const handleBulkRouteUpload = async (rows) => {
    const enriched = rows.map(r => ({
      ...r,
      project: projectId,
      estimated_distance: r.estimated_distance || undefined,
      revenue: r.revenue || undefined,
    }));
    const res = await bulkCreateRoutes(enriched);
    loadRoutes();
    return res.data;
  };

  const columns = [
    {
      title: 'Route',
      dataIndex: 'name',
      key: 'name',
      sorter: (a, b) => (a.name || '').localeCompare(b.name || ''),
      render: t => <span style={{ color: colors.textPrimary }}>{t}</span>,
    },
    {
      title: 'Distance (km)',
      dataIndex: 'estimated_distance',
      key: 'estimated_distance',
      width: 130,
      sorter: (a, b) => (parseFloat(a.estimated_distance) || 0) - (parseFloat(b.estimated_distance) || 0),
      render: v => Number(v).toLocaleString(),
    },
    {
      title: 'Revenue / Trip (OMR)',
      dataIndex: 'revenue',
      key: 'revenue',
      width: 160,
      sorter: (a, b) => (parseFloat(a.revenue) || 0) - (parseFloat(b.revenue) || 0),
      render: v => <span style={{ color: colors.primary, fontWeight: 600 }}>{Number(v).toLocaleString()}</span>,
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this route?"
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
    <div style={{ padding: '8px 48px 16px', background: colors.bgBase }}>
      <CsvUploadModal
        title={`Upload Routes — ${projectName}`}
        columns={ROUTE_CSV_COLUMNS}
        onUpload={handleBulkRouteUpload}
        open={routeUploadOpen}
        onClose={() => setRouteUploadOpen(false)}
      />
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <Text style={{ color: colors.textSecondary, fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
          Routes — {projectName}
        </Text>
        <Space size={6} style={{ display: canEdit ? undefined : 'none' }}>
          <Button size="small" icon={<UploadOutlined />} onClick={() => setRouteUploadOpen(true)}>
            Upload CSV
          </Button>
          <Button size="small" type="dashed" icon={<PlusOutlined />} onClick={() => openDrawer()}>
            Add Route
          </Button>
        </Space>
      </div>
      <Table
        columns={columns}
        dataSource={routes}
        rowKey="id"
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} routes`, showSizeChanger: false }}
        locale={{ emptyText: 'No routes yet' }}
      />

      <Drawer
        title={editing ? 'Edit Route' : 'Add Route'}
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
          <Form.Item name="name" label="Route Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Muscat → Salalah" />
          </Form.Item>
          <Form.Item name="estimated_distance" label="Distance (km)" rules={[{ required: true, message: 'Required' }]}>
            <InputNumber min={0} style={{ width: '100%' }} placeholder="e.g. 1020" />
          </Form.Item>
          <Form.Item name="revenue" label="Revenue per Trip (OMR)" rules={[{ required: true, message: 'Required' }]}>
            <InputNumber min={0} precision={2} style={{ width: '100%' }} placeholder="e.g. 450.00" />
          </Form.Item>
        </Form>
      </Drawer>
    </div>
  );
};

const emptyRoute = () => ({ name: '', estimated_distance: null, revenue: null });

// --- Main Projects page ---
const Projects = () => {
  const { canEdit } = useAccess();
  const [projects, setProjects] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [customerFilter, setCustomerFilter] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [routeEntries, setRouteEntries] = useState([]);
  const [form] = Form.useForm();

  useUnsavedWarning(drawerOpen);

  const load = async (cid = customerFilter) => {
    setLoading(true);
    try {
      const [p, c] = await Promise.all([
        fetchAllPages('/projects/projects/', cid ? { customer: cid } : {}),
        fetchAllPages('/projects/customers/'),
      ]);
      setProjects(p);
      setCustomers(c);
    } catch {
      message.error('Failed to load projects');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []); // eslint-disable-line

  const handleCustomerFilter = (val) => {
    setCustomerFilter(val);
    load(val);
  };

  const openDrawer = (record = null) => {
    setEditing(record);
    setRouteEntries(record ? [] : [emptyRoute()]);
    form.resetFields();
    if (record) {
      form.setFieldsValue({
        ...record,
        kickoff_date: record.kickoff_date ? dayjs(record.kickoff_date) : null,
        end_date: record.end_date ? dayjs(record.end_date) : null,
      });
    }
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditing(null);
    setRouteEntries([]);
    form.resetFields();
  };

  const updateRouteEntry = (index, field, value) => {
    setRouteEntries(prev => prev.map((r, i) => i === index ? { ...r, [field]: value } : r));
  };

  const handleSave = async (values) => {
    setSaving(true);
    try {
      const payload = {
        ...values,
        kickoff_date: values.kickoff_date?.format('YYYY-MM-DD'),
        end_date: values.end_date?.format('YYYY-MM-DD') || null,
        contract_value: values.contract_value || null,
      };
      if (editing) {
        await updateProject(editing.id, payload);
      } else {
        const res = await createProject(payload);
        const projectId = res.data.id;
        const validRoutes = routeEntries.filter(r => r.name && r.estimated_distance && r.revenue);
        if (validRoutes.length > 0) {
          await Promise.all(validRoutes.map(r => createRoute({ ...r, project: projectId })));
        }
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
      await deleteProject(id);
      message.success('Deleted');
      load();
    } catch {
      message.error('Cannot delete — project may have trips or routes');
    }
  };

  const columns = [
    {
      title: 'Project',
      dataIndex: 'name',
      key: 'name',
      sorter: (a, b) => (a.name || '').localeCompare(b.name || ''),
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>,
    },
    { title: 'Customer', dataIndex: 'customer_name', key: 'customer_name', sorter: (a, b) => (a.customer_name || '').localeCompare(b.customer_name || '') },
    {
      title: 'OPAL',
      dataIndex: 'opal_requirement',
      key: 'opal_requirement',
      width: 120,
      sorter: (a, b) => (a.opal_requirement || '').localeCompare(b.opal_requirement || ''),
      render: v => <Tag color={OPAL_COLORS[v]}>{OPAL_LABELS[v]}</Tag>,
    },
    { title: 'Kickoff', dataIndex: 'kickoff_date', key: 'kickoff_date', width: 110, sorter: (a, b) => (a.kickoff_date || '').localeCompare(b.kickoff_date || '') },
    {
      title: 'End Date',
      dataIndex: 'end_date',
      key: 'end_date',
      width: 110,
      sorter: (a, b) => (a.end_date || '').localeCompare(b.end_date || ''),
      render: v => v || <span style={{ color: colors.textSecondary }}>Ongoing</span>,
    },
    {
      title: 'Routes',
      key: 'routes_count',
      width: 70,
      sorter: (a, b) => (a.routes?.length || 0) - (b.routes?.length || 0),
      render: (_, r) => (
        <Tag color="blue">{r.routes?.length || 0}</Tag>
      ),
    },
    {
      title: 'Contract Value',
      dataIndex: 'contract_value',
      key: 'contract_value',
      width: 140,
      sorter: (a, b) => (parseFloat(a.contract_value) || 0) - (parseFloat(b.contract_value) || 0),
      render: v => v
        ? <span style={{ color: colors.primary }}>{Number(v).toLocaleString()} OMR</span>
        : <span style={{ color: colors.textSecondary }}>—</span>,
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this project?"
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
    const res = await bulkCreateProjects(rows);
    load();
    return res.data;
  };

  return (
    <>
      <CsvUploadModal
        title="Upload Projects"
        columns={PROJECT_CSV_COLUMNS}
        onUpload={handleBulkUpload}
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
      />
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          PROJECTS & ROUTES
        </span>
        {canEdit && (
          <Space>
            <Button icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>Upload CSV</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openDrawer()}>Add Project</Button>
          </Space>
        )}
      </div>

      {/* Customer filter */}
      <div style={{ marginBottom: 12 }}>
        <Select
          allowClear
          placeholder="Filter by customer"
          style={{ width: 220 }}
          value={customerFilter}
          onChange={handleCustomerFilter}
          size="small"
        >
          {customers.map(c => <Option key={c.id} value={c.id}>{c.name}</Option>)}
        </Select>
      </div>

      <Table
        columns={columns}
        dataSource={projects}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} projects`, showSizeChanger: false }}
        expandable={{
          expandIcon: ({ expanded, onExpand, record }) => (
            <RightOutlined
              style={{
                color: colors.textSecondary,
                fontSize: 10,
                transition: 'transform 0.2s',
                transform: expanded ? 'rotate(90deg)' : 'rotate(0)',
                cursor: 'pointer',
              }}
              onClick={e => onExpand(record, e)}
            />
          ),
          expandedRowRender: (record) => (
            <RoutesTable
              projectId={record.id}
              projectName={record.name}
              routes={record.routes}
              onProjectRefresh={load}
            />
          ),
        }}
      />

      <Drawer
        title={editing ? 'Edit Project' : 'Add Project'}
        open={drawerOpen}
        onClose={closeDrawer}
        width={480}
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
          <Form.Item name="customer" label="Customer" rules={[{ required: true, message: 'Required' }]}>
            <Select showSearch optionFilterProp="children" placeholder="Select customer">
              {customers.map(c => <Option key={c.id} value={c.id}>{c.name}</Option>)}
            </Select>
          </Form.Item>
          <Form.Item name="name" label="Project Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. OQ Chemicals Distribution 2026" />
          </Form.Item>
          <Form.Item name="opal_requirement" label="OPAL Requirement" rules={[{ required: true, message: 'Required' }]}>
            <Select placeholder="Select requirement">
              <Option value="opal_only">OPAL Only</Option>
              <Option value="non_opal_only">Non-OPAL Only</Option>
            </Select>
          </Form.Item>
          <Form.Item name="kickoff_date" label="Kickoff Date" rules={[{ required: true, message: 'Required' }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="end_date" label="End Date">
            <DatePicker style={{ width: '100%' }} placeholder="Leave blank if ongoing" format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="contract_value" label="Contract Value (OMR)">
            <InputNumber min={0} precision={2} style={{ width: '100%' }} placeholder="Optional" />
          </Form.Item>

          {!editing && (
            <div style={{ marginTop: 8 }}>
              <div style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                marginBottom: 8,
              }}>
                <Text style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 13 }}>
                  Routes
                </Text>
                <Button
                  size="small"
                  type="dashed"
                  icon={<PlusOutlined />}
                  onClick={() => setRouteEntries(prev => [...prev, emptyRoute()])}
                >
                  Add Route
                </Button>
              </div>
              {routeEntries.length === 0 && (
                <Text style={{ color: colors.textSecondary, fontSize: 12 }}>
                  No routes added. You can add them after saving.
                </Text>
              )}
              {routeEntries.length > 0 && (
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 90px 100px 28px', gap: 6, marginBottom: 4, paddingLeft: 2 }}>
                  <Text style={{ color: colors.textSecondary, fontSize: 11 }}>Name</Text>
                  <Text style={{ color: colors.textSecondary, fontSize: 11 }}>Dist (km)</Text>
                  <Text style={{ color: colors.textSecondary, fontSize: 11 }}>Revenue (OMR)</Text>
                  <span />
                </div>
              )}
              {routeEntries.map((r, i) => (
                <div key={i} style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr 90px 100px 28px',
                  gap: 6,
                  marginBottom: 6,
                  alignItems: 'center',
                }}>
                  <Input
                    size="small"
                    placeholder="e.g. Muscat → Salalah"
                    value={r.name}
                    onChange={e => updateRouteEntry(i, 'name', e.target.value)}
                  />
                  <InputNumber
                    size="small"
                    min={0}
                    style={{ width: '100%' }}
                    placeholder="e.g. 1020"
                    value={r.estimated_distance}
                    onChange={v => updateRouteEntry(i, 'estimated_distance', v)}
                  />
                  <InputNumber
                    size="small"
                    min={0}
                    precision={3}
                    style={{ width: '100%' }}
                    placeholder="e.g. 450"
                    value={r.revenue}
                    onChange={v => updateRouteEntry(i, 'revenue', v)}
                  />
                  <Button
                    type="text"
                    danger
                    size="small"
                    icon={<DeleteOutlined />}
                    onClick={() => setRouteEntries(prev => prev.filter((_, idx) => idx !== i))}
                  />
                </div>
              ))}
            </div>
          )}
        </Form>
      </Drawer>
    </>
  );
};

export default Projects;
