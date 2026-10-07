import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  Table, Button, DatePicker, Select, Input, Space, Tag,
  message, Typography, Row, Col, Card, Spin, Tooltip,
} from 'antd';
import {
  CheckCircleOutlined, LockOutlined, LoadingOutlined, WarningOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { getAttendance, createAttendance, updateAttendance } from '../../api/operations';
import { getTrips } from '../../api/trips';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';

const { Text, Title } = Typography;

// Annual leave is set from the Drivers master (driver.status === 'on_leave'), not attendance records
const ATTENDANCE_OPTIONS = [
  { value: 'idle',         label: 'Idle' },
  { value: 'absent',       label: 'Absent' },
  { value: 'sick_leave',   label: 'Sick Leave' },
  { value: 'unfit',        label: 'Unfit for Work' },
  { value: 'night_duty',   label: 'Night Duty' },
  { value: 'shift_change', label: 'Shift Change' },
  { value: 'training',     label: 'Training' },
  { value: 'resigned',     label: 'Resigned' },
  { value: 'terminated',   label: 'Terminated' },
  { value: 'other',        label: 'Other (specify in remarks)' },
];

const STATUS_COLORS = {
  idle:         'default',
  absent:       'error',
  sick_leave:   'orange',
  unfit:        'volcano',
  night_duty:   'geekblue',
  shift_change: 'purple',
  training:     'cyan',
  resigned:     'default',
  terminated:   'default',
  other:        'default',
};

const statusLabel = (val) => ATTENDANCE_OPTIONS.find(o => o.value === val)?.label || val;

// ── Per-row save state: { id, status, remarks, saving, error } ────────────────

const DriverAttendance = () => {
  const { canEdit } = useAccess();
  const [selectedDate, setSelectedDate]     = useState(dayjs());
  const [allDrivers, setAllDrivers]         = useState([]);
  const [driversLoaded, setDriversLoaded]   = useState(false);
  const [tripDriverIds, setTripDriverIds]   = useState(new Set());
  const [rowMap, setRowMap]                 = useState({});   // driverId → { id, status, remarks, saving, error }
  const [pageLoading, setPageLoading]       = useState(false);
  const [lastSaved, setLastSaved]           = useState(null); // dayjs timestamp of last successful save
  const [leaveMap, setLeaveMap]             = useState({});   // driverId → active leave record
  const remarksTimers                       = useRef({});     // debounce timers for remarks

  // Load all drivers and leaves once; rebuild leaveMap when selected date changes
  const [allLeaves, setAllLeaves] = useState([]);

  useEffect(() => {
    Promise.all([
      fetchAllPages('/drivers/drivers/', { operational: true }),
      fetchAllPages('/drivers/leaves/'),
    ])
      .then(([drivers, leaves]) => {
        setAllDrivers(drivers);
        setAllLeaves(leaves);
        setDriversLoaded(true);
      })
      .catch(() => message.error('Failed to load drivers'));
  }, []);

  useEffect(() => {
    const map = {};
    allLeaves.forEach(l => {
      if (!dayjs(l.start_date).isAfter(selectedDate) && !dayjs(l.end_date).isBefore(selectedDate)) {
        map[l.driver] = l;
      }
    });
    setLeaveMap(map);
  }, [selectedDate, allLeaves]);

  // ── Fetch date data + auto-create idle records for unsaved active drivers ──
  const fetchForDate = useCallback(async (date, drivers) => {
    if (!drivers.length) return;
    setPageLoading(true);
    const dateStr = date.format('YYYY-MM-DD');

    try {
      const [tripsRes, attendanceRes] = await Promise.all([
        getTrips({ date: dateStr, include_carry_forward: true }),
        getAttendance({ date: dateStr }),
      ]);
      const trips      = tripsRes.data.results || tripsRes.data;
      const attendance = attendanceRes.data.results || attendanceRes.data;

      const tripDriverSet = new Set(trips.map(t => t.driver).filter(Boolean));
      setTripDriverIds(tripDriverSet);

      // Build map from saved records
      const saved = {};
      attendance.forEach(r => {
        saved[r.driver] = { id: r.id, status: r.status, remarks: r.remarks || '', saving: false, error: false };
      });

      // Auto-create idle records for active drivers with no existing record and not on trip
      const needsRecord = drivers.filter(
        d => d.status === 'active' && !tripDriverSet.has(d.id) && !saved[d.id]
      );

      if (needsRecord.length > 0) {
        const creates = await Promise.allSettled(
          needsRecord.map(d => createAttendance({ driver: d.id, date: dateStr, status: 'idle', remarks: '' }))
        );
        creates.forEach((result, i) => {
          if (result.status === 'fulfilled') {
            const rec = result.value.data;
            saved[needsRecord[i].id] = { id: rec.id, status: rec.status, remarks: rec.remarks || '', saving: false, error: false };
          }
        });
      }

      setRowMap(saved);
    } catch {
      message.error('Failed to load attendance data');
    } finally {
      setPageLoading(false);
    }
  }, []);

  // Re-fetch when date changes (once drivers are loaded)
  useEffect(() => {
    if (driversLoaded) {
      fetchForDate(selectedDate, allDrivers);
    }
  }, [selectedDate, driversLoaded, allDrivers, fetchForDate]);

  // ── Per-row save helpers ──────────────────────────────────────────────────
  const saveRow = useCallback(async (driverId, payload) => {
    setRowMap(prev => ({ ...prev, [driverId]: { ...prev[driverId], saving: true, error: false } }));
    const dateStr = selectedDate.format('YYYY-MM-DD');
    try {
      const row = payload; // already has id, status, remarks
      let rec;
      if (row.id) {
        rec = await updateAttendance(row.id, { driver: driverId, date: dateStr, status: row.status, remarks: row.remarks });
      } else {
        rec = await createAttendance({ driver: driverId, date: dateStr, status: row.status, remarks: row.remarks });
      }
      setRowMap(prev => ({
        ...prev,
        [driverId]: { id: rec.data.id, status: rec.data.status, remarks: rec.data.remarks || '', saving: false, error: false },
      }));
      setLastSaved(dayjs());
    } catch {
      setRowMap(prev => ({ ...prev, [driverId]: { ...prev[driverId], saving: false, error: true } }));
      message.error('Failed to save — please try again');
    }
  }, [selectedDate]);

  const handleStatusChange = useCallback((driverId, status) => {
    setRowMap(prev => {
      const updated = { ...(prev[driverId] || { remarks: '' }), status };
      saveRow(driverId, updated);
      return { ...prev, [driverId]: { ...updated, saving: true } };
    });
  }, [saveRow]);

  const handleRemarksChange = useCallback((driverId, remarks) => {
    // Update local state immediately, debounce the save
    setRowMap(prev => ({ ...prev, [driverId]: { ...prev[driverId], remarks } }));
    clearTimeout(remarksTimers.current[driverId]);
    remarksTimers.current[driverId] = setTimeout(() => {
      setRowMap(prev => {
        const row = prev[driverId];
        if (row) saveRow(driverId, row);
        return prev;
      });
    }, 800);
  }, [saveRow]);

  // ── Derived counts ────────────────────────────────────────────────────────
  const onLeaveDrivers = allDrivers.filter(d => leaveMap[d.id]);
  const activeDrivers  = allDrivers.filter(d => d.status !== 'inactive' && !leaveMap[d.id]);
  const nonTripActive  = activeDrivers.filter(d => !tripDriverIds.has(d.id));

  const idleCount = nonTripActive.filter(d => (rowMap[d.id]?.status ?? 'idle') === 'idle').length;
  const unavailableCount = nonTripActive.filter(d => {
    const s = rowMap[d.id]?.status ?? 'idle';
    return s !== 'idle';
  }).length;

  // ── Columns ───────────────────────────────────────────────────────────────
  const columns = [
    {
      title: 'Driver Name',
      dataIndex: 'full_name',
      key: 'full_name',
      width: 220,
      sorter: (a, b) => a.full_name.localeCompare(b.full_name),
      render: t => <Text style={{ color: colors.textPrimary, fontWeight: 600 }}>{t}</Text>,
    },
    {
      title: 'Status',
      key: 'attendance',
      width: 220,
      render: (_, driver) => {
        if (leaveMap[driver.id]) {
          return (
            <Space size={4}>
              <Tag color="green">Annual Leave</Tag>
              <Tooltip title="Set from Drivers master — cannot be changed here">
                <LockOutlined style={{ color: colors.textSecondary, fontSize: 11 }} />
              </Tooltip>
            </Space>
          );
        }
        if (tripDriverIds.has(driver.id)) {
          return <Tag color="blue" style={{ fontWeight: 600 }}>On Trip</Tag>;
        }
        const row = rowMap[driver.id];
        return (
          <Select
            size="small"
            style={{ width: '100%' }}
            value={row?.status ?? 'idle'}
            onChange={v => handleStatusChange(driver.id, v)}
            options={ATTENDANCE_OPTIONS}
            disabled={row?.saving || !canEdit}
          />
        );
      },
    },
    {
      title: 'Remarks',
      key: 'remarks',
      render: (_, driver) => {
        if (leaveMap[driver.id]) {
          const leave = leaveMap[driver.id];
          return (
            <Text style={{ color: colors.textSecondary, fontSize: 12 }}>
              {dayjs(leave.start_date).format('DD/MM/YYYY')} – {dayjs(leave.end_date).format('DD/MM/YYYY')}
            </Text>
          );
        }
        if (tripDriverIds.has(driver.id)) return null;
        const row = rowMap[driver.id] || { status: 'idle', remarks: '' };
        const needsRemark = row.status === 'other';
        return (
          <Input
            size="small"
            value={row.remarks || ''}
            placeholder={needsRemark ? 'Required — specify reason' : 'Optional notes'}
            onChange={e => handleRemarksChange(driver.id, e.target.value)}
            disabled={row.saving || !canEdit}
            style={needsRemark && !row.remarks ? { borderColor: colors.amber } : {}}
          />
        );
      },
    },
    {
      title: '',
      key: 'save_state',
      width: 32,
      render: (_, driver) => {
        if (leaveMap[driver.id] || tripDriverIds.has(driver.id)) return null;
        const row = rowMap[driver.id];
        if (!row) return null;
        if (row.saving) return <LoadingOutlined style={{ color: colors.primary, fontSize: 14 }} />;
        if (row.error)  return <Tooltip title="Save failed — click status to retry"><WarningOutlined style={{ color: colors.error, fontSize: 14 }} /></Tooltip>;
        return <CheckCircleOutlined style={{ color: colors.success, fontSize: 14 }} />;
      },
    },
  ];

  // Sort: on_leave first, then active non-trip alphabetical, then on-trip
  const tableData = [
    ...onLeaveDrivers.sort((a, b) => a.full_name.localeCompare(b.full_name)),
    ...nonTripActive.sort((a, b) => a.full_name.localeCompare(b.full_name)),
    ...activeDrivers.filter(d => tripDriverIds.has(d.id)).sort((a, b) => a.full_name.localeCompare(b.full_name)),
  ].filter((d, i, arr) => arr.findIndex(x => x.id === d.id) === i);

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>Driver Attendance</Title>
        <Space>
          <Button onClick={() => setSelectedDate(d => d.subtract(1, 'day'))} style={{ borderColor: colors.border, color: colors.textSecondary }}>← Prev</Button>
          <DatePicker
            value={selectedDate}
            onChange={date => date && setSelectedDate(date)}
            format="DD/MM/YYYY"
            allowClear={false}
            disabledDate={d => d && d.isAfter(dayjs(), 'day')}
            style={{ background: colors.bgContainer, borderColor: colors.border }}
          />
          <Button onClick={() => setSelectedDate(d => { const next = d.add(1, 'day'); return next.isAfter(dayjs(), 'day') ? d : next; })} style={{ borderColor: colors.border, color: colors.textSecondary }}>Next →</Button>
        </Space>
      </Row>

      {/* Stats */}
      <Row gutter={[12, 12]} style={{ marginBottom: 20 }}>
        {[
          { label: 'On Trip',      count: tripDriverIds.size,     color: colors.info },
          { label: 'Idle',         count: idleCount,              color: colors.textSecondary },
          { label: 'Annual Leave', count: onLeaveDrivers.length,  color: colors.success },
          { label: 'Unavailable',  count: unavailableCount,       color: colors.error },
        ].map(s => (
          <Col key={s.label} xs={12} sm={6}>
            <Card
              style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, textAlign: 'center' }}
              styles={{ body: { padding: '10px 12px' } }}
            >
              <Text style={{ color: s.color, fontSize: 22, fontWeight: 700, display: 'block', lineHeight: 1.2 }}>
                {s.count}
              </Text>
              <Text style={{ color: colors.textSecondary, fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                {s.label}
              </Text>
            </Card>
          </Col>
        ))}
      </Row>

      <Spin spinning={pageLoading}>
        <Table
          dataSource={tableData}
          columns={columns}
          rowKey="id"
          pagination={false}
          size="small"
          style={{ background: colors.bgContainer, borderRadius: 8, overflow: 'hidden' }}
          locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No drivers found.</Text> }}
        />
      </Spin>

      <div style={{ marginTop: 12, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <Text style={{ color: colors.textSecondary, fontSize: 12 }}>
          Changes save automatically.
          Annual Leave drivers are read-only — update their status from the Drivers master.
        </Text>
        {lastSaved && (
          <Space size={6}>
            <CheckCircleOutlined style={{ color: colors.success, fontSize: 13 }} />
            <Text style={{ color: colors.success, fontSize: 12, fontWeight: 600 }}>
              Saved · {lastSaved.format('HH:mm:ss')}
            </Text>
          </Space>
        )}
      </div>
    </div>
  );
};

export default DriverAttendance;
