import React, { useState, useEffect } from 'react';
import {
  Table, Button, Drawer, Form, Select, Input, DatePicker,
  Space, Popconfirm, Tag, message, Typography, Card, Row, Col, Spin,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, ToolOutlined, DownloadOutlined } from '@ant-design/icons';
import * as XLSX from 'xlsx';
import dayjs from 'dayjs';
import { createMaintenance, updateMaintenance, deleteMaintenance } from '../../api/operations';
import { getVehicles } from '../../api/fleet';
import { getWorkshops } from '../../api/operations';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';

const { Text, Title } = Typography;
const { TextArea } = Input;
const { Option } = Select;

const TYPE_COLORS = {
  electrical: 'blue',
  mechanical: 'orange',
  reefer:     'cyan',
  tires:      'purple',
  others:     'default',
};

const TYPE_LABELS = {
  electrical: 'Electrical',
  mechanical: 'Mechanical',
  reefer:     'Reefer',
  tires:      'Tires',
  others:     'Others',
};

const Maintenance = () => {
  const { canEdit } = useAccess();
  const [records, setRecords] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [workshops, setWorkshops] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeOnly, setActiveOnly] = useState(true);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [maintenanceType, setMaintenanceType] = useState(null);
  const [form] = Form.useForm();

  useUnsavedWarning(drawerOpen);

  const load = async (active = activeOnly) => {
    setLoading(true);
    try {
      const params = active ? { active_only: true } : {};
      const [mResults, vRes, wRes] = await Promise.all([
        fetchAllPages('/operations/maintenance/', params),
        getVehicles(null, { operational: true }),
        getWorkshops(),
      ]);
      setRecords(mResults);
      setVehicles(vRes.data.results || vRes.data);
      setWorkshops(wRes.data.results || wRes.data);
    } catch {
      message.error('Failed to load data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []); // eslint-disable-line

  const handleFilterToggle = (val) => {
    setActiveOnly(val);
    load(val);
  };

  // ── Stats from active records ─────────────────────────────────────────
  const activeRecords = records.filter(r => r.is_active);
  const stats = {
    trucks:    activeRecords.filter(r => r.vehicle_type === 'truck').length,
    trailers:  activeRecords.filter(r => r.vehicle_type === 'trailer').length,
    breakdown: Object.keys(TYPE_LABELS).reduce((acc, t) => {
      acc[t] = activeRecords.filter(r => r.type === t).length;
      return acc;
    }, {}),
  };

  // ── Drawer ────────────────────────────────────────────────────────────
  const openDrawer = (record = null) => {
    setEditing(record);
    form.resetFields();
    setMaintenanceType(record?.type || null);
    if (record) {
      form.setFieldsValue({
        ...record,
        vor_date: record.vor_date ? dayjs(record.vor_date) : null,
        fix_date: record.fix_date ? dayjs(record.fix_date) : null,
      });
    }
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditing(null);
    setMaintenanceType(null);
    form.resetFields();
  };

  const handleSave = async (values) => {
    setSaving(true);
    try {
      const payload = {
        ...values,
        vor_date: values.vor_date?.format('YYYY-MM-DD'),
        fix_date: values.fix_date?.format('YYYY-MM-DD') || null,
        workshop: values.workshop || null,
        remarks: values.type !== 'others' ? '' : (values.remarks || ''),
      };
      if (editing) {
        await updateMaintenance(editing.id, payload);
      } else {
        await createMaintenance(payload);
      }
      message.success('Saved');
      closeDrawer();
      load();
    } catch (err) {
      const detail = err?.response?.data;
      if (detail && typeof detail === 'object') {
        const msgs = Object.values(detail).flat().join(' ');
        message.error(msgs || 'Failed to save');
      } else {
        message.error('Failed to save');
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteMaintenance(id);
      message.success('Deleted');
      load();
    } catch {
      message.error('Cannot delete record');
    }
  };

  // ── Excel export ─────────────────────────────────────────────────────
  const exportToExcel = () => {
    const rows = records.map(r => ({
      'Repair ID': r.repair_id,
      Vehicle: r.vehicle_reg,
      'Vehicle Type': r.vehicle_type === 'truck' ? 'Truck' : 'Trailer',
      'Maintenance Type': TYPE_LABELS[r.type] || r.type,
      Description: r.description,
      Remarks: r.remarks || '—',
      Workshop: r.workshop_name || '—',
      'VOR Date': r.vor_date,
      'Fix Date': r.fix_date || 'Active',
      'Days in Maintenance': r.days_in_maintenance,
      Status: r.is_active ? 'Active' : 'Resolved',
    }));
    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Maintenance');
    XLSX.writeFile(wb, `maintenance_${new Date().toISOString().slice(0, 10)}.xlsx`);
  };

  // ── Columns ───────────────────────────────────────────────────────────
  const columns = [
    {
      title: 'Repair ID',
      dataIndex: 'repair_id',
      key: 'repair_id',
      width: 120,
      sorter: (a, b) => (a.repair_id || '').localeCompare(b.repair_id || ''),
      render: t => (
        <Text style={{ color: colors.primary, fontFamily: 'monospace', fontWeight: 600, fontSize: 12 }}>
          {t}
        </Text>
      ),
    },
    {
      title: 'Vehicle',
      key: 'vehicle',
      width: 130,
      sorter: (a, b) => (a.vehicle_reg || '').localeCompare(b.vehicle_reg || ''),
      render: (_, r) => (
        <Space size={6}>
          <Text style={{ color: colors.textPrimary, fontWeight: 600, fontFamily: 'monospace' }}>
            {r.vehicle_reg}
          </Text>
          <Tag color={r.vehicle_type === 'truck' ? 'blue' : 'cyan'} style={{ fontSize: 10, padding: '0 4px' }}>
            {r.vehicle_type === 'truck' ? 'Truck' : 'Trailer'}
          </Tag>
        </Space>
      ),
    },
    {
      title: 'Type',
      dataIndex: 'type',
      key: 'type',
      width: 110,
      sorter: (a, b) => (a.type || '').localeCompare(b.type || ''),
      render: v => <Tag color={TYPE_COLORS[v]}>{TYPE_LABELS[v]}</Tag>,
    },
    {
      title: 'Description',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
      sorter: (a, b) => (a.description || '').localeCompare(b.description || ''),
      render: t => <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{t}</Text>,
    },
    {
      title: 'Workshop',
      dataIndex: 'workshop_name',
      key: 'workshop_name',
      width: 150,
      sorter: (a, b) => (a.workshop_name || '').localeCompare(b.workshop_name || ''),
      render: t => t || <Text style={{ color: colors.textSecondary }}>—</Text>,
    },
    {
      title: 'VOR Date',
      dataIndex: 'vor_date',
      key: 'vor_date',
      width: 100,
      sorter: (a, b) => (a.vor_date || '').localeCompare(b.vor_date || ''),
    },
    {
      title: 'Fix Date',
      key: 'fix_date',
      width: 100,
      sorter: (a, b) => (a.fix_date || '').localeCompare(b.fix_date || ''),
      render: (_, r) => r.fix_date
        ? <Text>{r.fix_date}</Text>
        : <Tag color="red" style={{ fontSize: 11 }}>Active</Tag>,
    },
    {
      title: 'Days',
      dataIndex: 'days_in_maintenance',
      key: 'days',
      width: 65,
      sorter: (a, b) => (a.days_in_maintenance || 0) - (b.days_in_maintenance || 0),
      render: v => <Text style={{ color: v > 7 ? colors.error : colors.textSecondary }}>{v}</Text>,
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)} />
          <Popconfirm
            title="Delete this record?"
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
    <div>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>
          Maintenance Log
        </Title>
        {canEdit && (
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => openDrawer()}
            style={{ background: colors.primary, borderColor: colors.primary, color: colors.bgBase, fontWeight: 700 }}
          >
            Add Entry
          </Button>
        )}
      </Row>

      {/* Stat cards — Row 1: vehicle type totals */}
      <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
        {[
          { label: 'Trucks in Maintenance',   count: stats.trucks,   color: colors.info },
          { label: 'Trailers in Maintenance', count: stats.trailers, color: colors.amber },
        ].map(s => (
          <Col key={s.label} xs={12} sm={12}>
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, textAlign: 'center' }}
              styles={{ body: { padding: '16px 20px' } }}
            >
              <Text style={{ color: s.color, fontSize: 30, fontWeight: 700, display: 'block', lineHeight: 1.2 }}>
                {s.count}
              </Text>
              <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                {s.label}
              </Text>
            </Card>
          </Col>
        ))}
      </Row>

      {/* Stat cards — Row 2: by maintenance type */}
      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        {Object.entries(stats.breakdown).map(([type, count]) => (
          <Col key={type} xs={12} sm={Math.floor(24 / 5)} style={{ flex: '0 0 20%', maxWidth: '20%' }}>
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, textAlign: 'center' }}
              styles={{ body: { padding: '12px 8px' } }}
            >
              <Text style={{ color: colors.textPrimary, fontSize: 22, fontWeight: 700, display: 'block', lineHeight: 1.2 }}>
                {count}
              </Text>
              <Tag color={TYPE_COLORS[type]} style={{ marginTop: 6, fontSize: 11 }}>
                {TYPE_LABELS[type]}
              </Tag>
            </Card>
          </Col>
        ))}
      </Row>

      {/* Filter */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 12 }}>
        <Space>
          <Button
            size="small"
            type={activeOnly ? 'primary' : 'text'}
            icon={<ToolOutlined />}
            onClick={() => handleFilterToggle(true)}
            style={{ fontSize: 12 }}
          >
            Active Only
          </Button>
          <Button
            size="small"
            type={!activeOnly ? 'primary' : 'text'}
            onClick={() => handleFilterToggle(false)}
            style={{ fontSize: 12 }}
          >
            All Records
          </Button>
        </Space>
        <Button
          size="small"
          icon={<DownloadOutlined />}
          disabled={records.length === 0}
          onClick={exportToExcel}
          style={{ borderColor: colors.border, color: colors.textSecondary, fontSize: 12 }}
        >
          Export Excel
        </Button>
      </Row>

      {/* Table */}
      <Spin spinning={loading}>
        <Table
          columns={columns}
          dataSource={records}
          rowKey="id"
          size="small"
          pagination={{ pageSize: 30, showTotal: t => `${t} records`, showSizeChanger: false }}
          scroll={{ x: 1000 }}
          style={{ background: colors.bgContainer, borderRadius: 8, overflow: 'hidden' }}
          locale={{
            emptyText: (
              <Text style={{ color: colors.textSecondary }}>
                {activeOnly ? 'No vehicles currently in maintenance.' : 'No maintenance records found.'}
              </Text>
            ),
          }}
        />
      </Spin>

      {/* Drawer */}
      <Drawer
        title={editing ? `Edit — ${editing.repair_id}` : 'Log Maintenance Entry'}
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
          <Form.Item name="vehicle" label="Vehicle" rules={[{ required: true, message: 'Required' }]}>
            <Select showSearch optionFilterProp="children" placeholder="Select truck or trailer">
              <Select.OptGroup label="Trucks">
                {vehicles.filter(v => v.type === 'truck').map(v => (
                  <Option key={v.id} value={v.id}>{v.reg_no}</Option>
                ))}
              </Select.OptGroup>
              <Select.OptGroup label="Trailers">
                {vehicles.filter(v => v.type === 'trailer').map(v => (
                  <Option key={v.id} value={v.id}>{v.reg_no}</Option>
                ))}
              </Select.OptGroup>
            </Select>
          </Form.Item>

          <Form.Item name="type" label="Maintenance Type" rules={[{ required: true, message: 'Required' }]}>
            <Select placeholder="Select type" onChange={val => setMaintenanceType(val)}>
              <Option value="electrical">Electrical</Option>
              <Option value="mechanical">Mechanical</Option>
              <Option value="reefer">Reefer</Option>
              <Option value="tires">Tires</Option>
              <Option value="others">Others</Option>
            </Select>
          </Form.Item>

          <Form.Item name="description" label="Description" rules={[{ required: true, message: 'Required' }]}>
            <TextArea rows={3} placeholder="Describe the issue" />
          </Form.Item>

          {maintenanceType === 'others' && (
            <Form.Item name="remarks" label="Specify (Others)" rules={[{ required: true, message: 'Required' }]}>
              <TextArea rows={2} placeholder="Specify the type of issue" />
            </Form.Item>
          )}

          <Form.Item name="workshop" label="Workshop">
            <Select showSearch optionFilterProp="children" placeholder="Select workshop (optional)" allowClear>
              {workshops.map(w => (
                <Option key={w.id} value={w.id}>{w.name}{w.location ? ` — ${w.location}` : ''}</Option>
              ))}
            </Select>
          </Form.Item>

          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="vor_date" label="VOR Date" rules={[{ required: true, message: 'Required' }]}>
                <DatePicker style={{ width: '100%' }} placeholder="Off-road date" format="DD/MM/YYYY"
                  disabledDate={d => d && d.isAfter(dayjs(), 'day')} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="fix_date" label="Fix Date">
                <DatePicker style={{ width: '100%' }} placeholder="Leave blank if active" format="DD/MM/YYYY"
                  disabledDate={d => d && d.isAfter(dayjs(), 'day')} />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Drawer>
    </div>
  );
};

export default Maintenance;
