import React, { useState, useEffect, useCallback } from 'react';
import {
  Tabs, Table, Button, Drawer, Form, Input, InputNumber, Select, Switch, Space, Popconfirm,
  Tag, Upload, Alert, Descriptions, Collapse, message,
} from 'antd';
import {
  PlusOutlined, EditOutlined, DeleteOutlined, MinusCircleOutlined, UploadOutlined,
  ReloadOutlined, CheckCircleOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import {
  getServicePlans, createServicePlan, updateServicePlan, deleteServicePlan, getTruckMakes,
  getJobs, createJob, updateJob, deleteJob,
  getPlanSettings, updatePlanSettings, syncNow, importSheet,
} from '../../api/preventive';
import { errorText } from '../../api/core';
import { colors } from '../../theme';
import { fmtKm } from './format';

const { Option } = Select;
const muted = { color: colors.textSecondary, fontSize: 12 };
const kmInput = (props) => (
  <InputNumber min={0} step={1000} style={{ width: '100%' }}
    formatter={v => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : '')}
    parser={v => v.replace(/[^\d]/g, '')} {...props} />
);

// ─── Service rules per make ──────────────────────────────────────────────────

const RulesTab = () => {
  const [plans, setPlans] = useState([]);
  const [makes, setMakes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(undefined);   // undefined = closed, null = new
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [p, m] = await Promise.all([getServicePlans(), getTruckMakes()]);
      setPlans(p.data);
      setMakes(m.data);
    } catch (err) {
      message.error(errorText(err, 'Failed to load service rules'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const open = (plan) => {
    setEditing(plan);
    form.resetFields();
    form.setFieldsValue(plan
      ? { ...plan, make: plan.make ?? 'default' }
      : { interval_km: 20000, first_service_km: 5000, tasks: [] });
  };

  const save = async (values) => {
    setSaving(true);
    const payload = {
      ...values,
      make: values.make === 'default' ? null : values.make,
      first_service_km: values.first_service_km || null,
      tasks: (values.tasks || []).map(t => ({ name: t.name, at_km: t.at_km, repeat: t.repeat !== false })),
    };
    try {
      if (editing) await updateServicePlan(editing.id, payload);
      else await createServicePlan(payload);
      message.success('Service rules saved');
      setEditing(undefined);
      load();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id) => {
    try {
      await deleteServicePlan(id);
      message.success('Deleted');
      load();
    } catch (err) {
      message.error(errorText(err, 'Failed to delete'));
    }
  };

  const taken = new Set(plans.filter(p => p !== editing).map(p => p.make ?? 'default'));

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
        <span style={muted}>
          Each make can have its own service rules. Makes without their own use the default.
        </span>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => open(null)}>Add rules for a make</Button>
      </div>
      <Table
        size="small"
        rowKey="id"
        loading={loading}
        dataSource={plans}
        pagination={false}
        columns={[
          {
            title: 'Make', key: 'make',
            render: (_, p) => p.make ? <b>{p.make_name}</b> : <span><b>Default</b> <span style={muted}>(all other makes)</span></span>,
          },
          { title: '1st Free Service', dataIndex: 'first_service_km', render: v => (v ? `${fmtKm(v)} km` : '—') },
          { title: 'Then every', dataIndex: 'interval_km', render: v => `${fmtKm(v)} km` },
          {
            title: 'Extra tasks', dataIndex: 'tasks',
            render: tasks => tasks.map(t => (
              <Tag key={t.id} color="purple">{t.name} {t.repeat ? 'every' : 'at'} {fmtKm(t.at_km)} km</Tag>
            )),
          },
          { title: 'Trucks in plan', dataIndex: 'truck_count', width: 110 },
          {
            title: '', key: 'actions', width: 80,
            render: (_, p) => (
              <Space>
                <Button type="text" size="small" icon={<EditOutlined />} onClick={() => open(p)} />
                <Popconfirm
                  title={p.make ? `Delete the ${p.make_name} rules? Its trucks fall back to the default.`
                    : 'Delete the default rules? Makes without their own rules will have no plan.'}
                  okText="Delete" okButtonProps={{ danger: true }} onConfirm={() => remove(p.id)}>
                  <Button type="text" size="small" danger icon={<DeleteOutlined />} />
                </Popconfirm>
              </Space>
            ),
          },
        ]}
      />

      <Drawer
        title={editing ? 'Edit service rules' : 'Add service rules'}
        open={editing !== undefined}
        onClose={() => setEditing(undefined)}
        width={480}
        footer={
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setEditing(undefined)}>Cancel</Button>
              <Button type="primary" loading={saving} onClick={() => form.submit()}>Save</Button>
            </Space>
          </div>
        }
      >
        <Form form={form} layout="vertical" onFinish={save}>
          <Form.Item name="make" label="Make" rules={[{ required: true, message: 'Pick a make' }]}>
            <Select placeholder="Select make" disabled={!!editing}>
              <Option value="default" disabled={taken.has('default')}>Default (all other makes)</Option>
              {makes.map(m => (
                <Option key={m.id} value={m.id} disabled={taken.has(m.id)}>
                  {m.name} {m.plan_trucks ? `(${m.plan_trucks} trucks)` : ''}
                </Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item name="first_service_km" label="1st free service at (km)" extra="Leave empty if this make has no free service.">
            {kmInput({ placeholder: 'e.g. 5,000' })}
          </Form.Item>
          <Form.Item name="interval_km" label="Then a service every (km)" rules={[{ required: true, message: 'Required' }]}
            extra="Services are named by km: 20K, 40K, 60K …">
            {kmInput()}
          </Form.Item>
          <div style={{ marginBottom: 8, color: colors.textSecondary }}>Extra tasks at some services</div>
          <Form.List name="tasks">
            {(fields, { add, remove }) => (
              <>
                {fields.map(({ key, name }) => (
                  <Space key={key} align="baseline" style={{ display: 'flex', marginBottom: 4 }}>
                    <Form.Item name={[name, 'name']} rules={[{ required: true, message: 'Name' }]}>
                      <Input placeholder="e.g. Hub Greasing" style={{ width: 150 }} />
                    </Form.Item>
                    <Form.Item name={[name, 'repeat']} initialValue>
                      <Select style={{ width: 80 }}>
                        <Option value>every</Option>
                        <Option value={false}>only at</Option>
                      </Select>
                    </Form.Item>
                    <Form.Item name={[name, 'at_km']} rules={[{ required: true, message: 'km' }]}>
                      {kmInput({ style: { width: 120 }, placeholder: '100,000' })}
                    </Form.Item>
                    <MinusCircleOutlined onClick={() => remove(name)} style={{ color: colors.textSecondary }} />
                  </Space>
                ))}
                <Button type="dashed" icon={<PlusOutlined />} onClick={() => add({ repeat: true })} block>
                  Add task
                </Button>
              </>
            )}
          </Form.List>
          <Form.Item name="notes" label="Notes" style={{ marginTop: 16 }}>
            <Input.TextArea rows={2} placeholder="e.g. Engine oil 15W-40, 4 filters" />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

// ─── One-off jobs ────────────────────────────────────────────────────────────

const JobsTab = () => {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(undefined);
  const [form] = Form.useForm();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setJobs((await getJobs()).data);
    } catch (err) {
      message.error(errorText(err, 'Failed to load jobs'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const open = (job) => {
    setEditing(job);
    form.resetFields();
    form.setFieldsValue(job || { is_active: true });
  };

  const save = async (values) => {
    try {
      if (editing) await updateJob(editing.id, values);
      else await createJob(values);
      message.success('Saved');
      setEditing(undefined);
      load();
    } catch (err) {
      message.error(errorText(err));
    }
  };

  const remove = async (id) => {
    try {
      await deleteJob(id);
      message.success('Deleted');
      load();
    } catch (err) {
      message.error(errorText(err, 'Failed to delete'));
    }
  };

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
        <span style={muted}>
          Jobs done once on every truck (e.g. Cruise Control Deactivation). Each shows as a Done / Pending column on the plan.
        </span>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => open(null)}>Add job</Button>
      </div>
      <Table
        size="small"
        rowKey="id"
        loading={loading}
        dataSource={jobs}
        pagination={false}
        columns={[
          { title: 'Job', dataIndex: 'name', render: (v, j) => <span style={{ fontWeight: 600, opacity: j.is_active ? 1 : 0.5 }}>{v}</span> },
          { title: 'Description', dataIndex: 'description', render: v => <span style={muted}>{v}</span> },
          { title: 'Done on', dataIndex: 'done_count', width: 90, render: v => `${v} trucks` },
          { title: 'Shown', dataIndex: 'is_active', width: 80, render: v => (v ? <Tag color="green">Yes</Tag> : <Tag>Hidden</Tag>) },
          {
            title: '', key: 'actions', width: 80,
            render: (_, j) => (
              <Space>
                <Button type="text" size="small" icon={<EditOutlined />} onClick={() => open(j)} />
                <Popconfirm title="Delete this job and its Done/Pending ticks? Hide it instead to keep the history."
                  okText="Delete" okButtonProps={{ danger: true }} onConfirm={() => remove(j.id)}>
                  <Button type="text" size="small" danger icon={<DeleteOutlined />} />
                </Popconfirm>
              </Space>
            ),
          },
        ]}
      />
      <Drawer
        title={editing ? 'Edit job' : 'Add job'}
        open={editing !== undefined}
        onClose={() => setEditing(undefined)}
        width={420}
        footer={
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={() => setEditing(undefined)}>Cancel</Button>
              <Button type="primary" onClick={() => form.submit()}>Save</Button>
            </Space>
          </div>
        }
      >
        <Form form={form} layout="vertical" onFinish={save}>
          <Form.Item name="name" label="Job" rules={[{ required: true, message: 'Required' }]}>
            <Input placeholder="e.g. Cruise Control Deactivation" />
          </Form.Item>
          <Form.Item name="description" label="Description">
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item name="is_active" label="Show on the plan" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

// ─── IVMS and plan settings ──────────────────────────────────────────────────

const IvmsTab = () => {
  const [data, setData] = useState(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  const load = useCallback(async () => {
    try {
      const res = await getPlanSettings();
      setData(res.data);
      form.setFieldsValue(res.data);
    } catch (err) {
      message.error(errorText(err, 'Failed to load settings'));
    }
  }, [form]);

  useEffect(() => { load(); }, [load]);

  const save = async (values) => {
    setSaving(true);
    try {
      const res = await updatePlanSettings(values);
      setData(res.data);
      message.success('Settings saved');
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const refresh = async () => {
    try {
      const res = await syncNow();
      message.success(res.data.detail);
      load();
    } catch (err) {
      message.error(errorText(err));
    }
  };

  if (!data) return null;

  return (
    <div style={{ maxWidth: 760 }}>
      <Form form={form} layout="inline" onFinish={save} style={{ marginBottom: 20, rowGap: 12 }}>
        <Form.Item name="due_soon_km" label="Due soon within (km)">
          {kmInput({ style: { width: 120 }, step: 500 })}
        </Form.Item>
        <Form.Item name="sync_enabled" label="Daily IVMS refresh" valuePropName="checked">
          <Switch />
        </Form.Item>
        <Form.Item name="sync_hour" label="at (hour)">
          <InputNumber min={0} max={23} style={{ width: 70 }} />
        </Form.Item>
        <Form.Item>
          <Button type="primary" htmlType="submit" loading={saving}>Save</Button>
        </Form.Item>
      </Form>

      {!data.providers.length && (
        <Alert type="info" showIcon style={{ marginBottom: 16 }}
          message="No IVMS provider is connected"
          description="Add MIX_USERNAME, MIX_PASSWORD and MIX_ORGANISATION_ID (MiX) and/or CUETRANS_API_KEY, CUETRANS_USERNAME and CUETRANS_PASSWORD (CueTrans) to the server .env and restart. Until then, trucks use service entries and manual readings only." />
      )}

      <Descriptions column={1} size="small" bordered labelStyle={{ width: 190 }}>
        <Descriptions.Item label="Providers">
          {data.providers.length ? data.providers.map(p => <Tag key={p} color="blue">{p}</Tag>) : '—'}
          {!!data.providers.length && (
            <Button size="small" icon={<ReloadOutlined />} style={{ marginLeft: 8 }} onClick={refresh}
              disabled={!!data.sync_requested_at}>
              {data.sync_requested_at ? 'Refresh requested…' : 'Refresh now'}
            </Button>
          )}
        </Descriptions.Item>
        <Descriptions.Item label="Last refresh">
          {data.last_sync_at ? dayjs(data.last_sync_at).format('DD.MM.YYYY HH:mm') : 'Never'}
          {data.last_sync_result && <div style={muted}>{data.last_sync_result}</div>}
          {data.last_sync_error && <div style={{ color: colors.error, fontSize: 12 }}>Last attempt failed: {data.last_sync_error}</div>}
        </Descriptions.Item>
        <Descriptions.Item label="Plan trucks on IVMS">
          {data.units.length}
        </Descriptions.Item>
        <Descriptions.Item label="Plan trucks without IVMS">
          {data.trucks_without_ivms.length
            ? data.trucks_without_ivms.map(r => <Tag key={r}>{r}</Tag>)
            : <span style={muted}>None</span>}
        </Descriptions.Item>
      </Descriptions>

      <Collapse ghost style={{ marginTop: 12 }} items={[
        {
          key: 'units',
          label: `Linked units (${data.units.length})`,
          children: (
            <Table size="small" rowKey="vehicle" dataSource={data.units} pagination={{ pageSize: 20, hideOnSinglePage: true }}
              columns={[
                { title: 'Truck', dataIndex: 'reg_no' },
                { title: 'Provider', dataIndex: 'provider' },
                { title: 'Name in IVMS', dataIndex: 'name' },
                { title: 'Last trip', dataIndex: 'last_trip_at', render: v => (v ? dayjs(v).format('DD.MM.YYYY HH:mm') : '—') },
              ]} />
          ),
        },
        {
          key: 'unmatched',
          label: `IVMS vehicles with no matching truck (${data.last_sync_unmatched.length})`,
          children: (
            <>
              <div style={{ ...muted, marginBottom: 8 }}>
                Matched by registration as letters + digits (4451 MS = 4451-MS = 4451/MS). These didn't match any
                truck in Masters → Vehicles — other companies' vehicles, or a registration typed differently.
              </div>
              {data.last_sync_unmatched.map(u => <Tag key={`${u.provider}-${u.id}`}>{u.name || u.id}</Tag>)}
            </>
          ),
        },
      ]} />
    </div>
  );
};

// ─── Import the tracking sheet ───────────────────────────────────────────────

const ImportSummary = ({ s }) => (
  <Descriptions column={1} size="small" bordered labelStyle={{ width: 220 }} style={{ marginTop: 12 }}>
    <Descriptions.Item label="Trucks matched">{s.trucks}</Descriptions.Item>
    <Descriptions.Item label="Service entries">{s.services_created} new{s.services_skipped ? `, ${s.services_skipped} already in the system (kept)` : ''}</Descriptions.Item>
    <Descriptions.Item label="Current readings">{s.readings_created}</Descriptions.Item>
    <Descriptions.Item label="Comments">{s.comments_set}</Descriptions.Item>
    <Descriptions.Item label="One-off jobs">
      {s.jobs_created.length ? `New: ${s.jobs_created.join(', ')}. ` : ''}{s.job_statuses_set} Done/Pending ticks
    </Descriptions.Item>
    {!!s.unmatched.length && (
      <Descriptions.Item label="Not found in Vehicles">{s.unmatched.map(r => <Tag key={r} color="red">{r}</Tag>)}</Descriptions.Item>
    )}
    {!!s.not_in_plan.length && (
      <Descriptions.Item label="Department plan is off">
        {s.not_in_plan.map(r => <Tag key={r} color="gold">{r}</Tag>)}
        <div style={muted}>Imported, but hidden until their department's plan is switched on.</div>
      </Descriptions.Item>
    )}
    {!!s.warnings.length && (
      <Descriptions.Item label="Warnings">
        {s.warnings.map((w, i) => <div key={i} style={{ fontSize: 12 }}>{w}</div>)}
      </Descriptions.Item>
    )}
  </Descriptions>
);

const ImportTab = () => {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const run = async (dryRun) => {
    setBusy(true);
    try {
      const res = await importSheet(file, dryRun);
      if (dryRun) setPreview(res.data);
      else {
        setResult(res.data);
        setPreview(null);
        message.success('Tracking sheet imported');
      }
    } catch (err) {
      message.error(errorText(err, 'Import failed'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 760 }}>
      <div style={{ ...muted, marginBottom: 12 }}>
        Upload the Services Tracking Sheet (.xlsx) to bring in the service history. Trucks are matched by
        registration (5865 BK = 5865BK). Nothing already entered is overwritten. You'll see a preview first.
      </div>
      <Space>
        <Upload
          accept=".xlsx,.xlsm"
          maxCount={1}
          beforeUpload={(f) => { setFile(f); setPreview(null); setResult(null); return false; }}
          onRemove={() => { setFile(null); setPreview(null); }}
        >
          <Button icon={<UploadOutlined />}>Choose sheet</Button>
        </Upload>
        <Button disabled={!file} loading={busy && !preview} onClick={() => run(true)}>Preview</Button>
      </Space>
      {preview && (
        <>
          <Alert type="info" showIcon style={{ marginTop: 12 }} message="Preview — nothing saved yet" />
          <ImportSummary s={preview} />
          <Popconfirm title="Import this into the plan?" okText="Import" onConfirm={() => run(false)}>
            <Button type="primary" style={{ marginTop: 12 }} loading={busy} disabled={!preview.services_created && !preview.readings_created && !preview.job_statuses_set && !preview.comments_set}>
              Import
            </Button>
          </Popconfirm>
        </>
      )}
      {result && (
        <>
          <Alert type="success" showIcon icon={<CheckCircleOutlined />} style={{ marginTop: 12 }} message="Imported" />
          <ImportSummary s={result} />
        </>
      )}
    </div>
  );
};

const PlanSettings = () => (
  <>
    <div style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em', marginBottom: 12 }}>
      SERVICE RULES & SETTINGS
    </div>
    <Tabs items={[
      { key: 'rules', label: 'Service Rules', children: <RulesTab /> },
      { key: 'jobs', label: 'One-off Jobs', children: <JobsTab /> },
      { key: 'ivms', label: 'IVMS & Settings', children: <IvmsTab /> },
      { key: 'import', label: 'Import Sheet', children: <ImportTab /> },
    ]} />
  </>
);

export default PlanSettings;
