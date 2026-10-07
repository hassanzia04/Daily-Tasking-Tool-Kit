import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Table, Button, Space, Tag, Select, Input, Switch, Drawer, Form, DatePicker, Upload, Popconfirm,
  Dropdown, Tooltip, Checkbox, message,
} from 'antd';
import {
  PlusOutlined, EyeOutlined, DownloadOutlined, EditOutlined, DeleteOutlined, UploadOutlined,
  FilePdfOutlined, FileZipOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import {
  createDocument, updateDocument, deleteDocument, openDocument, downloadBundle, blobErrorText,
  STATUS_META, APPLIES_LABEL,
} from '../../api/documents';
import { fetchAllPages } from '../../api/pagination';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';
import { colors } from '../../theme';
import { acceptedList } from './rules';

const fmt = (d) => (d ? dayjs(d).format('DD/MM/YYYY') : '—');

const Records = () => {
  const { canEdit } = useAccess();
  const [docs, setDocs] = useState([]);
  const [types, setTypes] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [drivers, setDrivers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState({ kind: null, type: null, status: null, department: null, q: '' });
  const [history, setHistory] = useState(false);
  const [selectedKeys, setSelectedKeys] = useState([]);

  const [drawer, setDrawer] = useState(null);   // 'add' | document being edited
  const [saving, setSaving] = useState(false);
  const [file, setFile] = useState(null);
  const [form] = Form.useForm();
  const kind = Form.useWatch('kind', form);
  const typeId = Form.useWatch('document_type', form);
  useUnsavedWarning(!!drawer);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setDocs(await fetchAllPages('/documents/documents/', history ? { history: true } : {}));
    } catch {
      message.error('Failed to load documents');
    } finally {
      setLoading(false);
    }
  }, [history]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    Promise.all([
      fetchAllPages('/documents/types/'), fetchAllPages('/core/departments/'),
      fetchAllPages('/fleet/vehicles/'), fetchAllPages('/drivers/drivers/'),
    ]).then(([t, d, v, dr]) => { setTypes(t); setDepartments(d); setVehicles(v); setDrivers(dr); })
      .catch(() => {});
  }, []);

  const visible = useMemo(() => docs.filter((d) => {
    const q = filters.q.trim().toLowerCase();
    return (!filters.kind || d.applies_to === filters.kind)
      && (!filters.type || d.document_type_name === filters.type)
      && (!filters.status || d.status === filters.status)
      && (!filters.department || d.department_name === filters.department)
      && (!q || `${d.asset_label} ${d.number}`.toLowerCase().includes(q));
  }), [docs, filters]);

  const open = async (id, download = false) => {
    try {
      await openDocument(id, { download });
    } catch (err) {
      message.error(await blobErrorText(err, 'Could not open the document'));
    }
  };

  const bundle = async (format) => {
    try {
      await downloadBundle(selectedKeys, format);
    } catch (err) {
      message.error(await blobErrorText(err, 'Download failed'));
    }
  };

  // ── Add / edit ────────────────────────────────────────────────────────────
  const openAdd = () => {
    form.resetFields();
    form.setFieldsValue({ kind: 'truck', endorsements: [] });
    setFile(null);
    setDrawer('add');
  };

  const openEdit = (doc) => {
    form.resetFields();
    form.setFieldsValue({
      number: doc.number, notes: doc.notes,
      issue_date: doc.issue_date ? dayjs(doc.issue_date) : null,
      expiry_date: doc.expiry_date ? dayjs(doc.expiry_date) : null,
    });
    setDrawer(doc);
  };

  const handleSave = async (values) => {
    setSaving(true);
    const date = (d) => (d ? d.format('YYYY-MM-DD') : '');
    try {
      if (drawer === 'add') {
        if (!file) { message.error('Attach the document'); return; }
        const data = new FormData();
        data.append('document_type', values.document_type);
        data.append(values.kind === 'driver' ? 'driver' : 'vehicle', values.asset);
        data.append('number', values.number || '');
        if (values.issue_date) data.append('issue_date', date(values.issue_date));
        if (values.expiry_date) data.append('expiry_date', date(values.expiry_date));
        data.append('endorsements', JSON.stringify((values.endorsements || [])
          .filter((e) => e?.name).map((e) => ({ name: e.name, expiry_date: e.expiry_date ? date(e.expiry_date) : null }))));
        data.append('notes', values.notes || '');
        data.append('all_sides', values.all_sides ? 'true' : 'false');
        data.append('file', file);
        const res = await createDocument(data);
        message.success(res.data.filed_as_history ? 'Filed as history (older than the current one)' : 'Document added');
      } else {
        await updateDocument(drawer.id, {
          number: values.number || '', notes: values.notes || '',
          issue_date: values.issue_date ? date(values.issue_date) : null,
          expiry_date: values.expiry_date ? date(values.expiry_date) : null,
        });
        message.success('Saved');
      }
      setDrawer(null);
      load();
    } catch (err) {
      message.error(errorText(err), 6);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteDocument(id);
      message.success('Deleted');
      load();
    } catch (err) {
      message.error(errorText(err, 'Failed to delete'));
    }
  };

  const columns = [
    {
      title: 'Driver / Vehicle', dataIndex: 'asset_label',
      sorter: (a, b) => a.asset_label.localeCompare(b.asset_label),
      render: (t, r) => (
        <Space direction="vertical" size={0}>
          <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>
          <span style={{ color: colors.textSecondary, fontSize: 11 }}>{APPLIES_LABEL[r.applies_to]} · {r.department_name}</span>
        </Space>
      ),
    },
    { title: 'Document', dataIndex: 'document_type_name', sorter: (a, b) => a.document_type_name.localeCompare(b.document_type_name) },
    {
      title: 'Number', dataIndex: 'number',
      render: (t, r) => (
        <Space direction="vertical" size={0}>
          <span style={{ fontFamily: 'monospace' }}>{t || '—'}</span>
          {r.endorsements.map((e) => (
            <span key={e.name} style={{ color: colors.textSecondary, fontSize: 11 }}>{e.name}: {fmt(e.expiry_date)}</span>
          ))}
        </Space>
      ),
    },
    { title: 'Issued', dataIndex: 'issue_date', width: 100, render: fmt },
    {
      title: 'Expiry', dataIndex: 'expiry_date', width: 110,
      sorter: (a, b) => (a.expiry_date || '9999').localeCompare(b.expiry_date || '9999'),
      defaultSortOrder: 'ascend',
      render: (v, r) => (
        <Tooltip title={r.expiry_source === 'calculated' ? 'Calculated from the issue date' : r.expiry_source === 'manual' ? 'Entered manually' : null}>
          {fmt(v)}{r.expiry_source === 'calculated' ? ' *' : ''}
        </Tooltip>
      ),
    },
    {
      title: 'Status', dataIndex: 'status', width: 120,
      render: (v, r) => (
        <Space size={4}>
          <Tag color={STATUS_META[v]?.color}>{STATUS_META[v]?.label || v}</Tag>
          {!r.is_current && <Tag>History</Tag>}
        </Space>
      ),
    },
    {
      title: '', key: 'actions', width: canEdit ? 140 : 70,
      render: (_, r) => (
        <Space size={0}>
          <Button type="text" size="small" icon={<EyeOutlined />} title="View" onClick={() => open(r.id)} />
          <Button type="text" size="small" icon={<DownloadOutlined />} title="Download" onClick={() => open(r.id, true)} />
          {canEdit && (
            <>
              <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openEdit(r)} />
              <Popconfirm title="Delete this document?" description={r.is_current ? 'The previous one (if any) becomes current again.' : null}
                onConfirm={() => handleDelete(r.id)} okText="Delete" okButtonProps={{ danger: true }}>
                <Button type="text" size="small" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </>
          )}
        </Space>
      ),
    },
  ];

  const selectedType = types.find((t) => t.id === typeId);
  const assetChoices = kind === 'driver'
    ? drivers.map((d) => ({ value: d.id, label: `${d.full_name} · ${d.civil_id}` }))
    : vehicles.filter((v) => v.type === kind).map((v) => ({ value: v.id, label: v.reg_no }));

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          DOCUMENT RECORDS
        </span>
        <Space>
          <Dropdown disabled={!selectedKeys.length} menu={{
            items: [
              { key: 'pdf', icon: <FilePdfOutlined />, label: 'One merged PDF', onClick: () => bundle('pdf') },
              { key: 'zip', icon: <FileZipOutlined />, label: 'ZIP of separate files', onClick: () => bundle('zip') },
            ],
          }}>
            <Button icon={<DownloadOutlined />}>Download selected ({selectedKeys.length})</Button>
          </Dropdown>
          {canEdit && <Button type="primary" icon={<PlusOutlined />} onClick={openAdd}>Add manually</Button>}
        </Space>
      </div>

      <Space wrap style={{ marginBottom: 12 }}>
        <Input.Search allowClear placeholder="Plate, name or number" style={{ width: 220 }}
          onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
        <Select allowClear placeholder="Trucks / trailers / drivers" style={{ width: 170 }} value={filters.kind}
          onChange={(v) => setFilters({ ...filters, kind: v || null })}
          options={Object.entries(APPLIES_LABEL).map(([value, label]) => ({ value, label: `${label}s` }))} />
        <Select allowClear placeholder="Document type" style={{ width: 200 }} value={filters.type}
          onChange={(v) => setFilters({ ...filters, type: v || null })}
          options={[...new Set(types.map((t) => t.name))].map((n) => ({ value: n, label: n }))} />
        <Select allowClear placeholder="Status" style={{ width: 130 }} value={filters.status}
          onChange={(v) => setFilters({ ...filters, status: v || null })}
          options={['valid', 'expiring', 'expired', 'invalid'].map((s) => ({ value: s, label: STATUS_META[s].label }))} />
        {departments.length > 1 && (
          <Select allowClear placeholder="Department" style={{ width: 170 }} value={filters.department}
            onChange={(v) => setFilters({ ...filters, department: v || null })}
            options={departments.map((d) => ({ value: d.name, label: d.name }))} />
        )}
        <Space size={6}>
          <Switch size="small" checked={history} onChange={setHistory} />
          <span style={{ color: colors.textSecondary, fontSize: 12 }}>Include history</span>
        </Space>
      </Space>

      <Table
        columns={columns}
        dataSource={visible}
        rowKey="id"
        loading={loading}
        size="small"
        rowSelection={{ selectedRowKeys: selectedKeys, onChange: setSelectedKeys }}
        pagination={{ pageSize: 50, showTotal: (t) => `${t} documents`, showSizeChanger: false }}
      />

      <Drawer
        title={drawer === 'add' ? 'Add document manually' : drawer ? `Edit — ${drawer.asset_label} · ${drawer.document_type_name}` : ''}
        open={!!drawer}
        onClose={() => setDrawer(null)}
        width={460}
        footer={<div style={{ textAlign: 'right' }}><Space>
          <Button onClick={() => setDrawer(null)}>Cancel</Button>
          <Button type="primary" loading={saving} onClick={() => form.submit()}>Save</Button>
        </Space></div>}
      >
        <Form form={form} layout="vertical" onFinish={handleSave}>
          {drawer === 'add' && (
            <>
              <Form.Item name="kind" label="For">
                <Select options={[{ value: 'truck', label: 'Truck' }, { value: 'trailer', label: 'Trailer' }, { value: 'driver', label: 'Driver' }]}
                  onChange={() => form.setFieldsValue({ asset: undefined, document_type: undefined })} />
              </Form.Item>
              <Form.Item name="asset" label={kind === 'driver' ? 'Driver' : 'Vehicle'} rules={[{ required: true, message: 'Required' }]}>
                <Select showSearch optionFilterProp="label" options={assetChoices} />
              </Form.Item>
              <Form.Item name="document_type" label="Document type" rules={[{ required: true, message: 'Required' }]}>
                <Select options={types.filter((t) => t.applies_to === kind && t.is_active).map((t) => ({ value: t.id, label: t.name }))} />
              </Form.Item>
            </>
          )}
          <Form.Item name="number" label="Number"><Input /></Form.Item>
          <Space style={{ width: '100%' }} size={12}>
            <Form.Item name="issue_date" label="Issue date"><DatePicker format="DD/MM/YYYY" /></Form.Item>
            <Form.Item name="expiry_date" label="Expiry date"
              extra={selectedType?.validity_months ? `Blank = issue date + ${selectedType.validity_months} months` : null}>
              <DatePicker format="DD/MM/YYYY" />
            </Form.Item>
          </Space>
          {drawer === 'add' && acceptedList(selectedType).length > 0 && (
            <Form.List name="endorsements">
              {(fields, { add, remove }) => (
                <>
                  <div style={{ color: colors.textSecondary, marginBottom: 6 }}>
                    Categories (accepted: {acceptedList(selectedType).join(' / ')})
                  </div>
                  {fields.map((f) => (
                    <Space key={f.key} align="start">
                      <Form.Item name={[f.name, 'name']} rules={[{ required: true, message: 'Name' }]}><Input placeholder="e.g. Heavy Vehicle - Professional" /></Form.Item>
                      <Form.Item name={[f.name, 'expiry_date']}><DatePicker format="DD/MM/YYYY" /></Form.Item>
                      <Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(f.name)} />
                    </Space>
                  ))}
                  <Button type="dashed" size="small" icon={<PlusOutlined />} onClick={() => add()} style={{ marginBottom: 16 }}>Category</Button>
                </>
              )}
            </Form.List>
          )}
          <Form.Item name="notes" label="Notes"><Input.TextArea rows={2} /></Form.Item>
          {drawer === 'add' && selectedType?.sides > 1 && (
            <Form.Item name="all_sides" valuePropName="checked"
              extra={`${selectedType.name} has ${selectedType.sides} sides — attach a file with every side, or tick this if they are all on one page.`}>
              <Checkbox>Both sides are on this page</Checkbox>
            </Form.Item>
          )}
          {drawer === 'add' && (
            <Form.Item label="File (PDF or photo)" required>
              <Upload maxCount={1} accept=".pdf,.jpg,.jpeg,.png,.webp" beforeUpload={(f) => { setFile(f); return false; }}
                onRemove={() => setFile(null)} fileList={file ? [{ uid: '1', name: file.name, status: 'done' }] : []}>
                <Button icon={<UploadOutlined />}>Choose file</Button>
              </Upload>
            </Form.Item>
          )}
        </Form>
      </Drawer>
    </>
  );
};

export default Records;
