import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Table, Button, Upload, Space, Tag, Popconfirm, Segmented, Alert, Progress, Checkbox, message } from 'antd';
import { InboxOutlined, DeleteOutlined, FileSearchOutlined, ReloadOutlined, EditOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { uploadSources, deleteSource, reviewByHand } from '../../api/documents';
import { fetchAllPages } from '../../api/pagination';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';

const STATUS = {
  queued: { color: 'default', label: 'Queued' },
  processing: { color: 'processing', label: 'Reading…' },
  review: { color: 'gold', label: 'Ready for review' },
  completed: { color: 'green', label: 'Completed' },
  failed: { color: 'red', label: 'Failed' },
};

const WAITING = ['queued', 'processing'];
// Still waiting this long → the reader (API or worker) is probably down
const STUCK_MINUTES = 3;

const Inbox = () => {
  const navigate = useNavigate();
  const { canEdit } = useAccess();
  const [sources, setSources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('open');
  const [pending, setPending] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [skipReader, setSkipReader] = useState(false);

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      setSources(await fetchAllPages('/documents/sources/', filter === 'all' ? {} : { status: filter }));
    } catch {
      if (!quiet) message.error('Failed to load the inbox');
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => { load(); }, [load]);

  // Keep refreshing while the worker is reading uploads
  const busy = sources.some((s) => WAITING.includes(s.status));
  const stuck = sources.some((s) => WAITING.includes(s.status)
    && dayjs().diff(dayjs(s.processing_started_at || s.created_at), 'minute') >= STUCK_MINUTES);
  useEffect(() => {
    if (!busy) return undefined;
    const timer = setInterval(() => load(true), 4000);
    return () => clearInterval(timer);
  }, [busy, load]);

  const handleUpload = async () => {
    setUploading(true);
    setProgress(0);
    try {
      const res = await uploadSources(pending, (e) => setProgress(Math.round((e.loaded / (e.total || 1)) * 100)), !skipReader);
      message.success(`${res.data.created.length} file(s) added — ${skipReader ? 'ready to file by hand' : 'reading now'}`);
      res.data.errors.forEach((e) => message.warning(e, 6));
      setPending([]);
      load();
    } catch (err) {
      const errors = err?.response?.data?.errors;
      if (errors?.length) errors.forEach((e) => message.error(e, 6));
      else message.error(errorText(err, 'Upload failed'));
    } finally {
      setUploading(false);
    }
  };

  const handleReviewByHand = async (id) => {
    try {
      const res = await reviewByHand(id);
      if (res.data.status === 'review' || res.data.status === 'completed') navigate(`/documents/inbox/${id}`);
      else load();
    } catch (err) {
      message.error(errorText(err, 'Could not open this upload'));
      load();
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteSource(id);
      load();
    } catch (err) {
      message.error(errorText(err, 'Failed to delete'));
    }
  };

  const columns = [
    {
      title: 'File',
      dataIndex: 'original_name',
      render: (t, r) => (['queued', 'processing', 'failed'].includes(r.status)
        ? <span style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</span>
        : (
          <Button type="link" style={{ padding: 0, fontWeight: 600 }} onClick={() => navigate(`/documents/inbox/${r.id}`)}>
            {t}
          </Button>
        )),
    },
    { title: 'Pages', dataIndex: 'page_count', width: 70 },
    {
      title: 'Status',
      dataIndex: 'status',
      width: 170,
      render: (v, r) => (
        <Space direction="vertical" size={0}>
          <Tag color={STATUS[v]?.color}>{STATUS[v]?.label || v}</Tag>
          {r.error && <span style={{ color: colors.amber, fontSize: 11 }}>{r.error}</span>}
        </Space>
      ),
    },
    {
      title: 'Documents',
      key: 'counts',
      render: (_, r) => r.counts.total ? (
        <Space size={4}>
          <Tag>{r.counts.total} found</Tag>
          {r.counts.confirmed > 0 && <Tag color="green">{r.counts.confirmed} filed</Tag>}
          {r.counts.pending > 0 && <Tag color="gold">{r.counts.pending} to review</Tag>}
          {r.counts.skipped > 0 && <Tag>{r.counts.skipped} skipped</Tag>}
        </Space>
      ) : <span style={{ color: colors.textSecondary }}>—</span>,
    },
    { title: 'Uploaded by', dataIndex: 'uploaded_by_name', width: 120 },
    {
      title: 'Uploaded', dataIndex: 'created_at', width: 140,
      render: (v) => dayjs(v).format('DD/MM/YYYY HH:mm'),
    },
    {
      title: '',
      key: 'actions',
      width: 120,
      render: (_, r) => (
        <Space>
          {canEdit && WAITING.includes(r.status) && (
            <Popconfirm title="Review by hand?"
              description="Stop waiting for the AI reader. You add each document yourself."
              onConfirm={() => handleReviewByHand(r.id)} okText="Review by hand">
              <Button type="text" size="small" icon={<EditOutlined />} title="Review by hand" />
            </Popconfirm>
          )}
          <Button type="text" size="small" icon={<FileSearchOutlined />} title="Review"
            disabled={!['review', 'completed'].includes(r.status)}
            onClick={() => navigate(`/documents/inbox/${r.id}`)} />
          {canEdit && (
            <Popconfirm title="Delete this upload?" description="Documents already filed from it are kept."
              onConfirm={() => handleDelete(r.id)} okText="Delete" okButtonProps={{ danger: true }}>
              <Button type="text" size="small" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ color: colors.textPrimary, fontSize: 15, fontWeight: 700, letterSpacing: '0.05em' }}>
          DOCUMENT INBOX
        </span>
        <Space>
          <Segmented size="small" value={filter} onChange={setFilter}
            options={[{ label: 'Open', value: 'open' }, { label: 'Completed', value: 'completed' }, { label: 'All', value: 'all' }]} />
          <Button icon={<ReloadOutlined />} onClick={() => load()} />
        </Space>
      </div>

      {canEdit && (
        <div style={{ marginBottom: 20 }}>
          <Upload.Dragger
            multiple
            accept=".pdf,.jpg,.jpeg,.png,.webp,.tif,.tiff"
            fileList={pending.map((f) => ({ uid: f.uid, name: f.name, status: 'done' }))}
            beforeUpload={(file) => { setPending((prev) => [...prev, file]); return false; }}
            onRemove={(file) => setPending((prev) => prev.filter((f) => f.uid !== file.uid))}
            style={{ background: colors.bgContainer }}
          >
            <p className="ant-upload-drag-icon"><InboxOutlined style={{ color: colors.primary }} /></p>
            <p style={{ color: colors.textPrimary }}>Drop scans here — single documents, bundles or whole folders</p>
            <p style={{ color: colors.textSecondary, fontSize: 12 }}>
              PDFs or photos. The reader finds each document, the driver/vehicle and the dates; you check and confirm.
            </p>
          </Upload.Dragger>
          {pending.length > 0 && (
            <Space style={{ marginTop: 10 }}>
              <Button type="primary" loading={uploading} onClick={handleUpload}>
                Upload {pending.length} file{pending.length > 1 ? 's' : ''}
              </Button>
              <Button onClick={() => setPending([])} disabled={uploading}>Clear</Button>
              <Checkbox checked={skipReader} onChange={(e) => setSkipReader(e.target.checked)} disabled={uploading}
                style={{ color: colors.textSecondary }}>
                Skip the AI reader (file by hand)
              </Checkbox>
              {uploading && <Progress percent={progress} size="small" style={{ width: 160 }} />}
            </Space>
          )}
        </div>
      )}

      {busy && !stuck && (
        <Alert type="info" showIcon style={{ marginBottom: 12 }}
          message="Reading uploads — this page refreshes by itself. Large bundles take a minute or two." />
      )}
      {stuck && (
        <Alert type="warning" showIcon style={{ marginBottom: 12 }}
          message="The AI reader is taking longer than usual — it may be down."
          description={<>No need to wait: use <EditOutlined /> Review by hand on the upload and file the documents yourself.</>} />
      )}

      <Table
        columns={columns}
        dataSource={sources}
        rowKey="id"
        loading={loading}
        size="small"
        pagination={{ pageSize: 30, showTotal: (t) => `${t} uploads`, showSizeChanger: false }}
      />
    </>
  );
};

export default Inbox;
