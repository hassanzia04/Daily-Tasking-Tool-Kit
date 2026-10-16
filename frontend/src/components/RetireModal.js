import React, { useEffect, useState } from 'react';
import { Modal, Form, DatePicker, Input, Alert, message } from 'antd';
import dayjs from 'dayjs';
import { retireVehicle, reinstateVehicle } from '../api/fleet';
import { retireDriver, reinstateDriver } from '../api/drivers';
import { errorText } from '../api/core';
import { colors } from '../theme';

// Admins only. Retire a sold/scrapped vehicle or a driver who left — every record
// is kept — or reinstate one that comes back.
const RetireModal = ({ kind, asset, onClose, onDone }) => {
  const [form] = Form.useForm();
  const [saving, setSaving] = useState(false);
  const retired = !!asset?.retired_on;
  const label = asset ? (asset.reg_no || asset.full_name) : '';
  const isVehicle = kind === 'vehicle';

  useEffect(() => {
    if (asset) form.setFieldsValue({ date: dayjs(), reason: '' });
  }, [asset, form]);

  const submit = async (values) => {
    setSaving(true);
    const data = { date: values.date.format('YYYY-MM-DD'), reason: values.reason || '' };
    try {
      if (retired) await (isVehicle ? reinstateVehicle : reinstateDriver)(asset.id, data);
      else await (isVehicle ? retireVehicle : retireDriver)(asset.id, data);
      message.success(`${label} ${retired ? 'reinstated' : 'retired'}`);
      onDone();
    } catch (err) {
      message.error(errorText(err, 'Failed'), 8);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={!!asset}
      title={`${retired ? 'Reinstate' : 'Retire'} ${label}`}
      okText={retired ? 'Reinstate' : 'Retire'}
      okButtonProps={{ danger: !retired, loading: saving }}
      onOk={() => form.submit()}
      onCancel={onClose}
      destroyOnClose
    >
      {retired ? (
        <Alert type="info" showIcon style={{ marginBottom: 16 }}
          message={`Retired on ${dayjs(asset.retired_on).format('DD/MM/YYYY')}`
            + (asset.retired_by_name ? ` by ${asset.retired_by_name}` : '')}
          description={asset.retired_reason || null} />
      ) : (
        <Alert type="warning" showIcon style={{ marginBottom: 16 }}
          message="Nothing is deleted"
          description={(
            <span style={{ color: colors.textSecondary }}>
              From this date {label} is out of {isVehicle ? 'trip logging, pairings, the maintenance plan' : 'trip logging, attendance'}
              , compliance and expiry emails, and reports stop counting it. Its documents, trips and
              history stay viewable, and earlier reports don't change.
              {!isVehicle && ' Idle attendance from this date is removed.'}
            </span>
          )} />
      )}
      <Form form={form} layout="vertical" onFinish={submit}>
        <Form.Item name="date" label={retired ? 'Back in service from' : 'Retired from'}
          rules={[{ required: true, message: 'Required' }]}
          extra={retired ? null : isVehicle
            ? 'No trips, open maintenance or active pairing from this date.'
            : 'No trips, leave, open project assignment or attendance other than idle from this date.'}>
          <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY"
            disabledDate={(d) => d && (d.isAfter(dayjs(), 'day')
              || (retired && d.isBefore(dayjs(asset.retired_on), 'day')))} />
        </Form.Item>
        {!retired && (
          <Form.Item name="reason" label="Reason">
            <Input maxLength={200} placeholder={isVehicle ? 'e.g. Sold, scrapped, accident write-off' : 'e.g. Resigned, contract ended'} />
          </Form.Item>
        )}
      </Form>
    </Modal>
  );
};

export default RetireModal;
