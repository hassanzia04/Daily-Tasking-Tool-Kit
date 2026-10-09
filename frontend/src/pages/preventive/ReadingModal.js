import React, { useState } from 'react';
import { Modal, Form, DatePicker, InputNumber, Input, message } from 'antd';
import dayjs from 'dayjs';
import { createReading } from '../../api/preventive';
import { errorText } from '../../api/core';
import { colors } from '../../theme';
import { fmtKm, kmBasis } from './format';

// Dashboard km entered by hand — the estimate counts IVMS km from here on
const ReadingModal = ({ truck, onClose, onSaved }) => {
  const [form] = Form.useForm();
  const [saving, setSaving] = useState(false);

  const handleSave = async (values) => {
    setSaving(true);
    try {
      await createReading({
        vehicle: truck.id,
        reading_date: values.reading_date.format('YYYY-MM-DD'),
        odometer_km: values.odometer_km,
        note: values.note || '',
      });
      message.success(`Km updated for ${truck.reg_no}`);
      onSaved();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open
      title={`Dashboard km — ${truck.reg_no}`}
      okText="Save reading"
      confirmLoading={saving}
      onOk={() => form.submit()}
      onCancel={onClose}
    >
      <div style={{ color: colors.textSecondary, fontSize: 12, marginBottom: 16 }}>
        Current estimate: <b style={{ color: colors.textPrimary }}>{fmtKm(truck.current_km)} km</b>
        <div>{kmBasis(truck)}</div>
        <div style={{ marginTop: 6 }}>
          Use this when the estimate looks wrong. The reading replaces it, and IVMS km is counted from this date on.
        </div>
      </div>
      <Form form={form} layout="vertical" initialValues={{ reading_date: dayjs() }} onFinish={handleSave}>
        <Form.Item name="reading_date" label="Date" rules={[{ required: true, message: 'Required' }]}>
          <DatePicker format="DD.MM.YYYY" style={{ width: '100%' }}
            disabledDate={d => d && d.isAfter(dayjs(), 'day')} />
        </Form.Item>
        <Form.Item name="odometer_km" label="Dashboard km" rules={[{ required: true, message: 'Required' }]}>
          <InputNumber min={1} style={{ width: '100%' }} autoFocus
            formatter={v => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : '')}
            parser={v => v.replace(/[^\d]/g, '')} />
        </Form.Item>
        <Form.Item name="note" label="Note">
          <Input placeholder="e.g. Read by driver, photo on WhatsApp" maxLength={255} />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default ReadingModal;
