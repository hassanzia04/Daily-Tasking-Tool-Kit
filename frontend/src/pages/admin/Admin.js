import React, { useState, useEffect } from 'react';
import {
  Table, Button, Drawer, Form, Input, Switch, Space, Popconfirm,
  Tag, message, Tabs, TimePicker, Select,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UserOutlined, MailOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { getUsers, createUser, updateUser, deleteUser, getReportConfig, updateReportConfig } from '../../api/admin';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';

const { Option } = Select;

const ROLES = [
  { value: 'hod', label: 'HOD', color: 'gold' },
  { value: 'management', label: 'Management', color: 'blue' },
  { value: 'operations', label: 'Operations', color: 'green' },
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
  const [form] = Form.useForm();
  const allDepartments = Form.useWatch('all_departments', form);

  const load = async () => {
    setLoading(true);
    try {
      const [res, depts] = await Promise.all([getUsers(), fetchAllPages('/core/departments/')]);
      setUsers(res.data);
      setDepartments(depts);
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
      render: (_, r) => r.all_departments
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
            extra={editing?.is_superuser ? 'Admins always have HOD access.' : 'Management is read-only. Only HOD manages departments.'}
          >
            <Select disabled={editing?.is_superuser}>
              {ROLES.map(r => <Option key={r.value} value={r.value}>{r.label}</Option>)}
            </Select>
          </Form.Item>
          <Form.Item
            name="all_departments"
            label={<span style={{ color: colors.textSecondary }}>Access to all departments</span>}
            valuePropName="checked"
          >
            <Switch disabled={editing?.is_superuser} />
          </Form.Item>
          {allDepartments === false && (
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

const EmailReportTab = () => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  useEffect(() => {
    getReportConfig()
      .then(res => {
        const { enabled, recipients, send_hour, send_minute } = res.data;
        form.setFieldsValue({
          enabled,
          recipients: recipients ? recipients.split(',').map(r => r.trim()).filter(Boolean) : [],
          send_time: dayjs().hour(send_hour).minute(send_minute).second(0),
        });
      })
      .catch(() => message.error('Failed to load report config'))
      .finally(() => setLoading(false));
  }, [form]);

  const handleSave = async (values) => {
    setSaving(true);
    try {
      await updateReportConfig({
        enabled: values.enabled,
        recipients: (values.recipients || []).join(','),
        send_hour: values.send_time.hour(),
        send_minute: values.send_time.minute(),
      });
      message.success('Report settings saved');
    } catch (err) {
      message.error(err.response?.data?.error || 'Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ maxWidth: 480 }}>
      <p style={{ color: colors.textSecondary, marginBottom: 24, fontSize: 13 }}>
        Configure whether the automated daily operations report is sent, who receives it, and at what time the cron job should send it.
        The send time is advisory — update your server cron job to match.
      </p>

      <Form form={form} layout="vertical" onFinish={handleSave} disabled={loading}>
        <Form.Item
          name="enabled"
          label={<span style={{ color: colors.textSecondary }}>Automated Daily Report</span>}
          valuePropName="checked"
        >
          <Switch checkedChildren="On" unCheckedChildren="Off" />
        </Form.Item>

        <Form.Item
          name="recipients"
          label={<span style={{ color: colors.textSecondary }}>Recipients</span>}
          help={<span style={{ color: colors.textSecondary, fontSize: 12 }}>Press Enter after each email address</span>}
        >
          <Select
            mode="tags"
            tokenSeparators={[',', ' ']}
            placeholder="e.g. manager@company.com"
            open={false}
            suffixIcon={null}
          />
        </Form.Item>

        <Form.Item
          name="send_time"
          label={<span style={{ color: colors.textSecondary }}>Send Time (server local time)</span>}
          rules={[{ required: true, message: 'Required' }]}
        >
          <TimePicker format="HH:mm" minuteStep={5} style={{ width: '100%' }} />
        </Form.Item>

        <Form.Item>
          <Button type="primary" htmlType="submit" loading={saving}>
            Save Settings
          </Button>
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
      label: <Space><MailOutlined />Daily Email Report</Space>,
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
