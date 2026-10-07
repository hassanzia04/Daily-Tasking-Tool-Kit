import React, { useEffect, useState } from 'react';
import { Modal, Table, Tag, Button, Space, Spin, message } from 'antd';
import { EyeOutlined, DownloadOutlined, FilePdfOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { getCompliance, openDocument, downloadPack, blobErrorText, STATUS_META } from '../api/documents';
import { colors } from '../theme';

// Documents for one driver, one vehicle, or a truck with its paired trailer.
// assets: { drivers: [id], vehicles: [id] }
const AssetDocumentsModal = ({ open, title, assets, onClose }) => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(false);
  const [packing, setPacking] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    getCompliance(assets)
      .then((res) => setData(res.data))
      .catch(() => message.error('Failed to load documents'))
      .finally(() => setLoading(false));
  }, [open, assets]);

  const pack = async () => {
    setPacking(true);
    try {
      await downloadPack(assets);
    } catch (err) {
      message.error(await blobErrorText(err, 'Could not build the pack'));
    } finally {
      setPacking(false);
    }
  };

  const view = async (id, download) => {
    try {
      await openDocument(id, { download });
    } catch (err) {
      message.error(await blobErrorText(err, 'Could not open the document'));
    }
  };

  const columns = [
    {
      title: 'Document', dataIndex: 'document_type_name',
      render: (t, r) => <Space size={4}>{t}{r.opal_only && <Tag color="gold" style={{ fontSize: 10 }}>OPAL</Tag>}</Space>,
    },
    { title: 'Number', key: 'number', render: (_, r) => r.document?.number || '—' },
    {
      title: 'Expiry', key: 'expiry', width: 110,
      render: (_, r) => (r.document?.expiry_date ? dayjs(r.document.expiry_date).format('DD/MM/YYYY') : '—'),
    },
    {
      title: 'Status', dataIndex: 'status', width: 150,
      render: (v) => <Tag color={STATUS_META[v]?.color}>{STATUS_META[v]?.label || v}</Tag>,
    },
    {
      title: '', key: 'actions', width: 80,
      render: (_, r) => r.document && (
        <Space size={0}>
          <Button type="text" size="small" icon={<EyeOutlined />} onClick={() => view(r.document.id, false)} />
          <Button type="text" size="small" icon={<DownloadOutlined />} onClick={() => view(r.document.id, true)} />
        </Space>
      ),
    },
  ];

  return (
    <Modal open={open} title={title} onCancel={onClose} width={760}
      footer={<Space>
        <Button onClick={onClose}>Close</Button>
        <Button type="primary" icon={<FilePdfOutlined />} loading={packing} onClick={pack}>Compliance pack (PDF)</Button>
      </Space>}>
      {loading ? <div style={{ textAlign: 'center', padding: 40 }}><Spin /></div> : data.map((asset) => (
        <div key={`${asset.kind}-${asset.id}`} style={{ marginBottom: 16 }}>
          {data.length > 1 && <div style={{ color: colors.textPrimary, fontWeight: 700, marginBottom: 6 }}>{asset.label}</div>}
          <Table columns={columns} dataSource={asset.rows} rowKey="document_type" size="small" pagination={false} />
        </div>
      ))}
    </Modal>
  );
};

export default AssetDocumentsModal;
