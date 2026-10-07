import React, { useEffect, useState } from 'react';
import { Modal, Input, Button, Space, Tag, Typography, message } from 'antd';
import { SafetyCertificateOutlined, SendOutlined, CheckOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { requestOverride } from '../api/documents';
import { errorText } from '../api/core';
import { colors } from '../theme';

const { Text } = Typography;

const STATUS_TEXT = { missing: 'not on file', expired: 'expired', invalid: 'no accepted category' };

// Lists trips the document check stopped. Operations can ask HOD for a one-trip
// override; HOD can override on the spot (with a reason) and save.
// blocked: [{ key, label, date, payload, issues, canOverride }]
const TripDocumentCheckModal = ({ blocked, onClose, onOverrideSave, onRequested }) => {
  const [reasons, setReasons] = useState({});
  const [busy, setBusy] = useState(null);
  const [done, setDone] = useState({});

  useEffect(() => { if (!blocked.length) { setReasons({}); setDone({}); } }, [blocked.length]);

  const reasonOf = (key) => (reasons[key] || '').trim();

  const request = async (item) => {
    setBusy(item.key);
    try {
      await requestOverride({
        date: item.payload.date, driver: item.payload.driver, truck: item.payload.truck,
        trailer: item.payload.trailer || null, project: item.payload.project, reason: reasonOf(item.key),
      });
      setDone((prev) => ({ ...prev, [item.key]: 'requested' }));
      message.success('Override requested — save the trip again once HOD approves it');
      onRequested?.(item);
    } catch (err) {
      message.error(errorText(err, 'Request failed'), 6);
    } finally {
      setBusy(null);
    }
  };

  const overrideSave = async (item) => {
    setBusy(item.key);
    try {
      await onOverrideSave(item, reasonOf(item.key));
      setDone((prev) => ({ ...prev, [item.key]: 'saved' }));
    } catch (err) {
      message.error(errorText(err, 'Save failed'), 6);
    } finally {
      setBusy(null);
    }
  };

  return (
    <Modal
      open={blocked.length > 0}
      onCancel={onClose}
      width={720}
      title={<Space><SafetyCertificateOutlined style={{ color: colors.error }} />
        <span>{blocked.length} trip{blocked.length > 1 ? 's' : ''} stopped by the document check</span></Space>}
      footer={<Button onClick={onClose}>Close</Button>}
    >
      <Text type="secondary" style={{ fontSize: 12 }}>
        These trips stay as unsaved rows. Renew the documents (Documents → Inbox), or get a one-trip HOD override.
      </Text>
      {blocked.map((item) => (
        <div key={item.key} style={{
          background: colors.bgBase, border: `1px solid ${colors.border}`, borderRadius: 6, padding: 12, marginTop: 12,
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
            <Text strong style={{ color: colors.textPrimary }}>{item.label}</Text>
            <Text type="secondary" style={{ fontSize: 12 }}>{dayjs(item.payload.date).format('DD/MM/YYYY')}</Text>
          </div>
          {item.issues.map((i) => (
            <div key={`${i.asset}-${i.document_type}`} style={{ fontSize: 12, color: colors.textPrimary, padding: '2px 0' }}>
              <Tag color={i.status === 'missing' ? 'default' : 'red'} style={{ fontSize: 11 }}>{STATUS_TEXT[i.status] || i.status}</Tag>
              <b>{i.asset}</b> · {i.document_type}
              {i.expiry_date && i.expiry_date !== 'None' && (
                <span style={{ color: colors.textSecondary }}> · {dayjs(i.expiry_date).format('DD/MM/YYYY')}</span>
              )}
            </div>
          ))}
          {done[item.key] ? (
            <Tag color={done[item.key] === 'saved' ? 'green' : 'gold'} style={{ marginTop: 8 }}>
              {done[item.key] === 'saved' ? 'Saved with HOD override' : 'Override requested — waiting for HOD'}
            </Tag>
          ) : (
            <Space.Compact style={{ width: '100%', marginTop: 8 }}>
              <Input
                placeholder={item.canOverride ? 'Reason for overriding (recorded on the trip)' : 'Why must this trip run? (sent to HOD)'}
                value={reasons[item.key]}
                onChange={(e) => setReasons((prev) => ({ ...prev, [item.key]: e.target.value }))}
              />
              {item.canOverride ? (
                <Button type="primary" danger icon={<CheckOutlined />} loading={busy === item.key}
                  disabled={reasonOf(item.key).length < 5} onClick={() => overrideSave(item)}>
                  Override &amp; save
                </Button>
              ) : (
                <Button type="primary" icon={<SendOutlined />} loading={busy === item.key}
                  disabled={reasonOf(item.key).length < 5} onClick={() => request(item)}>
                  Ask HOD
                </Button>
              )}
            </Space.Compact>
          )}
        </div>
      ))}
    </Modal>
  );
};

export default TripDocumentCheckModal;
