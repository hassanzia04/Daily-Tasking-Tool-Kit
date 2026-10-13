import React, { useState, useEffect, useRef } from 'react';
import { InputNumber, Tooltip } from 'antd';
import { CheckOutlined, LoadingOutlined } from '@ant-design/icons';
import { colors } from '../../theme';
import { fmtKm } from './format';

const withCommas = (v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : '');
const digitsOnly = (v) => (v || '').replace(/[^\d]/g, '');

// Dashboard km typed straight into the plan list. Enter saves it as today's
// reading and moves to the next truck; Esc cancels; empty Enter just moves on.
const KmInput = ({ truck, registerRef, onSave, onNext, onCancel, autoFocus }) => {
  const [value, setValue] = useState(null);
  const [state, setState] = useState('idle');     // idle | saving | saved | error
  const wrapper = useRef(null);

  // The plan finds the next box by its position on screen, so registration is
  // the wrapper element rather than the antd input
  useEffect(() => {
    registerRef(truck.id, wrapper.current);
    return () => registerRef(truck.id, null);
  }, [truck.id, registerRef]);

  useEffect(() => {
    if (autoFocus) wrapper.current?.querySelector('input')?.focus();
  }, [autoFocus]);

  const submit = async () => {
    if (!value || value === truck.current_km) {
      onNext(truck);
      return;
    }
    setState('saving');
    const ok = await onSave(truck, value);
    setState(ok ? 'saved' : 'error');
    if (ok) {
      setValue(null);
      onNext(truck);
    }
  };

  const indicator = {
    saving: <LoadingOutlined style={{ color: colors.textSecondary }} />,
    saved: <Tooltip title="Saved as today's reading"><CheckOutlined style={{ color: colors.success }} /></Tooltip>,
  }[state];

  return (
    <span ref={wrapper} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
      <InputNumber
        size="small"
        min={1}
        value={value}
        placeholder={truck.current_km == null ? 'Dashboard km' : fmtKm(truck.current_km)}
        status={state === 'error' ? 'error' : undefined}
        style={{ width: 110 }}
        formatter={withCommas}
        parser={digitsOnly}
        onChange={(v) => { setValue(v); if (state !== 'saving') setState('idle'); }}
        onPressEnter={submit}
        onKeyDown={(e) => { if (e.key === 'Escape') onCancel(truck); }}
      />
      <span style={{ width: 14, display: 'inline-block' }}>{indicator}</span>
    </span>
  );
};

export default KmInput;
