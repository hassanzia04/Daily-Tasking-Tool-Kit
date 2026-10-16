import React, { useState, useEffect } from 'react';
import {
  Table, Button, Drawer, Form, Input, Switch, Space, Popconfirm,
  Tag, message, Tabs, TimePicker, Select, InputNumber,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UserOutlined, MailOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import {
  getUsers, createUser, updateUser, deleteUser, getReportConfig, updateReportConfig, previewServiceReminders,
} from '../../api/admin';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';

const { Option } = Select;

const ROLES = [
  { value: 'hod', label: 'HOD', color: 'gold' },
  { value: 'management', label: 'Management', color: 'blue' },
  { value: 'operations', label: 'Operations', color: 'green' },
  { value: 'workshop', label: 'Outsourced Maintenance', color: 'purple' },
];
const ROLE_BY_VALUE = Object.fromEntries(ROLES.map(r => [r.value, r]));

// ─── Users Tab ───────────────────────────────────────────────────────────────

const UsersTab = () => {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [departments, setDepartments] = useState([]);
  const [workshops, setWorkshops] = useState([]);
  const [form] = Form.useForm();
  const allDepartments = Form.useWatch('all_departments', form);
  const role = Form.useWatch('role', form);

  const load = async () => {
    setLoading(true);
    try {
      const [res, depts, shops] = await Promise.all([
        getUsers(), fetchAllPages('/core/departments/'), fetchAllPages('/operations/workshops/'),
      ]);
      setUsers(res.data);
      setDepartments(depts);
      setWorkshops(shops);
    } catch {
      message.error('Failed to load users');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({ role: 'operations', all_departments: true, departments: [] });
    setDrawerOpen(true);
  };

  const openEdit = (record) => {
    setEditing(record);
    form.setFieldsValue({
      full_name: record.full_name,
      email: record.email,
      role: record.role,
      all_departments: record.all_departments,
      departments: record.departments,
      workshop: record.workshop,
    });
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
        const payload = {
          full_name: values.full_name,
          email: values.email,
          role: values.role,
          all_departments: values.all_departments,
          departments: values.departments || [],
          workshop: values.workshop || null,
        };
        if (values.password) payload.password = values.password;
        await updateUser(editing.id, payload);
        message.success('User updated');
      } else {
        await createUser(values);
        message.success('User created');
      }
      closeDrawer();
      load();
    } catch (err) {
      message.error(err.response?.data?.error || 'Failed to save user');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (record) => {
    try {
      await updateUser(record.id, { is_active: !record.is_active });
      message.success(record.is_active ? 'User deactivated' : 'User activated');
      load();
    } catch (err) {
      message.error(err.response?.data?.error || 'Failed to update user');
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteUser(id);
      message.success('User deleted');
      load();
    } catch (err) {
      message.error(err.response?.data?.error || 'Failed to delete user');
    }
  };

  const columns = [
    {
      title: 'Username',
      dataIndex: 'username',
      render: t => <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>,
    },
    {
      title: 'Full Name',
      dataIndex: 'full_name',
      render: t => <span style={{ color: colors.textSecondary }}>{t || '—'}</span>,
    },
    {
      title: 'Email',
      dataIndex: 'email',
      render: t => <span style={{ color: colors.textSecondary }}>{t || '—'}</span>,
    },
    {
      title: 'Role',
      dataIndex: 'role',
      width: 150,
      render: (v, r) => (
        <Space size={4}>
          <Tag color={ROLE_BY_VALUE[v]?.color}>{ROLE_BY_VALUE[v]?.label || v}</Tag>
          {r.is_superuser && <Tag>Admin</Tag>}
        </Space>
      ),
    },
    {
      title: 'Departments',
      key: 'departments',
      render: (_, r) => r.role === 'workshop'
        ? <span style={{ color: colors.textSecondary }}>
            Plan only — {workshops.find(w => w.id === r.workshop)?.name || 'no workshop'}
          </span>
        : r.all_departments
        ? <span style={{ color: colors.textSecondary }}>All</span>
        : r.departments.map(id => (
          <Tag key={id}>{departments.find(d => d.id === id)?.name || id}</Tag>
        )),
    },
    {
      title: 'Status',
      dataIndex: 'is_active',
      width: 100,
      render: (val, record) => (
        <Switch
          size="small"
          checked={val}
          checkedChildren="Active"
          unCheckedChildren="Off"
          onChange={() => handleToggleActive(record)}
          disabled={record.is_superuser}
        />
      ),
    },
    {
      title: '',
      key: 'actions',
      width: 80,
      render: (_, record) => (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openEdit(record)} />
          <Popconfirm
            title="Delete this user?"
            description="This cannot be undone."
            onConfirm={() => handleDelete(record.id)}
            okText="Delete"
            okButtonProps={{ danger: true }}
            disabled={record.is_superuser}
          >
            <Button type="text" size="small" danger icon={<DeleteOutlined />} disabled={record.is_superuser} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textSecondary, fontSize: 13 }}>
          {users.length} user{users.length !== 1 ? 's' : ''}
        </span>
        <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
          Add User
        </Button>
      </div>

      <Table
        columns={columns}
        dataSource={users}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: t => `${t} users`, showSizeChanger: false }}
      />

      <Drawer
        title={editing ? 'Edit User' : 'Add User'}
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
          {!editing && (
            <Form.Item
              name="username"
              label={<span style={{ color: colors.textSecondary }}>Username</span>}
              rules={[{ required: true, message: 'Required' }]}
            >
              <Input autoComplete="off" />
            </Form.Item>
          )}
          <Form.Item
            name="full_name"
            label={<span style={{ color: colors.textSecondary }}>Full Name</span>}
          >
            <Input />
          </Form.Item>
          <Form.Item
            name="email"
            label={<span style={{ color: colors.textSecondary }}>Email</span>}
            rules={[{ type: 'email', message: 'Enter a valid email' }]}
          >
            <Input />
          </Form.Item>
          <Form.Item
            name="password"
            label={<span style={{ color: colors.textSecondary }}>{editing ? 'New Password (leave blank to keep)' : 'Password'}</span>}
            rules={editing ? [] : [{ required: true, message: 'Required' }, { min: 8, message: 'Minimum 8 characters' }]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Form.Item
            name="role"
            label={<span style={{ color: colors.textSecondary }}>Role</span>}
            rules={[{ required: true, message: 'Required' }]}
            extra={editing?.is_superuser
              ? 'Admins always have HOD access.'
              : role === 'workshop'
                ? 'Sees only the maintenance plan for trucks assigned to their workshop, and can record services and km.'
                : 'Management is read-only. Only HOD manages departments.'}
          >
            <Select disabled={editing?.is_superuser}>
              {ROLES.map(r => <Option key={r.value} value={r.value}>{r.label}</Option>)}
            </Select>
          </Form.Item>
          {role === 'workshop' && (
            <Form.Item
              name="workshop"
              label={<span style={{ color: colors.textSecondary }}>Workshop</span>}
              rules={[{ required: true, message: 'Pick the workshop this user works for' }]}
            >
              <Select placeholder="Select workshop" showSearch optionFilterProp="children">
                {workshops.map(w => <Option key={w.id} value={w.id}>{w.name}</Option>)}
              </Select>
            </Form.Item>
          )}
          {role !== 'workshop' && (
            <Form.Item
              name="all_departments"
              label={<span style={{ color: colors.textSecondary }}>Access to all departments</span>}
              valuePropName="checked"
            >
              <Switch disabled={editing?.is_superuser} />
            </Form.Item>
          )}
          {role !== 'workshop' && allDepartments === false && (
            <Form.Item
              name="departments"
              label={<span style={{ color: colors.textSecondary }}>Departments</span>}
              rules={[{ required: true, message: 'Pick at least one department' }]}
              extra="The user only sees drivers and vehicles in these departments."
            >
              <Select mode="multiple" placeholder="Select departments">
                {departments.map(d => <Option key={d.id} value={d.id}>{d.name}</Option>)}
              </Select>
            </Form.Item>
          )}
        </Form>
      </Drawer>
    </>
  );
};

// ─── Email Report Tab ─────────────────────────────────────────────────────────

// on = the last day this email was handled; error = a failure, or a note such as
// "skipped — no recipients set" when the day was handled without sending
const LastSent = ({ on, error }) => {
  const day = on && (dayjs(on).isSame(dayjs(), 'day') ? 'today' : dayjs(on).format('DD/MM/YYYY'));
  if (error && on && dayjs(on).isSame(dayjs(), 'day')) {
    return <span style={{ color: colors.amber, fontSize: 12 }}>Today: {error}</span>;
  }
  if (error) return <span style={{ color: colors.error, fontSize: 12 }}>Last attempt failed: {error}</span>;
  if (!on) return <span style={{ color: colors.textSecondary, fontSize: 12 }}>Not sent yet</span>;
  return <span style={{ color: colors.success, fontSize: 12 }}>Last sent {day}</span>;
};

const EmailReportTab = () => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState({});
  const [form] = Form.useForm();

  const apply = (data) => {
    form.setFieldsValue({
      enabled: data.enabled,
      recipients: data.recipients ? data.recipients.split(',').map(r => r.trim()).filter(Boolean) : [],
      send_time: dayjs().hour(data.send_hour).minute(data.send_minute).second(0),
      digest_enabled: data.digest_enabled,
      digest_time: dayjs().hour(data.digest_hour).minute(data.digest_minute).second(0),
      service_enabled: data.service_enabled,
      service_recipients: data.service_recipients
        ? data.service_recipients.split(',').map(r => r.trim()).filter(Boolean) : [],
      service_reminder_km: data.service_reminder_km,
      service_time: dayjs().hour(data.service_hour).minute(data.service_minute).second(0),
    });
    setStatus(data);
  };

  useEffect(() => {
    getReportConfig()
      .then(res => apply(res.data))
      .catch(() => message.error('Failed to load email settings'))
      .finally(() => setLoading(false));
  }, [form]); // eslint-disable-line

  const handleSave = async (values) => {
    setSaving(true);
    try {
      const res = await updateReportConfig({
        enabled: values.enabled,
        recipients: (values.recipients || []).join(','),
        send_hour: values.send_time.hour(),
        send_minute: values.send_time.minute(),
        digest_enabled: values.digest_enabled,
        digest_hour: values.digest_time.hour(),
        digest_minute: values.digest_time.minute(),
        service_enabled: values.service_enabled,
        service_recipients: (values.service_recipients || []).join(','),
        service_reminder_km: values.service_reminder_km,
        service_hour: values.service_time.hour(),
        service_minute: values.service_time.minute(),
      });
      apply(res.data);
      message.success('Email settings saved');
    } catch (err) {
      message.error(err.response?.data?.error || 'Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  const label = (text) => <span style={{ color: colors.textSecondary }}>{text}</span>;
  const heading = (text, on, error) => (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', margin: '8px 0 12px' }}>
      <span style={{ color: colors.textPrimary, fontWeight: 700 }}>{text}</span>
      <LastSent on={on} error={error} />
    </div>
  );

  return (
    <div style={{ maxWidth: 520 }}>
      <p style={{ color: colors.textSecondary, marginBottom: 20, fontSize: 13 }}>
        These emails are sent automatically once a day at the times below (Oman time) — no server setup needed.
        If the mail server is unreachable, sending is retried every 15 minutes the same day.
      </p>

      <Form form={form} layout="vertical" onFinish={handleSave} disabled={loading}>
        {heading('Daily Operations Report', status.last_sent_on, status.last_error)}
        <Form.Item name="enabled" label={label('Send automatically')} valuePropName="checked">
          <Switch checkedChildren="On" unCheckedChildren="Off" />
        </Form.Item>
        <Form.Item
          name="recipients"
          label={label('Recipients')}
          help={<span style={{ color: colors.textSecondary, fontSize: 12 }}>Press Enter after each email address</span>}
        >
          <Select mode="tags" tokenSeparators={[',', ' ']} placeholder="e.g. manager@company.com" open={false} suffixIcon={null} />
        </Form.Item>
        <Form.Item name="send_time" label={label('Send at (Oman time)')} rules={[{ required: true, message: 'Required' }]}>
          <TimePicker format="HH:mm" minuteStep={5} style={{ width: '100%' }} />
        </Form.Item>

        <div style={{ borderTop: `1px solid ${colors.border}`, margin: '24px 0 8px' }} />
        {heading('Document Expiry Digest', status.digest_last_sent_on, status.digest_last_error)}
        <p style={{ color: colors.textSecondary, fontSize: 12, marginTop: -4 }}>
          One email per department, sent to the “Expiry Alert Recipients” set under Masters → Departments.
          Skipped on days with nothing expiring or missing.
        </p>
        <Form.Item name="digest_enabled" label={label('Send automatically')} valuePropName="checked">
          <Switch checkedChildren="On" unCheckedChildren="Off" />
        </Form.Item>
        <Form.Item name="digest_time" label={label('Send at (Oman time)')} rules={[{ required: true, message: 'Required' }]}>
          <TimePicker format="HH:mm" minuteStep={5} style={{ width: '100%' }} />
        </Form.Item>

        <div style={{ borderTop: `1px solid ${colors.border}`, margin: '24px 0 8px' }} />
        {heading('Service Reminders (Maintenance Plan)', status.service_last_sent_on, status.service_last_error)}
        <p style={{ color: colors.textSecondary, fontSize: 12, marginTop: -4 }}>
          A truck is listed once when it comes within the distance below of its next service, then every day
          once it is past it, until the service is recorded. Covers every department in the plan.
          Skipped on days with nothing to report. Send it after the daily IVMS km refresh (05:00 by default).
        </p>
        <Form.Item name="service_enabled" label={label('Send automatically')} valuePropName="checked">
          <Switch checkedChildren="On" unCheckedChildren="Off" />
        </Form.Item>
        <Form.Item
          name="service_recipients"
          label={label('Recipients')}
          help={<span style={{ color: colors.textSecondary, fontSize: 12 }}>Press Enter after each email address</span>}
        >
          <Select mode="tags" tokenSeparators={[',', ' ']} placeholder="e.g. workshop.manager@company.com" open={false} suffixIcon={null} />
        </Form.Item>
        <Form.Item name="service_reminder_km" label={label('Remind when the next service is within (km)')}
          rules={[{ required: true, message: 'Required' }]}>
          <InputNumber min={1} max={50000} step={100} style={{ width: '100%' }}
            formatter={v => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : '')}
            parser={v => (v || '').replace(/[^\d]/g, '')} />
        </Form.Item>
        <Form.Item name="service_time" label={label('Send at (Oman time)')} rules={[{ required: true, message: 'Required' }]}>
          <TimePicker format="HH:mm" minuteStep={5} style={{ width: '100%' }} />
        </Form.Item>
        <Button style={{ marginBottom: 16 }} onClick={() => previewServiceReminders()
          .catch(() => message.error('Could not build the preview'))}>
          Preview today's email
        </Button>

        <Form.Item>
          <Button type="primary" htmlType="submit" loading={saving}>Save Settings</Button>
        </Form.Item>
      </Form>
    </div>
  );
};

// ─── Admin Page ───────────────────────────────────────────────────────────────

const Admin = () => {
  const tabItems = [
    {
      key: 'users',
      label: <Space><UserOutlined />Users</Space>,
      children: <UsersTab />,
    },
    {
      key: 'email-report',
      label: <Space><MailOutlined />Email Settings</Space>,
      children: <EmailReportTab />,
    },
  ];

  return (
    <>
      <div style={{ marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          ADMIN
        </span>
      </div>
      <Tabs defaultActiveKey="users" items={tabItems} />
    </>
  );
};

export default Admin;
