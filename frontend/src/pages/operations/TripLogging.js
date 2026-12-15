import React, { useState, useEffect, useCallback } from 'react';
import {
  Table, Button, DatePicker, Select, Space, Modal, Drawer,
  message, Typography, Card, Row, Col, Popconfirm, Spin, Input, InputNumber, Divider, Tag, Tooltip,
} from 'antd';
import {
  PlusOutlined, CopyOutlined, SaveOutlined, DeleteOutlined,
  WarningOutlined, CloudUploadOutlined, UnorderedListOutlined, DownloadOutlined,
  EditOutlined, CheckOutlined, CloseOutlined, SafetyCertificateOutlined,
} from '@ant-design/icons';
import * as XLSX from 'xlsx';
import dayjs from 'dayjs';
import { getTrips, createTrip, updateTrip, deleteTrip } from '../../api/trips';
import { getTrucks, getTrailers, getActivePairings } from '../../api/fleet';
import { getDrivers, getLeaves } from '../../api/drivers';
import { getProjects, getRoutes } from '../../api/projects';
import {
  getMaintenance, getAttendance,
  getSubcontractors, getSubconTrips, createSubconTrip, updateSubconTrip, deleteSubconTrip,
} from '../../api/operations';
import useUnsavedWarning from '../../hooks/useUnsavedWarning';
import { fetchAllPages } from '../../api/pagination';
import { colors } from '../../theme';
import { useAccess } from '../../context/AuthContext';
import { complianceBlock } from '../../api/documents';
import TripDocumentCheckModal from '../../components/TripDocumentCheckModal';

const { Text, Title } = Typography;

const STATUS_OPTIONS = [
  { value: 'loading',  label: 'Loading' },
  { value: 'enroute',  label: 'Enroute' },
  { value: 'delivery', label: 'Delivery' },
];

let _counter = 0;
const newKey = () => `draft_${++_counter}_${Date.now()}`;

const StatCard = ({ label, value, color, size = 22, pad = '10px 10px' }) => (
  <Card
    style={{ background: colors.bgContainer, border: `1px solid ${colors.border}`, textAlign: 'center' }}
    styles={{ body: { padding: pad } }}
  >
    <Text style={{ color, fontSize: size, fontWeight: 700, display: 'block', lineHeight: 1.2 }}>{value}</Text>
    <Text style={{ color: colors.textSecondary, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.05em' }}>{label}</Text>
  </Card>
);

const fmtRev = (n) =>
  n > 0 ? n.toLocaleString(undefined, { minimumFractionDigits: 3, maximumFractionDigits: 3 }) : '—';

// ─────────────────────────────────────────────────────────────────────────────
const TripLogging = () => {
  const { canEdit, opsDepartments } = useAccess();
  // Only ask which department a subcontractor trip is for when there's a choice
  const pickSubconDept = opsDepartments.length > 1;
  // Trips stopped by the driver/vehicle document check (shown in a dialog)
  const [blockedTrips, setBlockedTrips] = useState([]);
  const [selectedDate, setSelectedDate] = useState(dayjs());

  // AMLS saved + drafts
  const [savedTrips, setSavedTrips]     = useState([]);
  const [draftRows, setDraftRows]       = useState([]);
  const [selectedKeys, setSelectedKeys] = useState([]);
  const [saving, setSaving]             = useState(false);

  // AMLS dirty edits (id → {field: value}) for inline changes to saved rows
  const [dirtyTrips, setDirtyTrips]     = useState({});

  // Subcon saved + drafts
  const [subconTrips, setSubconTrips]         = useState([]);
  const [subconDrafts, setSubconDrafts]       = useState([]);
  const [subconSelectedKeys, setSubconSelectedKeys] = useState([]);
  const [dirtySubcon, setDirtySubcon]         = useState({});

  // Per-row edit mode (saved rows only)
  const [editingTripIds, setEditingTripIds]     = useState(new Set());
  const [editCopies, setEditCopies]             = useState({});     // id → field overrides
  const [editingSubconIds, setEditingSubconIds] = useState(new Set());
  const [editSubconCopies, setEditSubconCopies] = useState({});

  // All Trips panel
  const [allTripsOpen, setAllTripsOpen]       = useState(false);
  const [allTripsData, setAllTripsData]       = useState([]);
  const [allTripsLoading, setAllTripsLoading] = useState(false);

  // Master data
  const [trucks, setTrucks]             = useState([]);
  const [trailers, setTrailers]         = useState([]);
  const [allDrivers, setAllDrivers]     = useState([]);
  const [projects, setProjects]         = useState([]);
  const [subcontractors, setSubcontractors] = useState([]);
  const [maintenanceForDate, setMaintenanceForDate] = useState([]);
  const [attendanceForDate, setAttendanceForDate]   = useState([]);
  const [routesByProject, setRoutesByProject]       = useState({});
  const [pairingMap, setPairingMap]     = useState({});
  const [allLeaves, setAllLeaves]       = useState([]);

  const [pageLoading, setPageLoading]   = useState(false);
  const [copyModalOpen, setCopyModalOpen] = useState(false);
  const [copyDate, setCopyDate]         = useState(null);

  // Unsaved warning
  const dirtyCount = Object.keys(dirtyTrips).length + Object.keys(dirtySubcon).length;
  const hasUnsaved = draftRows.length > 0 || subconDrafts.length > 0 || dirtyCount > 0;
  useUnsavedWarning(hasUnsaved);

  // ── Fetch date-specific data ─────────────────────────────────────────────
  const fetchTrips = useCallback(async (date) => {
    setPageLoading(true);
    const ds = date.format('YYYY-MM-DD');
    try {
      const [tr, sc, ma, at] = await Promise.allSettled([
        getTrips({ date: ds, include_carry_forward: true }),
        getSubconTrips({ date: ds, include_carry_forward: true }),
        getMaintenance({ date: ds }),
        getAttendance({ date: ds }),
      ]);
      const failed = [tr, sc, ma, at].filter(r => r.status === 'rejected').length;
      if (failed > 0) message.warning(`${failed} data source(s) failed to load — refresh to retry`);
      const get = (r, fallback = []) => r.status === 'fulfilled' ? (r.value.data.results || r.value.data) : fallback;
      // Carried forward: loaded earlier and still on the road on this date
      // (including trips since delivered on a later date)
      const flag = t => {
        const later = t.status === 'delivery' && !!t.offloading_date && t.offloading_date > ds;
        return {
          ...t,
          _carriedForward: t.date !== ds && (t.status !== 'delivery' || later),
          _deliveredFromPrior: t.date !== ds && t.status === 'delivery' && !later,
        };
      };
      const trips = get(tr).map(flag);
      const subs = get(sc).map(flag);
      setSavedTrips(trips);
      setSubconTrips(subs);
      setMaintenanceForDate(get(ma));
      setAttendanceForDate(get(at));
    } catch {
      message.error('Failed to load trips');
    } finally {
      setPageLoading(false);
    }
  }, []);

  // ── Load master data once ────────────────────────────────────────────────
  useEffect(() => {
    (async () => {
      try {
        const [tk, tl, dr, pr, pa, sc, lv] = await Promise.all([
          getTrucks({ operational: true }), getTrailers({ operational: true }),
          getDrivers(null, { operational: true }),
          getProjects(), getActivePairings(), getSubcontractors(), getLeaves(),
        ]);
        setTrucks(tk.data.results || tk.data);
        setTrailers(tl.data.results || tl.data);
        setAllDrivers(dr.data.results || dr.data);
        setProjects(pr.data.results || pr.data);
        setSubcontractors(sc.data.results || sc.data);
        setAllLeaves(lv.data.results || lv.data);
        const map = {};
        (pa.data.results || pa.data).forEach(p => { map[p.truck] = p.trailer; });
        setPairingMap(map);
      } catch {
        message.error('Failed to load master data');
      }
    })();
  }, []);

  // Reset on date change
  useEffect(() => {
    fetchTrips(selectedDate);
    setDraftRows([]);
    setSubconDrafts([]);
    setSelectedKeys([]);
    setSubconSelectedKeys([]);
    setDirtyTrips({});
    setDirtySubcon({});
    setEditingTripIds(new Set());
    setEditCopies({});
    setEditingSubconIds(new Set());
    setEditSubconCopies({});
  }, [selectedDate, fetchTrips]);

  // ── Routes lazy-load ─────────────────────────────────────────────────────
  const ensureRoutes = async (pid) => {
    if (!pid || routesByProject[pid]) return;
    const res = await getRoutes(pid);
    setRoutesByProject(prev => ({ ...prev, [pid]: res.data.results || res.data }));
  };

  // ── AMLS draft helpers ───────────────────────────────────────────────────
  const updateDraft = (key, u) =>
    setDraftRows(prev => prev.map(r => r._key === key ? { ...r, ...u } : r));

  const handleDraftTruck = (key, id) => {
    const doAssign = () => {
      const pairedTrailer = pairingMap[id] || null;
      setDraftRows(prev => {
        const usedTrailers = new Set([
          ...savedTrips.map(t => t.trailer).filter(Boolean),
          ...prev.filter(r => r._key !== key).map(r => r.trailer).filter(Boolean),
        ]);
        const trailer = pairedTrailer && usedTrailers.has(pairedTrailer) ? null : pairedTrailer;
        return prev.map(r => r._key === key ? { ...r, truck: id, trailer } : r);
      });
    };

    if (truckIdsDeliveredToday.has(id)) {
      const truck = trucks.find(t => t.id === id);
      Modal.confirm({
        title: 'Second Run — Confirm',
        icon: <WarningOutlined style={{ color: colors.amber }} />,
        content: `${truck?.reg_no || 'This truck'} has already completed a delivery today. Confirm this is a second run.`,
        okText: 'Yes, Second Run',
        cancelText: 'Cancel',
        onOk: doAssign,
      });
    } else {
      doAssign();
    }
  };

  const handleDraftProject = async (key, pid) => {
    const proj = projects.find(p => p.id === pid);
    await ensureRoutes(pid);
    updateDraft(key, { project: pid, client_name: proj?.customer_name || '', route: null, revenue: null });
  };

  const handleDraftRoute = (key, rid, pid) => {
    const route = (routesByProject[pid] || []).find(r => r.id === rid);
    updateDraft(key, { route: rid, revenue: route?.revenue || null });
  };

  const handleDraftDriver = (key, did) => {
    const alreadyUsed =
      savedTrips.some(t => t.driver === did) ||
      draftRows.some(r => r._key !== key && r.driver === did);
    if (alreadyUsed) {
      const driver = allDrivers.find(d => d.id === did);
      Modal.confirm({
        title: <span><WarningOutlined style={{ color: colors.amber, marginRight: 8 }} />Duplicate Driver Assignment</span>,
        content: <span><strong>{driver?.full_name}</strong> is already on a trip today. Confirm only if this driver genuinely completed two separate trips.</span>,
        okText: 'Yes, assign',
        cancelText: 'Cancel',
        okButtonProps: { style: { background: colors.amber, borderColor: colors.amber, color: '#000' } },
        onOk: () => updateDraft(key, { driver: did }),
      });
    } else {
      updateDraft(key, { driver: did });
    }
  };

  // ── Subcon draft helpers ─────────────────────────────────────────────────
  const updateSubconDraft = (key, u) =>
    setSubconDrafts(prev => prev.map(r => r._key === key ? { ...r, ...u } : r));

  const handleSubconProject = async (key, pid) => {
    const proj = projects.find(p => p.id === pid);
    await ensureRoutes(pid);
    updateSubconDraft(key, { project: pid, client_name: proj?.customer_name || '', route: null, revenue: null });
  };

  const handleSubconRoute = (key, rid, pid) => {
    const route = (routesByProject[pid] || []).find(r => r.id === rid);
    updateSubconDraft(key, { route: rid, revenue: route?.revenue || null });
  };

  // ── AMLS: status change → dirty (not immediate save) ────────────────────
  const handleStatusChange = (tripId, newStatus) => {
    const pageDate = selectedDate.format('YYYY-MM-DD');
    setSavedTrips(prev => prev.map(t => {
      if (t.id !== tripId) return t;
      // Marking delivered defaults the offloading date to the day being viewed
      // (keep any date the user already picked); leaving delivery clears it.
      const offloading_date = newStatus === 'delivery' ? (t.offloading_date || pageDate) : null;
      return { ...t, status: newStatus, offloading_date };
    }));
    setDirtyTrips(prev => {
      const existing = savedTrips.find(t => t.id === tripId);
      const updates = { ...(prev[tripId] || {}), status: newStatus };
      updates.offloading_date = newStatus === 'delivery'
        ? (prev[tripId]?.offloading_date || existing?.offloading_date || pageDate)
        : null;
      return { ...prev, [tripId]: updates };
    });
  };

  // Inline override of the offloading date on a delivered saved row
  const handleOffloadingDateChange = (tripId, value) => {
    const ds = value ? value.format('YYYY-MM-DD') : null;
    setSavedTrips(prev => prev.map(t => t.id === tripId ? { ...t, offloading_date: ds } : t));
    setDirtyTrips(prev => ({ ...prev, [tripId]: { ...(prev[tripId] || {}), offloading_date: ds } }));
  };

  // ── Subcon: status change → dirty ───────────────────────────────────────
  const handleSubconStatusChange = (tripId, newStatus) => {
    const pageDate = selectedDate.format('YYYY-MM-DD');
    setSubconTrips(prev => prev.map(t => {
      if (t.id !== tripId) return t;
      const offloading_date = newStatus === 'delivery' ? (t.offloading_date || pageDate) : null;
      return { ...t, status: newStatus, offloading_date };
    }));
    setDirtySubcon(prev => {
      const existing = subconTrips.find(t => t.id === tripId);
      const updates = { ...(prev[tripId] || {}), status: newStatus };
      updates.offloading_date = newStatus === 'delivery'
        ? (prev[tripId]?.offloading_date || existing?.offloading_date || pageDate)
        : null;
      return { ...prev, [tripId]: updates };
    });
  };

  // Inline override of the offloading date on a delivered saved subcon row
  const handleSubconOffloadingDateChange = (tripId, value) => {
    const ds = value ? value.format('YYYY-MM-DD') : null;
    setSubconTrips(prev => prev.map(t => t.id === tripId ? { ...t, offloading_date: ds } : t));
    setDirtySubcon(prev => ({ ...prev, [tripId]: { ...(prev[tripId] || {}), offloading_date: ds } }));
  };

  // ── AMLS row edit mode ────────────────────────────────────────────────────
  const startEditTrip = async (row) => {
    await ensureRoutes(row.project);
    setEditCopies(prev => ({ ...prev, [row.id]: { ...row } }));
    setEditingTripIds(prev => new Set([...prev, row.id]));
  };
  const cancelEditTrip = (id) => {
    setEditingTripIds(prev => { const s = new Set(prev); s.delete(id); return s; });
    setEditCopies(prev => { const n = { ...prev }; delete n[id]; return n; });
  };
  const updateEditCopy = (id, u) =>
    setEditCopies(prev => ({ ...prev, [id]: { ...prev[id], ...u } }));
  const saveEditTrip = async (id) => {
    const copy = editCopies[id];
    if (!copy || !copy.truck || !copy.driver || !copy.project || !copy.route) {
      message.warning('Truck, driver, project and route are required'); return;
    }
    try {
      await updateTrip(id, {
        truck: copy.truck, trailer: copy.trailer || null, driver: copy.driver,
        project: copy.project, route: copy.route, status: copy.status,
        count: copy.count || 1, job_no: copy.job_no || '',
        offloading_date: copy.status === 'delivery'
          ? (copy.offloading_date || selectedDate.format('YYYY-MM-DD'))
          : null,
      });
      cancelEditTrip(id);
      fetchTrips(selectedDate);
      message.success('Trip updated');
    } catch (err) {
      const block = complianceBlock(err);
      if (block) message.error(`Document check: ${block.lines.join('; ')}`, 10);
      else message.error(extractErrorMsg(err) || 'Failed to save — please try again');
    }
  };

  // ── Subcon row edit mode ──────────────────────────────────────────────────
  const startEditSubcon = async (row) => {
    await ensureRoutes(row.project);
    setEditSubconCopies(prev => ({ ...prev, [row.id]: { ...row } }));
    setEditingSubconIds(prev => new Set([...prev, row.id]));
  };
  const cancelEditSubcon = (id) => {
    setEditingSubconIds(prev => { const s = new Set(prev); s.delete(id); return s; });
    setEditSubconCopies(prev => { const n = { ...prev }; delete n[id]; return n; });
  };
  const updateEditSubconCopy = (id, u) =>
    setEditSubconCopies(prev => ({ ...prev, [id]: { ...prev[id], ...u } }));
  const saveEditSubcon = async (id) => {
    const copy = editSubconCopies[id];
    if (!copy || !copy.subcontractor || !copy.project || !copy.route) {
      message.warning('Subcontractor, project and route are required'); return;
    }
    try {
      await updateSubconTrip(id, {
        subcontractor: copy.subcontractor, project: copy.project,
        route: copy.route, status: copy.status,
        count: copy.count || 1,
        offloading_date: copy.status === 'delivery'
          ? (copy.offloading_date || selectedDate.format('YYYY-MM-DD'))
          : null,
      });
      cancelEditSubcon(id);
      fetchTrips(selectedDate);
      message.success('Trip updated');
    } catch { message.error('Failed to save — please try again'); }
  };

  // ── Save dirty (inline edits to saved rows) ──────────────────────────────
  const handleSaveDirty = async () => {
    const tripEntries  = Object.entries(dirtyTrips);
    const subconEntries = Object.entries(dirtySubcon);
    if (!tripEntries.length && !subconEntries.length) return;

    const results = await Promise.allSettled([
      ...tripEntries.map(([id, changes])  => updateTrip(Number(id), changes)),
      ...subconEntries.map(([id, changes]) => updateSubconTrip(Number(id), changes)),
    ]);
    const saved  = results.filter(r => r.status === 'fulfilled').length;
    const failed = results.filter(r => r.status === 'rejected').length;
    if (saved > 0) {
      message.success(`${saved} change(s) saved`);
      setDirtyTrips({});
      setDirtySubcon({});
      fetchTrips(selectedDate);
    }
    if (failed > 0) message.error(`${failed} change(s) failed to save`);
  };

  // ── AMLS: add / save drafts / delete ────────────────────────────────────
  const handleAddRow = () => {
    const ds = selectedDate.format('YYYY-MM-DD');
    setDraftRows(prev => [...prev, {
      _key: newKey(), _isDraft: true, _highlight: false,
      date: ds, loading_date: ds,
      truck: null, trailer: null, driver: null,
      project: null, route: null, revenue: null,
      status: 'loading', client_name: '', count: 1, job_no: '',
    }]);
  };

  // Extracts a short, readable error from a failed API response
  const extractErrorMsg = (reason) => {
    const data = reason?.response?.data;
    if (!data || typeof data !== 'object') return 'Failed to save';
    for (const [field, val] of Object.entries(data)) {
      const msg = Array.isArray(val) ? val[0] : String(val);
      if (msg && msg.length < 300) return `${field}: ${msg}`;
    }
    return 'Validation error';
  };

  const tripPayload = (row) => ({
    date: row.date, loading_date: row.loading_date || row.date,
    truck: row.truck, trailer: row.trailer,
    driver: row.driver, project: row.project, route: row.route,
    status: row.status, count: row.count || 1, job_no: row.job_no || '',
  });

  // HOD: save a blocked draft with an override reason recorded on the trip
  const handleOverrideSave = async (item, reason) => {
    await createTrip({ ...item.payload, override_reason: reason });
    setDraftRows(prev => prev.filter(r => r._key !== item.key));
    fetchTrips(selectedDate);
    message.success('Trip saved with HOD override');
  };

  const handleSaveAll = async () => {
    const incompleteAMLS   = draftRows.filter(r => !r.truck || !r.driver || !r.project || !r.route);
    const incompleteSubcon = subconDrafts.filter(r => !r.subcontractor || !r.project || !r.route);
    if (incompleteAMLS.length || incompleteSubcon.length) {
      message.warning(`${incompleteAMLS.length + incompleteSubcon.length} row(s) missing required fields`);
      return;
    }
    if (!draftRows.length && !subconDrafts.length) return;

    setSaving(true);

    // Save sequentially within each type so the backend ID generator always sees
    // previously committed rows (parallel concurrent saves race on trip_no generation).
    // AMLS and Subcon use separate sequences so their chains run in parallel.
    const saveAmls = async () => {
      const results = [];
      for (const row of draftRows) {
        try {
          const res = await createTrip(tripPayload(row));
          results.push({ status: 'fulfilled', row, warnings: res.data.compliance_warnings?.length || 0 });
        } catch (err) {
          results.push({ status: 'rejected', reason: err, row });
        }
      }
      return results;
    };

    const saveSubcon = async () => {
      const results = [];
      for (const row of subconDrafts) {
        try {
          await createSubconTrip({
            date: row.date, loading_date: row.loading_date || row.date,
            subcontractor: row.subcontractor,
            project: row.project, route: row.route,
            status: row.status, count: row.count || 1,
            ...(row.department ? { department: row.department } : {}),
          });
          results.push({ status: 'fulfilled', row });
        } catch (err) {
          results.push({ status: 'rejected', reason: err, row });
        }
      }
      return results;
    };

    const [amsResults, subconResults] = await Promise.all([saveAmls(), saveSubcon()]);

    const amsRejected    = amsResults.filter(r => r.status === 'rejected');
    const docBlocked     = amsRejected.filter(r => complianceBlock(r.reason));
    const amsFailures    = amsRejected.filter(r => !complianceBlock(r.reason));
    const subconFailures = subconResults.filter(r => r.status === 'rejected');
    const amsSaved    = amsResults.filter(r => r.status === 'fulfilled').length;
    const subconSaved = subconResults.filter(r => r.status === 'fulfilled').length;

    amsFailures.forEach(({ reason, row }) => {
      message.error(`${trucks.find(t => t.id === row.truck)?.reg_no || 'Trip'}: ${extractErrorMsg(reason)}`, 8);
    });
    subconFailures.forEach(({ reason, row }) => {
      message.error(`${subcontractors.find(s => s.id === row.subcontractor)?.name || 'Subcon'}: ${extractErrorMsg(reason)}`, 8);
    });

    if (docBlocked.length) {
      setBlockedTrips(docBlocked.map(({ reason, row }) => {
        const block = complianceBlock(reason);
        return {
          key: row._key,
          label: `${trucks.find(t => t.id === row.truck)?.reg_no || 'Truck'} · ${allDrivers.find(d => d.id === row.driver)?.full_name || 'Driver'}`,
          payload: tripPayload(row),
          issues: block.issues,
          canOverride: block.canOverride,
        };
      }));
    }
    const warned = amsResults.filter(r => r.status === 'fulfilled' && r.warnings).length;
    if (warned) message.warning(`${warned} trip(s) saved with document problems — hover the ⚠ or shield icon on the row for details`, 8);

    const totalSaved = amsSaved + subconSaved;
    if (totalSaved > 0) {
      const parts = [];
      if (amsSaved)    parts.push(`${amsSaved} AMLS`);
      if (subconSaved) parts.push(`${subconSaved} Subcon`);
      message.success(`${totalSaved} trip(s) saved (${parts.join(' + ')})`);
      const failedAmsKeys    = new Set(amsRejected.map(x => x.row._key));
      const failedSubconKeys = new Set(subconFailures.map(x => x.row._key));
      setDraftRows(prev => prev.filter(r => failedAmsKeys.has(r._key)));
      setSubconDrafts(prev => prev.filter(r => failedSubconKeys.has(r._key)));
      fetchTrips(selectedDate);
    }
    setSaving(false);
  };

  const handleDeleteSelected = async () => {
    const draftKeys = selectedKeys.filter(k => String(k).startsWith('draft_'));
    const savedIds  = selectedKeys.filter(k => !String(k).startsWith('draft_'));
    setDraftRows(prev => prev.filter(r => !draftKeys.includes(r._key)));
    if (savedIds.length) {
      try {
        await Promise.all(savedIds.map(id => deleteTrip(id)));
        // Remove from dirty if deleted
        setDirtyTrips(prev => {
          const next = { ...prev };
          savedIds.forEach(id => delete next[id]);
          return next;
        });
        fetchTrips(selectedDate);
      } catch { message.error('Failed to delete'); }
    }
    setSelectedKeys([]);
    message.success('Deleted');
  };

  // ── Subcon: add / save drafts / delete ──────────────────────────────────
  const handleSubconAddRow = () => {
    const ds = selectedDate.format('YYYY-MM-DD');
    setSubconDrafts(prev => [...prev, {
      _key: newKey(), _isDraft: true,
      date: ds, loading_date: ds,
      subcontractor: null, project: null, route: null, department: null,
      revenue: null, status: 'loading', client_name: '', count: 1,
    }]);
  };

  const handleSubconDeleteSelected = async () => {
    const draftKeys = subconSelectedKeys.filter(k => String(k).startsWith('draft_'));
    const savedIds  = subconSelectedKeys.filter(k => !String(k).startsWith('draft_'));
    setSubconDrafts(prev => prev.filter(r => !draftKeys.includes(r._key)));
    if (savedIds.length) {
      try {
        await Promise.all(savedIds.map(id => deleteSubconTrip(id)));
        setDirtySubcon(prev => {
          const next = { ...prev };
          savedIds.forEach(id => delete next[id]);
          return next;
        });
        fetchTrips(selectedDate);
      } catch { message.error('Failed to delete'); }
    }
    setSubconSelectedKeys([]);
    message.success('Deleted');
  };

  // ── All Trips panel fetch ────────────────────────────────────────────────
  const openAllTrips = async () => {
    setAllTripsOpen(true);
    setAllTripsLoading(true);
    try {
      const [trResults, scResults] = await Promise.all([
        fetchAllPages('/operations/trips/'),
        fetchAllPages('/operations/subcon-trips/'),
      ]);
      const amls  = trResults.map(t => ({ ...t, _kind: 'amls' }));
      const subs  = scResults.map(t => ({ ...t, _kind: 'subcon' }));
      const all   = [...amls, ...subs].sort((a, b) => (b.date > a.date ? 1 : b.date < a.date ? -1 : 0));
      setAllTripsData(all);
    } catch {
      message.error('Failed to load all trips');
    } finally {
      setAllTripsLoading(false);
    }
  };

  // ── Copy from Date — copies DELIVERED trips only ─────────────────────────
  const handleCopyFromDate = async () => {
    if (!copyDate) return;
    const ds = copyDate.format('YYYY-MM-DD');
    const todayDs = selectedDate.format('YYYY-MM-DD');
    try {
      // Fetch trips delivered on the selected date (offloading_date), not loaded on it
      const [tripsRes, subconRes] = await Promise.all([
        getTrips({ offloading_date: ds }),
        getSubconTrips({ offloading_date: ds }),
      ]);
      const source       = tripsRes.data.results  || tripsRes.data;
      const subconSource = subconRes.data.results || subconRes.data;
      const todayTruckIds   = new Set(savedTrips.map(t => t.truck));
      const todayTrailerIds = new Set(savedTrips.map(t => t.trailer).filter(Boolean));

      const newDrafts = source.map(trip => ({
        _key: newKey(), _isDraft: true,
        _highlight: todayTruckIds.has(trip.truck),
        date: todayDs, loading_date: todayDs,
        truck: trip.truck,
        trailer: todayTrailerIds.has(trip.trailer) ? null : (trip.trailer || null),
        driver: trip.driver,
        project: trip.project, route: trip.route, revenue: trip.revenue,
        status: 'loading', client_name: trip.customer_name || '', count: 1,
      }));

      const newSubconDrafts = subconSource.map(trip => ({
        _key: newKey(), _isDraft: true,
        date: todayDs, loading_date: todayDs,
        subcontractor: trip.subcontractor, project: trip.project,
        route: trip.route, revenue: trip.revenue,
        status: 'loading', client_name: trip.customer_name || '', count: 1,
        subcontractor_name: trip.subcontractor_name,
        project_name: trip.project_name, route_name: trip.route_name,
      }));

      const allPids = [...new Set(
        [...newDrafts, ...newSubconDrafts].map(r => r.project).filter(Boolean)
      )];
      await Promise.all(allPids.map(ensureRoutes));

      setDraftRows(prev => [...prev, ...newDrafts]);
      setSubconDrafts(prev => [...prev, ...newSubconDrafts]);
      setCopyModalOpen(false);
      setCopyDate(null);

      const total = newDrafts.length + newSubconDrafts.length;
      message.success(
        `Copied ${total} delivered trip(s) from ${copyDate.format('DD/MM/YYYY')} as new loading entries` +
        (total === 0 ? ' — no delivered trips found on that date' : '')
      );
    } catch {
      message.error('Failed to copy trips');
    }
  };

  // ── Derived sets ─────────────────────────────────────────────────────────
  // A trip delivered on a later day was still on the road on the day being viewed:
  // its revenue and delivery count belong to its offloading date, not this page.
  const pageDs = selectedDate.format('YYYY-MM-DD');
  const deliveredLater = t => t.status === 'delivery' && !!t.offloading_date && t.offloading_date > pageDs;
  const deliveredOnPage = t => t.status === 'delivery' && !deliveredLater(t);
  const deliveredLaterTag = row => deliveredLater(row) && (
    <Tag color="blue" style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px' }}>
      Delivered · {dayjs(row.offloading_date).format('DD/MM/YYYY')}
    </Tag>
  );
  // Shown greyed: the amount is counted on the delivery date, not in this page's totals
  const laterRevenue = (row, val) => (
    <Tooltip title={`Counted on ${dayjs(row.offloading_date).format('DD/MM/YYYY')}, the delivery date`}>
      <Text style={{ color: colors.textSecondary }}>{Number(val).toLocaleString()}</Text>
    </Tooltip>
  );
  const vorVehicleIds    = new Set(maintenanceForDate.map(m => m.vehicle));
  const unavailAttendIds = new Set(attendanceForDate.filter(a => a.status !== 'idle').map(a => a.driver));
  const onLeaveIdsForDate = new Set(
    allLeaves
      .filter(l => !dayjs(l.start_date).isAfter(selectedDate) && !dayjs(l.end_date).isBefore(selectedDate))
      .map(l => l.driver)
  );
  const activeDrivers    = allDrivers.filter(d => d.status !== 'inactive' && !onLeaveIdsForDate.has(d.id));
  const driverOpts = allDrivers
    .filter(d => d.status !== 'inactive')
    .map(d => ({
      value: d.id, label: d.full_name,
      onLeave: onLeaveIdsForDate.has(d.id),
      disabled: onLeaveIdsForDate.has(d.id),
    }));
  const driverOptRender = (opt) => (
    <span style={{ color: opt.data.onLeave ? colors.error : undefined }}>
      {opt.label}
    </span>
  );
  const driverIdsOnTrip  = new Set(savedTrips.map(t => t.driver).filter(Boolean));
  const truckIdsOnTrip   = new Set(savedTrips.map(t => t.truck).filter(Boolean)); // all trips (for stats)
  const trailerIdsOnTrip = new Set(savedTrips.map(t => t.trailer).filter(Boolean)); // all trips (for stats)
  const draftTruckIds    = new Set(draftRows.map(r => r.truck).filter(Boolean));
  const draftTrailerIds  = new Set(draftRows.map(r => r.trailer).filter(Boolean));

  // Trucks genuinely mid-trip (loading/enroute) — must stay disabled
  const truckIdsActiveOnTrip = new Set(
    savedTrips.filter(t => !deliveredOnPage(t)).map(t => t.truck).filter(Boolean)
  );
  // Trucks that completed a delivery today with no active loading/enroute trip — selectable with warning
  const truckIdsDeliveredToday = new Set(
    savedTrips
      .filter(deliveredOnPage)
      .map(t => t.truck)
      .filter(id => id && !truckIdsActiveOnTrip.has(id))
  );

  // Trailers genuinely mid-trip (loading/enroute) — must stay disabled
  const trailerIdsActiveOnTrip = new Set(
    savedTrips.filter(t => !deliveredOnPage(t)).map(t => t.trailer).filter(Boolean)
  );
  // Trailers that delivered today — selectable (gold, no warning)
  const trailerIdsDeliveredToday = new Set(
    savedTrips
      .filter(deliveredOnPage)
      .map(t => t.trailer)
      .filter(id => id && !trailerIdsActiveOnTrip.has(id))
  );

  // VOR- and trip-aware dropdown options
  const truckOpts = trucks.map(t => ({
    value: t.id, label: t.reg_no,
    inMaint: vorVehicleIds.has(t.id),
    onTrip:  truckIdsActiveOnTrip.has(t.id) || draftTruckIds.has(t.id),
    deliveredToday: truckIdsDeliveredToday.has(t.id),
    disabled: vorVehicleIds.has(t.id) || truckIdsActiveOnTrip.has(t.id) || draftTruckIds.has(t.id),
  }));
  const trailerOpts = trailers.map(t => ({
    value: t.id, label: t.reg_no,
    inMaint: vorVehicleIds.has(t.id),
    onTrip:  trailerIdsActiveOnTrip.has(t.id) || draftTrailerIds.has(t.id),
    deliveredToday: trailerIdsDeliveredToday.has(t.id),
    disabled: vorVehicleIds.has(t.id) || trailerIdsActiveOnTrip.has(t.id) || draftTrailerIds.has(t.id),
  }));
  const vehicleOptRender = (opt) => (
    <span style={{ color: opt.data.inMaint ? colors.error : opt.data.deliveredToday ? colors.amber : undefined }}>
      {opt.label}
    </span>
  );

  // ── Stats ─────────────────────────────────────────────────────────────────
  const allAMLS   = [...savedTrips, ...draftRows];
  const allSubcon = [...subconTrips, ...subconDrafts];

  const amsDelivered   = allAMLS.filter(deliveredOnPage).reduce((s, t) => s + (t.count || 1), 0);
  const subDelivered   = allSubcon.filter(deliveredOnPage).reduce((s, t) => s + (t.count || 1), 0);
  const totalDelivered = amsDelivered + subDelivered;

  const amsRevenue   = savedTrips.filter(deliveredOnPage).reduce((s, t) => s + (parseFloat(t.revenue) || 0) * (t.count || 1), 0);
  const subRevenue   = subconTrips.filter(deliveredOnPage).reduce((s, t) => s + (parseFloat(t.revenue) || 0) * (t.count || 1), 0);
  const totalRevenue = amsRevenue + subRevenue;

  // Decided by dates, not current status, so a past day's figures don't change later:
  // loaded = loaded on this day (unless also delivered today);
  // enroute = loaded on an earlier day and still on the road on this day
  const loadingOnPage = t => t.date === pageDs && !deliveredOnPage(t);
  const enrouteOnPage = t => t.date !== pageDs && !deliveredOnPage(t);
  const amsLoadingCount    = allAMLS.filter(loadingOnPage).reduce((s, t) => s + (t.count || 1), 0);
  const subconLoadingCount = allSubcon.filter(loadingOnPage).reduce((s, t) => s + (t.count || 1), 0);
  const enrouteCount = [...allAMLS, ...allSubcon].filter(enrouteOnPage).length;

  const vorCount           = vorVehicleIds.size;
  const idleTrucks         = trucks.filter(t => !truckIdsOnTrip.has(t.id) && !vorVehicleIds.has(t.id)).length;
  const idleDrivers        = activeDrivers.filter(d => !driverIdsOnTrip.has(d.id) && !unavailAttendIds.has(d.id)).length;
  const unavailableDrivers = activeDrivers.filter(d => !driverIdsOnTrip.has(d.id) && unavailAttendIds.has(d.id)).length;
  const inactiveCount      = allDrivers.filter(d => d.status === 'inactive').length;

  // ── Truck/trailer option sets that exclude a specific row's current vehicle ─
  const editTruckOpts = (currentTruck) => trucks.map(t => ({
    value: t.id, label: t.reg_no,
    inMaint: vorVehicleIds.has(t.id),
    onTrip: (truckIdsActiveOnTrip.has(t.id) || draftTruckIds.has(t.id)) && t.id !== currentTruck,
    deliveredToday: truckIdsDeliveredToday.has(t.id) && t.id !== currentTruck,
    disabled: vorVehicleIds.has(t.id) || ((truckIdsActiveOnTrip.has(t.id) || draftTruckIds.has(t.id)) && t.id !== currentTruck),
  }));
  const editTrailerOpts = (currentTrailer) => trailers.map(t => ({
    value: t.id, label: t.reg_no,
    inMaint: vorVehicleIds.has(t.id),
    onTrip: (trailerIdsActiveOnTrip.has(t.id) || draftTrailerIds.has(t.id)) && t.id !== currentTrailer,
    deliveredToday: trailerIdsDeliveredToday.has(t.id) && t.id !== currentTrailer,
    disabled: vorVehicleIds.has(t.id) || ((trailerIdsActiveOnTrip.has(t.id) || draftTrailerIds.has(t.id)) && t.id !== currentTrailer),
  }));

  // ── AMLS table columns ────────────────────────────────────────────────────
  const amsColumns = [
    {
      title: 'Trip No', width: 150,
      sorter: (a, b) => (a.trip_no || '').localeCompare(b.trip_no || ''),
      render: (_, row) => row._isDraft
        ? <Text style={{ color: colors.textSecondary, fontSize: 11 }}>— on save</Text>
        : (
          <Space size={4} direction="vertical" style={{ gap: 2 }}>
            <Text style={{ color: colors.primary, fontWeight: 600, fontSize: 13 }}>{row.trip_no}</Text>
            {row._carriedForward && (
              <Tag color="orange" style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px' }}>
                Loading · {dayjs(row.date).format('DD/MM/YYYY')}
              </Tag>
            )}
            {row._deliveredFromPrior && (
              <Tag color="green" style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px' }}>
                Loaded · {row.date}
              </Tag>
            )}
            {deliveredLaterTag(row)}
          </Space>
        ),
    },
    {
      title: 'Truck', width: 120,
      sorter: (a, b) => (a.truck_reg || '').localeCompare(b.truck_reg || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.truck} placeholder="Select" showSearch
            onChange={v => handleDraftTruck(row._key, v)} options={truckOpts} optionRender={vehicleOptRender}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.truck} placeholder="Select" showSearch
            onChange={v => updateEditCopy(row.id, { truck: v })}
            options={editTruckOpts(row.truck)} optionRender={vehicleOptRender}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        const warnings = row.compliance_warnings || [];
        return (
          <Space size={4}>
            <Text style={{ color: colors.textPrimary }}>{row.truck_reg}</Text>
            {row.compliance_override ? (
              <Tooltip title={<>HOD override:<br />{warnings.map(w => <div key={`${w.asset}${w.document_type}`}>{w.asset} · {w.document_type} ({w.status})</div>)}</>}>
                <SafetyCertificateOutlined style={{ color: colors.amber }} />
              </Tooltip>
            ) : warnings.length > 0 && (
              <Tooltip title={<>Document problems when logged:<br />{warnings.map(w => <div key={`${w.asset}${w.document_type}`}>{w.asset} · {w.document_type} ({w.status})</div>)}</>}>
                <WarningOutlined style={{ color: colors.amber }} />
              </Tooltip>
            )}
          </Space>
        );
      },
    },
    {
      title: 'Trailer', width: 120,
      sorter: (a, b) => (a.trailer_reg || '').localeCompare(b.trailer_reg || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.trailer} placeholder="Auto/Select" showSearch allowClear
            onChange={v => updateDraft(row._key, { trailer: v ?? null })} options={trailerOpts} optionRender={vehicleOptRender}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.trailer} placeholder="Select" showSearch allowClear
            onChange={v => updateEditCopy(row.id, { trailer: v ?? null })}
            options={editTrailerOpts(row.trailer)} optionRender={vehicleOptRender}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        return <Text style={{ color: colors.textPrimary }}>{row.trailer_reg || '—'}</Text>;
      },
    },
    {
      title: 'Driver', width: 160,
      sorter: (a, b) => (a.driver_name || '').localeCompare(b.driver_name || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.driver} placeholder="Select" showSearch
            onChange={v => handleDraftDriver(row._key, v)}
            options={driverOpts} optionRender={driverOptRender}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.driver} placeholder="Select" showSearch
            onChange={v => updateEditCopy(row.id, { driver: v })}
            options={driverOpts.map(d => ({ ...d, disabled: d.onLeave && d.value !== copy?.driver }))}
            optionRender={driverOptRender}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        return <Text style={{ color: colors.textPrimary }}>{row.driver_name}</Text>;
      },
    },
    {
      title: 'Project', width: 140,
      sorter: (a, b) => (a.project_name || '').localeCompare(b.project_name || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.project} placeholder="Select" showSearch
            onChange={v => handleDraftProject(row._key, v)}
            options={projects.map(p => ({ value: p.id, label: p.name }))}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.project} placeholder="Select" showSearch
            onChange={async v => {
              const proj = projects.find(p => p.id === v);
              await ensureRoutes(v);
              updateEditCopy(row.id, { project: v, client_name: proj?.customer_name || '', route: null });
            }}
            options={projects.map(p => ({ value: p.id, label: p.name }))}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        return <Text style={{ color: colors.textPrimary }}>{row.project_name}</Text>;
      },
    },
    {
      title: 'Client', width: 110,
      sorter: (a, b) => (a.customer_name || a.client_name || '').localeCompare(b.customer_name || b.client_name || ''),
      render: (_, row) => <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{row._isDraft ? (row.client_name || '—') : (row.customer_name || '—')}</Text>,
    },
    {
      title: 'Route', width: 160,
      sorter: (a, b) => (a.route_name || '').localeCompare(b.route_name || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.route}
            placeholder={row.project ? 'Select route' : 'Project first'} disabled={!row.project} showSearch
            onChange={v => handleDraftRoute(row._key, v, row.project)}
            options={(routesByProject[row.project] || []).map(r => ({ value: r.id, label: r.name }))} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.route}
            placeholder={copy?.project ? 'Select route' : 'Project first'} disabled={!copy?.project} showSearch
            onChange={v => {
              const route = (routesByProject[copy?.project] || []).find(r => r.id === v);
              updateEditCopy(row.id, { route: v, revenue: route?.revenue || null });
            }}
            options={(routesByProject[copy?.project] || []).map(r => ({ value: r.id, label: r.name }))} />;
        return <Text style={{ color: colors.textPrimary }}>{row.route_name}</Text>;
      },
    },
    {
      title: 'Job No', width: 110,
      sorter: (a, b) => (a.job_no || '').localeCompare(b.job_no || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (row._isDraft)
          return <Input size="small" value={row.job_no || ''} placeholder="Optional"
            onChange={e => updateDraft(row._key, { job_no: e.target.value })} />;
        if (isEditing)
          return <Input size="small" value={copy?.job_no || ''} placeholder="Optional"
            onChange={e => updateEditCopy(row.id, { job_no: e.target.value })} />;
        return <Input size="small" value={dirtyTrips[row.id]?.job_no ?? (row.job_no || '')}
          placeholder="—"
          onChange={e => {
            const val = e.target.value;
            setSavedTrips(prev => prev.map(t => t.id === row.id ? { ...t, job_no: val } : t));
            setDirtyTrips(prev => ({ ...prev, [row.id]: { ...(prev[row.id] || {}), job_no: val } }));
          }}
          variant={dirtyTrips[row.id]?.job_no !== undefined ? 'outlined' : 'borderless'}
          style={dirtyTrips[row.id]?.job_no !== undefined ? { borderColor: colors.amber } : {}} />;
      },
    },
    {
      title: 'Count', width: 70,
      sorter: (a, b) => (a.count || 1) - (b.count || 1),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (row._isDraft)
          return <InputNumber size="small" min={1} max={99} value={row.count || 1} style={{ width: '100%' }}
            onChange={v => updateDraft(row._key, { count: v || 1 })} />;
        if (isEditing)
          return <InputNumber size="small" min={1} max={99} value={copy?.count || 1} style={{ width: '100%' }}
            onChange={v => updateEditCopy(row.id, { count: v || 1 })} />;
        return <Text style={{ color: (row.count || 1) > 1 ? colors.amber : colors.textSecondary, fontWeight: (row.count || 1) > 1 ? 700 : 400 }}>{row.count || 1}</Text>;
      },
    },
    {
      title: 'Revenue', width: 100,
      sorter: (a, b) => ((parseFloat(a.revenue) || 0) * (a.count || 1)) - ((parseFloat(b.revenue) || 0) * (b.count || 1)),
      render: (_, row) => {
        const val = row.status === 'delivery' ? (parseFloat(row.revenue) || 0) * (row.count || 1) : null;
        if (val && deliveredLater(row)) return laterRevenue(row, val);
        return val ? <Text style={{ color: colors.primary, fontWeight: 600 }}>{Number(val).toLocaleString()}</Text>
          : <Text style={{ color: colors.textSecondary }}>—</Text>;
      },
    },
    {
      title: 'Status', width: 130,
      sorter: (a, b) => (a.status || '').localeCompare(b.status || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        const dirty = !row._isDraft && dirtyTrips[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.status}
            onChange={v => updateDraft(row._key, { status: v })} options={STATUS_OPTIONS} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.status}
            onChange={v => updateEditCopy(row.id, { status: v })} options={STATUS_OPTIONS} />;
        return <Select size="small" value={row.status}
          onChange={v => handleStatusChange(row.id, v)} options={STATUS_OPTIONS}
          disabled={saving}
          variant={dirty ? 'outlined' : 'borderless'}
          style={{ width: '100%', ...(dirty ? { borderColor: colors.amber } : {}) }} />;
      },
    },
    {
      title: 'Offloading Date', width: 140,
      sorter: (a, b) => (a.offloading_date || '').localeCompare(b.offloading_date || ''),
      render: (_, row) => {
        const isEditing = editingTripIds.has(row.id);
        const copy = editCopies[row.id];
        if (isEditing) {
          if (copy?.status !== 'delivery') return <Text style={{ color: colors.textSecondary }}>—</Text>;
          return <DatePicker size="small" format="DD/MM/YYYY" allowClear={false} style={{ width: '100%' }}
            value={copy?.offloading_date ? dayjs(copy.offloading_date) : selectedDate}
            onChange={v => updateEditCopy(row.id, { offloading_date: v ? v.format('YYYY-MM-DD') : null })} />;
        }
        if (row._isDraft || row.status !== 'delivery') return <Text style={{ color: colors.textSecondary }}>—</Text>;
        const dirty = dirtyTrips[row.id]?.offloading_date !== undefined;
        return <DatePicker size="small" format="DD/MM/YYYY" allowClear={false}
          value={row.offloading_date ? dayjs(row.offloading_date) : null}
          onChange={v => handleOffloadingDateChange(row.id, v)}
          variant={dirty ? 'outlined' : 'borderless'}
          style={{ width: '100%', ...(dirty ? { borderColor: colors.amber } : {}) }} />;
      },
    },
    {
      title: '', width: 80, fixed: 'right',
      render: (_, row) => {
        if (row._isDraft)
          return <Button type="text" danger size="small" onClick={() => setDraftRows(prev => prev.filter(r => r._key !== row._key))}>✕</Button>;
        if (editingTripIds.has(row.id))
          return (
            <Space size={4}>
              <Button type="text" size="small" icon={<CheckOutlined />} style={{ color: colors.success }}
                onClick={() => saveEditTrip(row.id)} />
              <Button type="text" size="small" icon={<CloseOutlined />} style={{ color: colors.error }}
                onClick={() => cancelEditTrip(row.id)} />
            </Space>
          );
        return canEdit && (
          <Button type="text" size="small" icon={<EditOutlined />} style={{ color: colors.textSecondary }}
            onClick={() => startEditTrip(row)} />
        );
      },
    },
  ];

  // ── Subcon table columns ──────────────────────────────────────────────────
  const subconColumns = [
    {
      title: 'Trip No', width: 150,
      sorter: (a, b) => (a.trip_no || '').localeCompare(b.trip_no || ''),
      render: (_, row) => row._isDraft
        ? <Text style={{ color: colors.textSecondary, fontSize: 11 }}>— on save</Text>
        : (
          <Space size={4} direction="vertical" style={{ gap: 2 }}>
            <Text style={{ color: colors.info, fontWeight: 600, fontSize: 13 }}>{row.trip_no}</Text>
            {row._carriedForward && (
              <Tag color="orange" style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px' }}>
                Loading · {dayjs(row.date).format('DD/MM/YYYY')}
              </Tag>
            )}
            {row._deliveredFromPrior && (
              <Tag color="green" style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px' }}>
                Loaded · {row.date}
              </Tag>
            )}
            {deliveredLaterTag(row)}
          </Space>
        ),
    },
    {
      title: 'Subcontractor', width: 180,
      sorter: (a, b) => (a.subcontractor_name || '').localeCompare(b.subcontractor_name || ''),
      render: (_, row) => {
        const isEditing = editingSubconIds.has(row.id);
        const copy = editSubconCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.subcontractor} placeholder="Select" showSearch
            onChange={v => updateSubconDraft(row._key, { subcontractor: v })}
            options={subcontractors.map(s => ({ value: s.id, label: s.name }))}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.subcontractor} placeholder="Select" showSearch
            onChange={v => updateEditSubconCopy(row.id, { subcontractor: v })}
            options={subcontractors.map(s => ({ value: s.id, label: s.name }))}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        return <Text style={{ color: colors.textPrimary }}>{row.subcontractor_name}</Text>;
      },
    },
    pickSubconDept && {
      title: 'Department', width: 150,
      render: (_, row) => row._isDraft
        ? <Select size="small" style={{ width: '100%' }} value={row.department} placeholder="Select"
            onChange={v => updateSubconDraft(row._key, { department: v })}
            options={opsDepartments.map(d => ({ value: d.id, label: d.name }))} />
        : <Text style={{ color: colors.textSecondary }}>{row.department_name}</Text>,
    },
    {
      title: 'Project', width: 140,
      sorter: (a, b) => (a.project_name || '').localeCompare(b.project_name || ''),
      render: (_, row) => {
        const isEditing = editingSubconIds.has(row.id);
        const copy = editSubconCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.project} placeholder="Select" showSearch
            onChange={v => handleSubconProject(row._key, v)}
            options={projects.map(p => ({ value: p.id, label: p.name }))}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.project} placeholder="Select" showSearch
            onChange={async v => {
              const proj = projects.find(p => p.id === v);
              await ensureRoutes(v);
              updateEditSubconCopy(row.id, { project: v, client_name: proj?.customer_name || '', route: null });
            }}
            options={projects.map(p => ({ value: p.id, label: p.name }))}
            filterOption={(i, o) => o.label.toLowerCase().includes(i.toLowerCase())} />;
        return <Text style={{ color: colors.textPrimary }}>{row.project_name}</Text>;
      },
    },
    {
      title: 'Client', width: 110,
      sorter: (a, b) => (a.customer_name || a.client_name || '').localeCompare(b.customer_name || b.client_name || ''),
      render: (_, row) => <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{row._isDraft ? (row.client_name || '—') : (row.customer_name || '—')}</Text>,
    },
    {
      title: 'Route', width: 160,
      sorter: (a, b) => (a.route_name || '').localeCompare(b.route_name || ''),
      render: (_, row) => {
        const isEditing = editingSubconIds.has(row.id);
        const copy = editSubconCopies[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.route}
            placeholder={row.project ? 'Select route' : 'Project first'} disabled={!row.project} showSearch
            onChange={v => handleSubconRoute(row._key, v, row.project)}
            options={(routesByProject[row.project] || []).map(r => ({ value: r.id, label: r.name }))} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.route}
            placeholder={copy?.project ? 'Select route' : 'Project first'} disabled={!copy?.project} showSearch
            onChange={v => {
              const route = (routesByProject[copy?.project] || []).find(r => r.id === v);
              updateEditSubconCopy(row.id, { route: v, revenue: route?.revenue || null });
            }}
            options={(routesByProject[copy?.project] || []).map(r => ({ value: r.id, label: r.name }))} />;
        return <Text style={{ color: colors.textPrimary }}>{row.route_name}</Text>;
      },
    },
    {
      title: 'Count', width: 70,
      sorter: (a, b) => (a.count || 1) - (b.count || 1),
      render: (_, row) => {
        const isEditing = editingSubconIds.has(row.id);
        const copy = editSubconCopies[row.id];
        if (row._isDraft)
          return <InputNumber size="small" min={1} max={99} value={row.count || 1} style={{ width: '100%' }}
            onChange={v => updateSubconDraft(row._key, { count: v || 1 })} />;
        if (isEditing)
          return <InputNumber size="small" min={1} max={99} value={copy?.count || 1} style={{ width: '100%' }}
            onChange={v => updateEditSubconCopy(row.id, { count: v || 1 })} />;
        return <Text style={{ color: (row.count || 1) > 1 ? colors.amber : colors.textSecondary, fontWeight: (row.count || 1) > 1 ? 700 : 400 }}>{row.count || 1}</Text>;
      },
    },
    {
      title: 'Revenue', width: 100,
      sorter: (a, b) => ((parseFloat(a.revenue) || 0) * (a.count || 1)) - ((parseFloat(b.revenue) || 0) * (b.count || 1)),
      render: (_, row) => {
        const val = row.status === 'delivery' ? (parseFloat(row.revenue) || 0) * (row.count || 1) : null;
        if (val && deliveredLater(row)) return laterRevenue(row, val);
        return val ? <Text style={{ color: colors.info, fontWeight: 600 }}>{Number(val).toLocaleString()}</Text>
          : <Text style={{ color: colors.textSecondary }}>—</Text>;
      },
    },
    {
      title: 'Status', width: 130,
      sorter: (a, b) => (a.status || '').localeCompare(b.status || ''),
      render: (_, row) => {
        const isEditing = editingSubconIds.has(row.id);
        const copy = editSubconCopies[row.id];
        const dirty = !row._isDraft && dirtySubcon[row.id];
        if (row._isDraft)
          return <Select size="small" style={{ width: '100%' }} value={row.status}
            onChange={v => updateSubconDraft(row._key, { status: v })} options={STATUS_OPTIONS} />;
        if (isEditing)
          return <Select size="small" style={{ width: '100%' }} value={copy?.status}
            onChange={v => updateEditSubconCopy(row.id, { status: v })} options={STATUS_OPTIONS} />;
        return <Select size="small" value={row.status}
          onChange={v => handleSubconStatusChange(row.id, v)} options={STATUS_OPTIONS}
          disabled={saving}
          variant={dirty ? 'outlined' : 'borderless'}
          style={{ width: '100%', ...(dirty ? { borderColor: colors.amber } : {}) }} />;
      },
    },
    {
      title: 'Offloading Date', width: 140,
      sorter: (a, b) => (a.offloading_date || '').localeCompare(b.offloading_date || ''),
      render: (_, row) => {
        const isEditing = editingSubconIds.has(row.id);
        const copy = editSubconCopies[row.id];
        if (isEditing) {
          if (copy?.status !== 'delivery') return <Text style={{ color: colors.textSecondary }}>—</Text>;
          return <DatePicker size="small" format="DD/MM/YYYY" allowClear={false} style={{ width: '100%' }}
            value={copy?.offloading_date ? dayjs(copy.offloading_date) : selectedDate}
            onChange={v => updateEditSubconCopy(row.id, { offloading_date: v ? v.format('YYYY-MM-DD') : null })} />;
        }
        if (row._isDraft || row.status !== 'delivery') return <Text style={{ color: colors.textSecondary }}>—</Text>;
        const dirty = dirtySubcon[row.id]?.offloading_date !== undefined;
        return <DatePicker size="small" format="DD/MM/YYYY" allowClear={false}
          value={row.offloading_date ? dayjs(row.offloading_date) : null}
          onChange={v => handleSubconOffloadingDateChange(row.id, v)}
          variant={dirty ? 'outlined' : 'borderless'}
          style={{ width: '100%', ...(dirty ? { borderColor: colors.amber } : {}) }} />;
      },
    },
    {
      title: '', width: 80, fixed: 'right',
      render: (_, row) => {
        if (row._isDraft)
          return <Button type="text" danger size="small" onClick={() => setSubconDrafts(prev => prev.filter(r => r._key !== row._key))}>✕</Button>;
        if (editingSubconIds.has(row.id))
          return (
            <Space size={4}>
              <Button type="text" size="small" icon={<CheckOutlined />} style={{ color: colors.success }}
                onClick={() => saveEditSubcon(row.id)} />
              <Button type="text" size="small" icon={<CloseOutlined />} style={{ color: colors.error }}
                onClick={() => cancelEditSubcon(row.id)} />
            </Space>
          );
        return canEdit && (
          <Button type="text" size="small" icon={<EditOutlined />} style={{ color: colors.textSecondary }}
            onClick={() => startEditSubcon(row)} />
        );
      },
    },
  ];

  const amsData    = [...savedTrips.map(t => ({ ...t, key: t.id })), ...draftRows.map(r => ({ ...r, key: r._key }))];
  const subconData = [...subconTrips.map(t => ({ ...t, key: t.id })), ...subconDrafts.map(r => ({ ...r, key: r._key }))];

  // ── All Trips Excel export ───────────────────────────────────────────────
  const exportAllTripsToExcel = () => {
    const rows = allTripsData.map(t => ({
      Date: t.date,
      'Trip No': t.trip_no,
      Type: t._kind === 'amls' ? 'AMLS' : 'Subcon',
      Truck: t._kind === 'amls' ? (t.truck_reg || '—') : '—',
      Trailer: t._kind === 'amls' ? (t.trailer_reg || '—') : '—',
      Driver: t._kind === 'amls' ? (t.driver_name || '—') : '—',
      Subcontractor: t._kind === 'subcon' ? (t.subcontractor_name || '—') : '—',
      Project: t.project_name || '—',
      Client: t.customer_name || '—',
      'Route From': (() => {
        const name = t.route_name || '';
        if (name.includes(' → ')) return name.split(' → ')[0].trim();
        if (name.toLowerCase().includes(' to ')) return name.substring(0, name.toLowerCase().indexOf(' to ')).trim();
        return name || '—';
      })(),
      'Route To': (() => {
        const name = t.route_name || '';
        if (name.includes(' → ')) return name.split(' → ')[1]?.trim() || '—';
        const idx = name.toLowerCase().indexOf(' to ');
        if (idx !== -1) return name.substring(idx + 4).trim() || '—';
        return '—';
      })(),
      Count: t.count || 1,
      'Revenue (OMR)': t.status === 'delivery'
        ? parseFloat(((parseFloat(t.revenue) || 0) * (t.count || 1)).toFixed(3))
        : null,
      Status: t.status,
      'Loading Date': t.loading_date || '—',
      'Offloading Date': t.offloading_date || '—',
    }));
    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'All Trips');
    XLSX.writeFile(wb, `all_trips_${dayjs().format('YYYY-MM-DD')}.xlsx`);
  };

  // All Trips panel columns
  const allTripsColumns = [
    {
      title: 'Date', dataIndex: 'date', key: 'date', width: 100,
      sorter: (a, b) => (a.date || '').localeCompare(b.date || ''),
      render: t => <Text style={{ color: colors.textSecondary, fontSize: 12, fontFamily: 'monospace' }}>{t}</Text>,
    },
    {
      title: 'Trip No', key: 'trip_no', width: 130,
      sorter: (a, b) => (a.trip_no || '').localeCompare(b.trip_no || ''),
      render: (_, r) => (
        <Space size={4} direction="vertical" style={{ gap: 2 }}>
          <Text style={{ color: r._kind === 'amls' ? colors.primary : colors.info, fontWeight: 600, fontFamily: 'monospace', fontSize: 12 }}>
            {r.trip_no}
          </Text>
          <Tag color={r._kind === 'amls' ? 'blue' : 'cyan'} style={{ fontSize: 10, padding: '0 4px', lineHeight: '16px' }}>
            {r._kind === 'amls' ? 'AMLS' : 'Subcon'}
          </Tag>
        </Space>
      ),
    },
    {
      title: 'Truck', key: 'truck', width: 100,
      sorter: (a, b) => (a.truck_reg || '').localeCompare(b.truck_reg || ''),
      render: (_, r) => r._kind === 'amls'
        ? <Text style={{ color: colors.textPrimary, fontFamily: 'monospace', fontSize: 12 }}>{r.truck_reg || '—'}</Text>
        : <Text style={{ color: colors.textSecondary, fontSize: 12 }}>—</Text>,
    },
    {
      title: 'Trailer', key: 'trailer', width: 100,
      sorter: (a, b) => (a.trailer_reg || '').localeCompare(b.trailer_reg || ''),
      render: (_, r) => r._kind === 'amls'
        ? <Text style={{ color: colors.textPrimary, fontFamily: 'monospace', fontSize: 12 }}>{r.trailer_reg || '—'}</Text>
        : <Text style={{ color: colors.textSecondary, fontSize: 12 }}>—</Text>,
    },
    {
      title: 'Driver / Subcon', key: 'driver_subcon', width: 160,
      sorter: (a, b) => (a.driver_name || a.subcontractor_name || '').localeCompare(b.driver_name || b.subcontractor_name || ''),
      render: (_, r) => r._kind === 'amls'
        ? <Text style={{ color: colors.textPrimary, fontSize: 12 }}>{r.driver_name || '—'}</Text>
        : <Text style={{ color: colors.info, fontSize: 12 }}>{r.subcontractor_name || '—'}</Text>,
    },
    {
      title: 'Project', key: 'project', width: 130,
      sorter: (a, b) => (a.project_name || '').localeCompare(b.project_name || ''),
      render: (_, r) => <Text style={{ color: colors.textPrimary, fontSize: 12 }}>{r.project_name || '—'}</Text>,
    },
    {
      title: 'Client', key: 'client', width: 120,
      sorter: (a, b) => (a.customer_name || '').localeCompare(b.customer_name || ''),
      render: (_, r) => <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{r.customer_name || '—'}</Text>,
    },
    {
      title: 'Route', dataIndex: 'route_name', key: 'route_name', width: 150,
      sorter: (a, b) => (a.route_name || '').localeCompare(b.route_name || ''),
      render: t => <Text style={{ color: colors.textSecondary, fontSize: 12 }}>{t || '—'}</Text>,
    },
    {
      title: 'Count', key: 'count', width: 60,
      sorter: (a, b) => (a.count || 1) - (b.count || 1),
      render: (_, r) => (
        <Text style={{ color: (r.count || 1) > 1 ? colors.amber : colors.textSecondary, fontWeight: (r.count || 1) > 1 ? 700 : 400 }}>
          {r.count || 1}
        </Text>
      ),
    },
    {
      title: 'Revenue', key: 'revenue', width: 110,
      sorter: (a, b) => ((parseFloat(a.revenue) || 0) * (a.count || 1)) - ((parseFloat(b.revenue) || 0) * (b.count || 1)),
      render: (_, r) => {
        if (r.status !== 'delivery') return <Text style={{ color: colors.textSecondary }}>—</Text>;
        const val = (parseFloat(r.revenue) || 0) * (r.count || 1);
        return <Text style={{ color: r._kind === 'amls' ? colors.primary : colors.info, fontWeight: 600, fontFamily: 'monospace', fontSize: 12 }}>{val.toLocaleString(undefined, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}</Text>;
      },
    },
    {
      title: 'Status', dataIndex: 'status', key: 'status', width: 90,
      sorter: (a, b) => (a.status || '').localeCompare(b.status || ''),
      render: v => {
        const cfg = { delivery: ['success', 'Delivered'], enroute: ['processing', 'Enroute'], loading: ['warning', 'Loading'] };
        const [color, label] = cfg[v] || ['default', v];
        return <Tag color={color} style={{ fontSize: 11 }}>{label}</Tag>;
      },
    },
  ];

  return (
    <div>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>Trip Log</Title>
        <Space>
          <Button onClick={() => setSelectedDate(d => d.subtract(1, 'day'))} style={{ borderColor: colors.border, color: colors.textSecondary }}>← Prev</Button>
          <DatePicker
            value={selectedDate}
            onChange={date => date && setSelectedDate(date)}
            format="DD/MM/YYYY" allowClear={false}
            disabledDate={d => d && d.isAfter(dayjs(), 'day')}
            style={{ background: colors.bgContainer, borderColor: colors.border }}
          />
          <Button onClick={() => setSelectedDate(d => { const next = d.add(1, 'day'); return next.isAfter(dayjs(), 'day') ? d : next; })} style={{ borderColor: colors.border, color: colors.textSecondary }}>Next →</Button>
          <Button icon={<UnorderedListOutlined />} onClick={openAllTrips}
            style={{ background: colors.bgContainer, borderColor: colors.border, color: colors.textSecondary }}>
            All Trips
          </Button>
        </Space>
      </Row>

      {/* ── Stats Row 1: Delivery counts ──────────────────────────────────── */}
      <Row gutter={[10, 10]} style={{ marginBottom: 10 }}>
        <Col flex="1"><StatCard label="Total Delivered"  value={totalDelivered} color={colors.success} size={26} pad="12px 10px" /></Col>
        <Col flex="1"><StatCard label="AMLS Delivered"   value={amsDelivered}   color="#34D399"         size={26} pad="12px 10px" /></Col>
        <Col flex="1"><StatCard label="Subcon Delivered" value={subDelivered}   color={colors.info}     size={26} pad="12px 10px" /></Col>
        <Col flex="1"><StatCard label="AMLS Loading"      value={amsLoadingCount}   color={colors.amber} size={26} pad="12px 10px" /></Col>
        <Col flex="1"><StatCard label="Subcon Loading"   value={subconLoadingCount} color={colors.amber} size={26} pad="12px 10px" /></Col>
        <Col flex="1"><StatCard label="Enroute"          value={enrouteCount}   color="#60A5FA"         size={26} pad="12px 10px" /></Col>
      </Row>

      {/* ── Stats Row 2: Revenue ──────────────────────────────────────────── */}
      <Row gutter={[10, 10]} style={{ marginBottom: 10 }}>
        <Col flex="1"><StatCard label="Total Revenue (OMR)"  value={fmtRev(totalRevenue)} color={colors.primary} size={22} /></Col>
        <Col flex="1"><StatCard label="AMLS Revenue (OMR)"   value={fmtRev(amsRevenue)}   color="#34D399"         size={22} /></Col>
        <Col flex="1"><StatCard label="Subcon Revenue (OMR)" value={fmtRev(subRevenue)}   color={colors.info}     size={22} /></Col>
      </Row>

      {/* ── Stats Row 3: Fleet & drivers ──────────────────────────────────── */}
      <Row gutter={[10, 10]} style={{ marginBottom: 20 }}>
        <Col flex="1"><StatCard label="VOR Trucks"          value={vorCount}                   color={colors.error}         /></Col>
        <Col flex="1"><StatCard label="Idle Trucks"         value={idleTrucks}                 color={colors.textSecondary} /></Col>
        <Col flex="1"><StatCard label="Idle Drivers"        value={idleDrivers}                color={colors.amber}         /></Col>
        <Col flex="1"><StatCard label="Unavailable Drivers" value={unavailableDrivers}         color={colors.info}          /></Col>
        <Col flex="1"><StatCard label="Annual Leave"        value={onLeaveIdsForDate.size}     color={colors.success}       /></Col>
        <Col flex="1"><StatCard label="Inactive Drivers"    value={inactiveCount}              color={colors.textSecondary} /></Col>
      </Row>

      {/* ═══ AMLS TRIPS ═══════════════════════════════════════════════════════ */}
      <Divider orientation="left" style={{ borderColor: colors.border, margin: '0 0 12px' }}>
        <Space>
          <div style={{ width: 8, height: 8, borderRadius: '50%', background: colors.primary, display: 'inline-block' }} />
          <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 13 }}>AMLS Trips</Text>
          <Text style={{ color: colors.textSecondary, fontSize: 12 }}>({savedTrips.filter(t => !t._carriedForward).length} saved{savedTrips.filter(t => t._carriedForward).length > 0 ? ` + ${savedTrips.filter(t => t._carriedForward).length} carried` : ''})</Text>
        </Space>
      </Divider>

      <Row justify="space-between" align="middle" style={{ marginBottom: 10 }}>
        <Space style={{ visibility: canEdit ? 'visible' : 'hidden' }}>
          <Button icon={<CopyOutlined />} onClick={() => { setCopyDate(dayjs().subtract(1, 'day')); setCopyModalOpen(true); }}
            style={{ background: colors.bgContainer, borderColor: colors.border, color: colors.textSecondary }}>
            Copy Delivered
          </Button>
          <Button icon={<PlusOutlined />} onClick={handleAddRow}
            style={{ borderColor: colors.primary, color: colors.primary, background: 'transparent' }}>
            Add AMLS Row
          </Button>
        </Space>
        <Space>
          {(selectedKeys.length > 0) && (
            <Popconfirm title={`Delete ${selectedKeys.length} AMLS row(s)?`} onConfirm={handleDeleteSelected} okButtonProps={{ danger: true }}>
              <Button icon={<DeleteOutlined />} danger size="small">Delete AMLS ({selectedKeys.length})</Button>
            </Popconfirm>
          )}
          {(subconSelectedKeys.length > 0) && (
            <Popconfirm title={`Delete ${subconSelectedKeys.length} subcon row(s)?`} onConfirm={handleSubconDeleteSelected} okButtonProps={{ danger: true }}>
              <Button icon={<DeleteOutlined />} danger size="small">Delete Subcon ({subconSelectedKeys.length})</Button>
            </Popconfirm>
          )}
          {(dirtyCount > 0 || draftRows.length > 0 || subconDrafts.length > 0) && (
            <Button icon={<SaveOutlined />} type="primary" loading={saving}
              onClick={async () => { await handleSaveDirty(); await handleSaveAll(); }}
              style={{ background: colors.primary, borderColor: colors.primary, color: colors.bgBase, fontWeight: 700 }}>
              Save Changes ({dirtyCount + draftRows.length + subconDrafts.length})
            </Button>
          )}
        </Space>
      </Row>

      <Spin spinning={pageLoading}>
        <Table dataSource={amsData} columns={amsColumns} pagination={false} scroll={{ x: 1300 }} size="small"
          rowClassName={row => row._highlight ? 'highlight-reload' : ''}
          rowSelection={canEdit ? { selectedRowKeys: selectedKeys, onChange: setSelectedKeys } : undefined}
          style={{ background: colors.bgContainer, borderRadius: 8, overflow: 'hidden', marginBottom: 32 }}
          locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No AMLS trips for this date.</Text> }}
        />
      </Spin>

      {/* ═══ SUBCONTRACTOR TRIPS ══════════════════════════════════════════════ */}
      <Divider orientation="left" style={{ borderColor: colors.border, margin: '0 0 12px' }}>
        <Space>
          <div style={{ width: 8, height: 8, borderRadius: '50%', background: colors.info, display: 'inline-block' }} />
          <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 13 }}>Subcontractor Trips</Text>
          <Text style={{ color: colors.textSecondary, fontSize: 12 }}>({subconTrips.filter(t => !t._carriedForward).length} saved{subconTrips.filter(t => t._carriedForward).length > 0 ? ` + ${subconTrips.filter(t => t._carriedForward).length} carried` : ''})</Text>
        </Space>
      </Divider>

      {canEdit && (
        <Row style={{ marginBottom: 10 }}>
          <Button icon={<PlusOutlined />} onClick={handleSubconAddRow}
            style={{ borderColor: colors.info, color: colors.info, background: 'transparent' }}>
            Add Subcon Row
          </Button>
        </Row>
      )}

      <Spin spinning={pageLoading}>
        <Table dataSource={subconData} columns={subconColumns.filter(Boolean)} pagination={false} scroll={{ x: 1100 }} size="small"
          rowSelection={canEdit ? { selectedRowKeys: subconSelectedKeys, onChange: setSubconSelectedKeys } : undefined}
          style={{ background: colors.bgContainer, borderRadius: 8, overflow: 'hidden' }}
          locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No subcontractor trips for this date.</Text> }}
        />
      </Spin>

      {/* ── Copy Delivered modal ─────────────────────────────────────────── */}
      <TripDocumentCheckModal
        blocked={blockedTrips}
        onClose={() => setBlockedTrips([])}
        onOverrideSave={handleOverrideSave}
      />

      <Modal
        title={<Text style={{ color: colors.textPrimary }}>Copy delivered trips from a previous date</Text>}
        open={copyModalOpen}
        onOk={handleCopyFromDate}
        onCancel={() => { setCopyModalOpen(false); setCopyDate(null); }}
        okText="Copy Delivered Trips"
        okButtonProps={{ style: { background: colors.primary, borderColor: colors.primary, color: colors.bgBase } }}
      >
        <DatePicker style={{ width: '100%', marginBottom: 16 }} format="DD/MM/YYYY"
          onChange={setCopyDate} disabledDate={d => d && d >= selectedDate} />
        <div style={{ background: colors.bgBase, borderRadius: 6, padding: 12 }}>
          <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block', marginBottom: 4 }}>
            • Only <Text style={{ color: colors.success, fontSize: 12 }}>Delivered</Text> trips from the selected date are copied
          </Text>
          <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block', marginBottom: 4 }}>
            • Copied trips are added as new <Text style={{ color: colors.amber, fontSize: 12 }}>Loading</Text> drafts for today
          </Text>
          <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block' }}>
            • Loading &amp; Enroute trips carry forward automatically — no need to copy them
          </Text>
        </div>
      </Modal>

      {/* ── All Trips Drawer ─────────────────────────────────────────────── */}
      <Drawer
        title={
          <Row justify="space-between" align="middle">
            <Space>
              <UnorderedListOutlined style={{ color: colors.primary }} />
              <Text style={{ color: colors.textPrimary, fontWeight: 700 }}>All Trips</Text>
              <Tag color="default">{allTripsData.length}</Tag>
            </Space>
            <Button
              icon={<DownloadOutlined />}
              size="small"
              disabled={allTripsData.length === 0}
              onClick={exportAllTripsToExcel}
              style={{ borderColor: colors.border, color: colors.textSecondary, marginRight: 32 }}
            >
              Export Excel
            </Button>
          </Row>
        }
        open={allTripsOpen}
        onClose={() => setAllTripsOpen(false)}
        width={1100}
        styles={{ body: { padding: 0, background: colors.bgBase }, header: { background: colors.bgContainer, borderBottom: `1px solid ${colors.border}` } }}
      >
        <Spin spinning={allTripsLoading}>
          <Table
            dataSource={allTripsData.map((t, i) => ({ ...t, key: i }))}
            columns={allTripsColumns}
            size="small"
            pagination={{ pageSize: 30, showTotal: t => `${t} trips`, showSizeChanger: false }}
            scroll={{ x: 1150 }}
            style={{ borderRadius: 0 }}
            locale={{ emptyText: <Text style={{ color: colors.textSecondary }}>No trips found.</Text> }}
          />
        </Spin>
      </Drawer>
    </div>
  );
};

export default TripLogging;
