import React, { useState, useEffect } from 'react';
import {
  Table, Button, Drawer, Form, Input, Select, DatePicker,
  Switch, Space, Popconfirm, Tag, message,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UploadOutlined, SwapOutlined, FileProtectOutlined, StopOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import {
  createDriver, updateDriver, deleteDriver, bulkCreateDrivers,
  createLeave, updateLeave, deleteLeave,
} from '../../api/drivers';
import { fetchAllPages } from '../../api/pagination';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import CsvUploadModal from '../../components/CsvUploadModal';
import DepartmentTransferModal from '../../components/DepartmentTransferModal';
import RetireModal from '../../components/RetireModal';
import AssetDocumentsModal from '../../components/AssetDocumentsModal';
import { colors } from '../../theme';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';

const CSV_COLUMNS = [
  { key: 'full_name', label: 'Full Name', required: true, hint: 'e.g. Ahmed Al Balushi' },
  { key: 'civil_id', label: 'Civil ID', required: true, hint: 'e.g. 12345678' },
  { key: 'date_of_birth', label: 'Date of Birth', required: true, hint: 'YYYY-MM-DD' },
  { key: 'nationality', label: 'Nationality', required: true, hint: 'e.g. Omani' },
  { key: 'date_of_hire', label: 'Date of Hire', required: true, hint: 'YYYY-MM-DD' },
  { key: 'status', label: 'Status', required: true, hint: 'active / on_leave / inactive' },
  { key: 'opal_certified', label: 'OPAL Certified', hint: 'true / false' },
  { key: 'department', label: 'Department', hint: 'Blank = default department' },
];

const { Option } = Select;

const STATUS_COLOR = { active: 'green', on_leave: 'orange', inactive: 'default' };
const STATUS_LABEL = { active: 'Active', on_leave: 'Annual Leave', inactive: 'Inactive' };

const Drivers = () => {
  const { canEdit, canAccessOperations, defaultDepartmentId, isAdmin } = useAccess();
  const [activeFilter, setActiveFilter] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [departmentFilter, setDepartmentFilter] = useState(null);
  const [transferring, setTransferring] = useState(null);
  const [retiring, setRetiring] = useState(null);
  const [showRetired, setShowRetired] = useState(false);
  const [documentsFor, setDocumentsFor] = useState(null);

  // Drivers state
  const [drivers, setDrivers] = useState([]);
  const [nationalities, setNationalities] = useState([]);
  const [driversLoading, setDriversLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  // Leave state
  const [leaves, setLeaves] = useState([]);
  const [leavesLoading, setLeavesLoading] = useState(false);
  const [leaveDrawerOpen, setLeaveDrawerOpen] = useState(false);
  const [editingLeave, setEditingLeave] = useState(null);
  const [leaveSaving, setLeaveSaving] = useState(false);
  const [leaveForm] = Form.useForm();

  useUnsavedWarning(drawerOpen || leaveDrawerOpen);

  const loadDrivers = async (status = activeFilter === 'on_leave' ? null : activeFilter) => {
    setDriversLoading(true);
    try {
      const [d, n] = await Promise.all([
        fetchAllPages('/drivers/drivers/', status ? { status } : {}),
        fetchAllPages('/drivers/nationalities/'),
      ]);
      setDrivers(d);
      setNationalities(n);
    } catch {
      message.error('Failed to load drivers');
    } finally {
      setDriversLoading(false);
    }
  };

  const loadLeaves = async () => {
    setLeavesLoading(true);
    try {
      const leaves = await fetchAllPages('/drivers/leaves/');
      setLeaves(leaves);
    } catch {
      message.error('Failed to load leave records');
    } finally {
      setLeavesLoading(false);
    }
  };

  useEffect(() => {
    loadDrivers(null);
    fetchAllPages('/drivers/nationalities/').then(setNationalities);
    fetchAllPages('/core/departments/').then(setDepartments);
  }, []); // eslint-disable-line

  const handleFilterChange = (filter) => {
    setActiveFilter(filter);
    if (filter === 'on_leave') {
      loadLeaves();
    } else {
      loadDrivers(filter);
    }
  };

  // Driver drawer
  const openDriverDrawer = (record = null) => {
    setEditing(record);
    form.resetFields();
    if (record) {
      form.setFieldsValue({
        ...record,
        date_of_birth: record.date_of_birth ? dayjs(record.date_of_birth) : null,
        date_of_hire: record.date_of_hire ? dayjs(record.date_of_hire) : null,
      });
    } else {
      form.setFieldsValue({
        department: defaultDepartmentId ?? departments.find(d => d.is_default)?.id,
      });
    }
    setDrawerOpen(true);
  };

  const closeDriverDrawer = () => {
    setDrawerOpen(false);
    setEditing(null);
    form.resetFields();
  };

  const handleDriverSave = async (values) => {
    setSaving(true);
    try {
      const payload = {
        ...values,
        date_of_birth: values.date_of_birth?.format('YYYY-MM-DD'),
        date_of_hire: values.date_of_hire?.format('YYYY-MM-DD'),
      };
      if (editing) {
        await updateDriver(editing.id, payload);
      } else {
        await createDriver(payload);
      }
      message.success('Saved');
      closeDriverDrawer();
      loadDrivers(activeFilter === 'on_leave' ? null : activeFilter);
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDriverDelete = async (id) => {
    try {
      await deleteDriver(id);
      message.success('Deleted');
      loadDrivers(activeFilter === 'on_leave' ? null : activeFilter);
    } catch (err) {
      message.error(errorText(err, 'Cannot delete — driver may have trip records'), 8);
    }
  };

  // Leave drawer
  const openLeaveDrawer = (record = null) => {
    setEditingLeave(record);
    leaveForm.resetFields();
    if (record) {
      leaveForm.setFieldsValue({
        ...record,
        start_date: record.start_date ? dayjs(record.start_date) : null,
        end_date: record.end_date ? dayjs(record.end_date) : null,
      });
    }
    setLeaveDrawerOpen(true);
  };

  const closeLeaveDrawer = () => {
    setLeaveDrawerOpen(false);
    setEditingLeave(null);
    leaveForm.resetFields();
  };

  const handleLeaveSave = async (values) => {
    setLeaveSaving(true);
    try {
      const payload = {
        ...values,
        start_date: values.start_date?.format('YYYY-MM-DD'),
        end_date: values.end_date?.format('YYYY-MM-DD'),
      };
      if (editingLeave) {
        await updateLeave(editingLeave.id, payload);
      } else {
        await createLeave(payload);
      }
      message.success('Saved');
      closeLeaveDrawer();
      loadLeaves();
    } catch (err) {
      const detail = err?.response?.data;
      const msg = typeof detail === 'object' ? Object.values(detail).flat().join(' ') : 'Failed to save';
      message.error(msg);
    } finally {
      setLeaveSaving(false);
    }
  };

  const handleLeaveDelete = async (id) => {
    try {
      await deleteLeave(id);
      message.success('Deleted');
      loadLeaves();
    } catch {
      message.error('Failed to delete');
    }
  };

  const today = dayjs();

  const driverColumns = [
    {
      title: 'Full Name',
      dataIndex: 'full_name',
      key: 'full_name',
      sorter: (a, b) => (a.full_name || '').localeCompare(b.full_name || ''),
      render: (t, r) => (
        <span style={{ color: r.retired_on ? colors.textSecondary : colors.textPrimary, fontWeight: 600 }}>
          {t}
          {r.retired_on && (
            <Tag style={{ marginLeft: 6, fontWeight: 400 }} title={r.retired_reason || undefined}>
              Retired {dayjs(r.retired_on).format('DD/MM/YYYY')}
            </Tag>
          )}
        </span>
      ),
    },
    {
      title: 'Civil ID',
      dataIndex: 'civil_id',
      key: 'civil_id',
      sorter: (a, b) => (a.civil_id || '').localeCompare(b.civil_id || ''),
      render: t => <span style={{ color: colors.textSecondary, fontFamily: 'monospace' }}>{t}</span>,
    },
    {
      title: 'Nationality',
      dataIndex: 'nationality_name',
      key: 'nationality_name',
      sorter: (a, b) => (a.nationality_name || '').localeCompare(b.nationality_name || ''),
    },
    {
      title: 'Age',
      dataIndex: 'age',
      key: 'age',
      width: 60,
      sorter: (a, b) => (a.age || 0) - (b.age || 0),
    },
    {
      title: 'Hire Date',
      dataIndex: 'date_of_hire',
      key: 'date_of_hire',
      sorter: (a, b) => (a.date_of_hire || '').localeCompare(b.date_of_hire || ''),
    },
    {
      title: 'Status',
      dataIndex: 'status',
      key: 'status',
      sorter: (a, b) => (a.status || '').localeCompare(b.status || ''),
      render: v => <Tag color={STATUS_COLOR[v]}>{STATUS_LABEL[v]}</Tag>,
    },
    {
      title: 'OPAL',
      dataIndex: 'opal_certified',
      key: 'opal_certified',
      width: 60,
      render: v => v ? <Tag color="gold">OPAL</Tag> : null,
    },
    {
      title: 'Department',
      dataIndex: 'department_name',
      key: 'department_name',
      sorter: (a, b) => (a.department_name || '').localeCompare(b.department_name || ''),
      render: (t, r) => (
        <span style={{ color: r.department_logs_operations ? colors.textPrimary : colors.textSecondary }}>
          {t}{!r.department_logs_operations && <Tag style={{ marginLeft: 6 }}>Docs only</Tag>}
        </span>
      ),
    },
    {
      title: '',
      key: 'actions',
      width: canEdit ? (isAdmin ? 170 : 140) : 80,
      render: (_, record) => (
        <Space>
          <Button type="text" size="small" icon={<FileProtectOutlined />} title="Documents"
            onClick={() => setDocumentsFor({ title: `${record.full_name} — Documents`, assets: { drivers: [record.id] } })} />
          {isAdmin && (
            <Button type="text" size="small" icon={<StopOutlined />}
              title={record.retired_on ? 'Reinstate' : 'Retire (left the company)'}
              onClick={() => setRetiring(record)} />
          )}
          <Button type="text" size="small" icon={<SwapOutlined />} title="Department & transfers"
            onClick={() => setTransferring(record)} />
          {canEdit && (
            <>
              <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDriverDrawer(record)} />
              <Popconfirm
                title="Delete this driver?"
                onConfirm={() => handleDriverDelete(record.id)}
                okText="Delete"
                okButtonProps={{ danger: true }}
              >
                <Button type="text" size="small" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </>
          )}
        </Space>
      ),
    },
  ];

  const leaveColumns = [
    {
      title: 'Driver',
      dataIndex: 'driver_name',
      key: 'driver_name',
      sorter: (a, b) => (a.driver_name || '').localeCompare(b.driver_name || ''),
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>,
    },
    {
      title: 'Start Date',
      dataIndex: 'start_date',
      key: 'start_date',
      sorter: (a, b) => (a.start_date || '').localeCompare(b.start_date || ''),
      render: v => dayjs(v).format('DD/MM/YYYY'),
    },
    {
      title: 'End Date',
      dataIndex: 'end_date',
      key: 'end_date',
      sorter: (a, b) => (a.end_date || '').localeCompare(b.end_date || ''),
      render: v => dayjs(v).format('DD/MM/YYYY'),
    },
    {
      title: 'Days',
      key: 'days',
      width: 60,
      render: (_, r) => dayjs(r.end_date).diff(dayjs(r.start_date), 'day') + 1,
    },
    {
      title: 'Status',
      key: 'status',
      render: (_, r) => {
        const start = dayjs(r.start_date);
        const end = dayjs(r.end_date);
        if (today.isBefore(start)) return <Tag color="blue">Upcoming</Tag>;
        if (today.isAfter(end)) return <Tag color="default">Completed</Tag>;
        return <Tag color="orange">Active</Tag>;
      },
    },
    {
      title: 'Reason',
      dataIndex: 'reason',
      key: 'reason',
      render: t => <span style={{ color: colors.textSecondary }}>{t || '—'}</span>,
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => canEdit && (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openLeaveDrawer(record)} />
          <Popconfirm
            title="Delete this leave record?"
            onConfirm={() => handleLeaveDelete(record.id)}
            okText="Delete"
            okButtonProps={{ danger: true }}
          >
            <Button type="text" size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  // Leave is an operations record — hidden for documents-only users
  const filterButtons = [
    { label: 'All', value: null },
    { label: 'Active', value: 'active' },
    ...(canAccessOperations ? [{ label: 'Annual Leave', value: 'on_leave' }] : []),
    { label: 'Inactive', value: 'inactive' },
  ];

  // Retired drivers stay on file but are hidden unless asked for
  const retiredCount = drivers.filter(d => d.retired_on).length;
  const visibleDrivers = drivers.filter(d =>
    (!departmentFilter || d.department === departmentFilter) && (showRetired || !d.retired_on));

  const handleBulkUpload = async (rows) => {
    const res = await bulkCreateDrivers(rows);
    loadDrivers(null);
    return res.data;
  };

  const isLeaveView = activeFilter === 'on_leave';

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          DRIVERS
        </span>
        <Space>
          {canEdit && !isLeaveView && (
            <>
              <Button icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>Upload CSV</Button>
              <Button type="primary" icon={<PlusOutlined />} onClick={() => openDriverDrawer()}>Add Driver</Button>
            </>
          )}
          {canEdit && isLeaveView && (
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openLeaveDrawer()}>Add Leave</Button>
          )}
        </Space>
      </div>

      <Space style={{ marginBottom: 12 }}>
        {filterButtons.map(f => (
          <Button
            key={String(f.value)}
            size="small"
            type={activeFilter === f.value ? 'primary' : 'text'}
            onClick={() => handleFilterChange(f.value)}
            style={{ fontSize: 12 }}
          >
            {f.label}
          </Button>
        ))}
        {!isLeaveView && departments.length > 1 && (
          <Select
            size="small"
            allowClear
            placeholder="All departments"
            value={departmentFilter}
            onChange={setDepartmentFilter}
            style={{ minWidth: 180, marginLeft: 8 }}
          >
            {departments.map(d => <Option key={d.id} value={d.id}>{d.name}</Option>)}
          </Select>
        )}
        {!isLeaveView && retiredCount > 0 && (
          <Space size={6} style={{ marginLeft: 8 }}>
            <Switch size="small" checked={showRetired} onChange={setShowRetired} />
            <span style={{ color: colors.textSecondary, fontSize: 12 }}>Show retired ({retiredCount})</span>
          </Space>
        )}
      </Space>

      {!isLeaveView ? (
        <Table
          columns={driverColumns}
          dataSource={visibleDrivers}
          rowKey="id"
          loading={driversLoading}
          size="small"
          pagination={{ pageSize: 30, showTotal: t => `${t} drivers`, showSizeChanger: false }}
          scroll={{ x: true }}
        />
      ) : (
        <Table
          columns={leaveColumns}
          dataSource={leaves}
          rowKey="id"
          loading={leavesLoading}
          size="small"
          pagination={{ pageSize: 30, showTotal: t => `${t} leave records`, showSizeChanger: false }}
          scroll={{ x: true }}
        />
      )}

      <CsvUploadModal
        title="Upload Drivers"
        columns={CSV_COLUMNS}
        onUpload={handleBulkUpload}
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
      />

      {/* Driver Drawer */}
      <Drawer
        title={editing ? 'Edit Driver' : 'Add Driver'}
        open={drawerOpen}
        onClose={closeDriverDrawer}
        width={480}
        footer={
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={closeDriverDrawer}>Cancel</Button>
              <Button type="primary" loading={saving} onClick={() => form.submit()}>Save</Button>
            </Space>
          </div>
        }
      >
        <Form form={form} layout="vertical" onFinish={handleDriverSave}>
          <Form.Item name="full_name" label="Full Name" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Ahmed Al Balushi" />
          </Form.Item>
          <Form.Item name="civil_id" label="Civil ID" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. 12345678" />
          </Form.Item>
          <Form.Item name="date_of_birth" label="Date of Birth" rules={[{ required: true, message: 'Required' }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="nationality" label="Nationality" rules={[{ required: true, message: 'Required' }]}>
            <Select showSearch optionFilterProp="children" placeholder="Select nationality">
              {nationalities.map(n => <Option key={n.id} value={n.id}>{n.name}</Option>)}
            </Select>
          </Form.Item>
          <Form.Item name="date_of_hire" label="Date of Hire" rules={[{ required: true, message: 'Required' }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="status" label="Status" rules={[{ required: true, message: 'Required' }]}>
            <Select placeholder="Select status" disabled={editing?.status === 'on_leave'}>
              <Option value="active">Active</Option>
              {editing?.status === 'on_leave' && <Option value="on_leave">Annual Leave</Option>}
              <Option value="inactive">Inactive</Option>
            </Select>
          </Form.Item>
          {editing?.status === 'on_leave' && (
            <p style={{ color: colors.textSecondary, fontSize: 12, marginTop: -12 }}>
              Driver is on active leave. Amend the leave record to change status.
            </p>
          )}
          <Form.Item name="opal_certified" label="OPAL Certified" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item
            name="department"
            label="Department"
            rules={[{ required: true, message: 'Required' }]}
            extra={editing ? 'Use the transfer button to move departments — it keeps the history.' : null}
          >
            <Select placeholder="Select department" disabled={!!editing}>
              {departments.filter(d => d.is_active || d.id === editing?.department)
                .map(d => <Option key={d.id} value={d.id}>{d.name}</Option>)}
            </Select>
          </Form.Item>
        </Form>
      </Drawer>

      <AssetDocumentsModal
        open={!!documentsFor}
        title={documentsFor?.title}
        assets={documentsFor?.assets}
        onClose={() => setDocumentsFor(null)}
      />

      <DepartmentTransferModal
        kind="driver"
        asset={transferring}
        departments={departments}
        canEdit={canEdit}
        onClose={() => setTransferring(null)}
        onTransferred={() => { setTransferring(null); loadDrivers(activeFilter === 'on_leave' ? null : activeFilter); }}
      />

      <RetireModal
        kind="driver"
        asset={retiring}
        onClose={() => setRetiring(null)}
        onDone={() => { setRetiring(null); loadDrivers(activeFilter === 'on_leave' ? null : activeFilter); }}
      />

      {/* Leave Drawer */}
      <Drawer
        title={editingLeave ? 'Edit Leave Record' : 'Add Leave Record'}
        open={leaveDrawerOpen}
        onClose={closeLeaveDrawer}
        width={440}
        footer={
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={closeLeaveDrawer}>Cancel</Button>
              <Button type="primary" loading={leaveSaving} onClick={() => leaveForm.submit()}>Save</Button>
            </Space>
          </div>
        }
      >
        <Form form={leaveForm} layout="vertical" onFinish={handleLeaveSave}>
          <Form.Item name="driver" label="Driver" rules={[{ required: true, message: 'Required' }]}>
            <Select showSearch optionFilterProp="children" placeholder="Select driver">
              {drivers.filter(d => d.department_logs_operations && !d.retired_on)
                .map(d => <Option key={d.id} value={d.id}>{d.full_name}</Option>)}
            </Select>
          </Form.Item>
          <Form.Item name="start_date" label="Start Date" rules={[{ required: true, message: 'Required' }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="end_date" label="End Date" rules={[{ required: true, message: 'Required' }]}>
            <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="reason" label="Reason">
            <Input.TextArea rows={3} placeholder="Optional notes" />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Drivers;
