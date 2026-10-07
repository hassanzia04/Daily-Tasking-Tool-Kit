import React, { useState, useEffect } from 'react';
import { Table, Button, Drawer, Form, Input, InputNumber, Select, Switch, Space, Popconfirm, Tag, Segmented, message } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import { createDocumentType, updateDocumentType, deleteDocumentType, APPLIES_LABEL } from '../../api/documents';
import { fetchAllPages } from '../../api/pagination';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';

const RULE_LABEL = { printed: 'Printed', validity: 'Issue + validity', none: 'No expiry' };

const DocumentTypes = () => {
  const { isHod, canEdit } = useAccess();
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [kind, setKind] = useState('truck');
  const [editing, setEditing] = useState(null);   // null closed, {} new, record
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();
  const rule = Form.useWatch('expiry_rule', form);

  const load = async () => {
    setLoading(true);
    try {
      setData(await fetchAllPages('/documents/types/'));
    } catch {
      message.error('Failed to load document types');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const openDrawer = (record = null) => {
    form.resetFields();
    form.setFieldsValue(record || {
      applies_to: kind, expiry_rule: 'printed', warning_days: 30, mandatory: true,
      blocks_trips: isHod, is_active: true, opal_only: false, sort_order: 100,
    });
    setEditing(record || {});
  };

  const handleSave = async (values) => {
    setSaving(true);
    try {
      if (editing.id) await updateDocumentType(editing.id, values);
      else await createDocumentType(values);
      message.success('Saved');
      setEditing(null);
      load();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteDocumentType(id);
      load();
    } catch (err) {
      message.error(errorText(err, 'Cannot delete — mark it inactive instead'));
    }
  };

  const columns = [
    {
      title: 'Document', dataIndex: 'name',
      render: (t, r) => (
        <span style={{ color: r.is_active ? colors.textPrimary : colors.textSecondary, fontWeight: 600 }}>
          {t}{!r.is_active && <Tag style={{ marginLeft: 6 }}>Inactive</Tag>}
        </span>
      ),
    },
    { title: 'Required for', dataIndex: 'opal_only', width: 120, render: (v) => (v ? <Tag color="gold">OPAL only</Tag> : <Tag>All</Tag>) },
    {
      title: 'Expiry', key: 'expiry', width: 170,
      render: (_, r) => `${RULE_LABEL[r.expiry_rule]}${r.validity_months ? ` (${r.validity_months} mo${r.expiry_rule === 'printed' ? ' fallback' : ''})` : ''}`,
    },
    { title: 'Sides', dataIndex: 'sides', width: 70, render: (v) => (v ? v : 'Any') },
    { title: 'Warn', dataIndex: 'warning_days', width: 70, render: (v) => `${v} d` },
    { title: 'Blocks trips', dataIndex: 'blocks_trips', width: 100, render: (v) => (v ? 'Yes' : 'No') },
    {
      title: 'Accepted categories', dataIndex: 'accepted_endorsements',
      render: (t) => t || <span style={{ color: colors.textSecondary }}>—</span>,
    },
    { title: 'Filed', dataIndex: 'document_count', width: 70 },
    canEdit && {
      title: '', key: 'actions', width: 80,
      render: (_, r) => (
        <Space>
          <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openDrawer(r)} />
          {isHod && (
            <Popconfirm title="Delete this document type?" onConfirm={() => handleDelete(r.id)} okText="Delete" okButtonProps={{ danger: true }}>
              <Button type="text" size="small" danger icon={<DeleteOutlined />} disabled={r.document_count > 0} />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ].filter(Boolean);

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>DOCUMENT TYPES</span>
        <Space>
          <Segmented value={kind} onChange={setKind}
            options={Object.entries(APPLIES_LABEL).map(([value, label]) => ({ value, label: `${label}s` }))} />
          {canEdit && <Button type="primary" icon={<PlusOutlined />} onClick={() => openDrawer()}>Add Type</Button>}
        </Space>
      </div>

      <Table columns={columns} dataSource={data.filter((t) => t.applies_to === kind)} rowKey="id"
        loading={loading} size="small" pagination={false} />

      <Drawer title={editing?.id ? 'Edit Document Type' : 'Add Document Type'} open={!!editing}
        onClose={() => setEditing(null)} width={480}
        footer={<div style={{ textAlign: 'right' }}><Space>
          <Button onClick={() => setEditing(null)}>Cancel</Button>
          <Button type="primary" loading={saving} onClick={() => form.submit()}>Save</Button>
        </Space></div>}>
        <Form form={form} layout="vertical" onFinish={handleSave}>
          <Form.Item name="name" label="Name" rules={[{ required: true, message: 'Required' }]}><Input /></Form.Item>
          <Form.Item name="applies_to" label="Applies to" rules={[{ required: true }]}>
            <Select options={Object.entries(APPLIES_LABEL).map(([value, label]) => ({ value, label }))} disabled={!!editing?.document_count} />
          </Form.Item>
          <Form.Item name="opal_only" label="OPAL only" valuePropName="checked"
            extra="Only required for OPAL-certified drivers/vehicles and OPAL-only departments.">
            <Switch />
          </Form.Item>
          <Form.Item name="expiry_rule" label="Expiry">
            <Select options={Object.entries(RULE_LABEL).map(([value, label]) => ({ value, label }))} />
          </Form.Item>
          {rule !== 'none' && (
            <Form.Item name="validity_months" label="Validity (months)"
              extra={rule === 'printed' ? 'Optional — used only when a document has no printed expiry.' : null}
              rules={rule === 'validity' ? [{ required: true, message: 'Required' }] : []}>
              <InputNumber min={1} max={240} style={{ width: '100%' }} />
            </Form.Item>
          )}
          <Form.Item name="sides" label="Sides"
            extra="Cards with a front and back: 2. A document cannot be filed until every side is added.">
            <Select allowClear placeholder="Any number of pages"
              options={[{ value: 1, label: '1 — single page' }, { value: 2, label: '2 — front and back' }]} />
          </Form.Item>
          <Form.Item name="warning_days" label="Warn this many days before expiry"><InputNumber min={0} max={365} style={{ width: '100%' }} /></Form.Item>
          <Form.Item name="accepted_endorsements" label="Accepted categories"
            extra='Comma-separated. For cards with a category table, e.g. "Heavy Vehicle - Articulated, Heavy Vehicle - Professional".'>
            <Input />
          </Form.Item>
          <Form.Item name="ai_hints" label="How to recognise it (for the reader)"><Input.TextArea rows={3} /></Form.Item>
          <Space size={24}>
            <Form.Item name="mandatory" label="Mandatory" valuePropName="checked"><Switch /></Form.Item>
            <Form.Item name="blocks_trips" label="Blocks trips" valuePropName="checked"
              tooltip={isHod ? null : 'Only HOD can change this'}>
              <Switch disabled={!isHod} />
            </Form.Item>
            <Form.Item name="is_active" label="Active" valuePropName="checked"><Switch /></Form.Item>
          </Space>
          <Form.Item name="sort_order" label="Display order"
            extra="Lower numbers are listed first — columns on the Compliance page, rows in a vehicle's documents and the compliance pack. Use gaps (10, 20, 30…) so new types can slot in between.">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default DocumentTypes;
