import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Row, Col, Button, Space, Tag, Select, Input, DatePicker, Alert, Tooltip, Popconfirm,
  Empty, Spin, Typography, Badge, message,
} from 'antd';
import {
  ArrowLeftOutlined, CheckOutlined, CloseOutlined, PlusOutlined, DeleteOutlined, RotateRightOutlined,
  EyeOutlined, FilePdfOutlined, BorderOuterOutlined, FileOutlined, ReloadOutlined, WarningOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import {
  getSource, saveSuggestions, confirmSuggestion, skipSuggestions, reprocessSource,
  pageImageUrl, openOriginal, previewParts, blobErrorText, APPLIES_LABEL,
} from '../../api/documents';
import { fetchAllPages } from '../../api/pagination';
import { errorText } from '../../api/core';
import { useAccess } from '../../context/AuthContext';
import { colors } from '../../theme';
import PageCanvas from './PageCanvas';
import { assess, acceptedList, accepts, derivedExpiry, LEVEL_COLOR } from './rules';

const { Text } = Typography;
const fmt = (d) => (d ? dayjs(d).format('DD/MM/YYYY') : '—');

// Dark-theme friendly notice: coloured bar, readable text
const Note = ({ color, children }) => (
  <div style={{
    borderLeft: `3px solid ${color}`, background: `${color}1f`, color: colors.textPrimary,
    padding: '5px 10px', fontSize: 12, borderRadius: 4, lineHeight: 1.45,
  }}>
    {children}
  </div>
);
const newId = () => Math.random().toString(16).slice(2, 14);

const Review = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const { canEdit } = useAccess();

  const [source, setSource] = useState(null);
  const [suggestions, setSuggestions] = useState([]);
  const [types, setTypes] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [drivers, setDrivers] = useState([]);
  const [images, setImages] = useState({});
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState(null);
  const [drawMode, setDrawMode] = useState(false);
  const [partPage, setPartPage] = useState(null);   // page picked in "Add another part"
  const [busy, setBusy] = useState(null);
  const dirty = useRef(false);

  // ── Load ──────────────────────────────────────────────────────────────────
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [src, t, v, d] = await Promise.all([
          getSource(id),
          fetchAllPages('/documents/types/', { active_only: true }),
          fetchAllPages('/fleet/vehicles/'),
          fetchAllPages('/drivers/drivers/'),
        ]);
        if (cancelled) return;
        setSource(src.data);
        setSuggestions(src.data.suggestions);
        setTypes(t);
        setVehicles(v);
        setDrivers(d);
        const first = src.data.suggestions.find((s) => s.state === 'pending');
        if (first) { setSelectedId(first.id); setPage(first.parts[0]?.page || 1); }
      } catch {
        message.error('Failed to load this upload');
      }
    })();
    return () => { cancelled = true; };
  }, [id]);

  // Page images are behind login, so they are fetched as blobs
  useEffect(() => {
    if (!source) return undefined;
    let cancelled = false;
    const urls = [];
    (async () => {
      for (const p of source.pages) {
        try {
          const url = await pageImageUrl(source.id, p.page);
          urls.push(url);
          if (!cancelled) setImages((prev) => ({ ...prev, [p.page]: url }));
        } catch { /* shown as a spinner */ }
      }
    })();
    return () => { cancelled = true; urls.forEach(URL.revokeObjectURL); };
  }, [source?.id]); // eslint-disable-line

  // Save drafts shortly after edits so work is not lost on refresh
  useEffect(() => {
    if (!dirty.current || !source || !canEdit) return undefined;
    const timer = setTimeout(() => {
      dirty.current = false;
      saveSuggestions(source.id, suggestions).catch(() => {});
    }, 1500);
    return () => clearTimeout(timer);
  }, [suggestions, source, canEdit]);

  // A new document selected → forget the previous one's part picker / draw mode
  useEffect(() => { setPartPage(null); setDrawMode(false); }, [selectedId]);

  const typeById = useMemo(() => Object.fromEntries(types.map((t) => [t.id, t])), [types]);
  const vehicleById = useMemo(() => Object.fromEntries(vehicles.map((v) => [v.id, v])), [vehicles]);
  const driverById = useMemo(() => Object.fromEntries(drivers.map((d) => [d.id, d])), [drivers]);

  const assetOf = useCallback((s) => (s.driver ? driverById[s.driver] : vehicleById[s.vehicle]), [driverById, vehicleById]);

  // The driver/vehicle most documents in this upload belong to (for misfile hints)
  const mainAsset = useMemo(() => {
    const counts = {};
    suggestions.forEach((s) => {
      const key = s.vehicle ? `v${s.vehicle}` : s.driver ? `d${s.driver}` : null;
      if (key) counts[key] = (counts[key] || 0) + 1;
    });
    const [key, n] = Object.entries(counts).sort((a, b) => b[1] - a[1])[0] || [];
    if (!key || n < 3 || n < suggestions.length * 0.6) return null;
    const asset = key[0] === 'v' ? vehicleById[key.slice(1)] : driverById[key.slice(1)];
    return asset && { id: asset.id, kind: key[0] === 'v' ? 'vehicle' : 'driver', label: asset.reg_no || asset.full_name };
  }, [suggestions, vehicleById, driverById]);

  const rows = useMemo(() => suggestions.map((s, index) => {
    const type = typeById[s.document_type];
    const asset = assetOf(s);
    const twin = suggestions.slice(0, index).find((o) => o.state !== 'skipped' && o.document_type && o.document_type === s.document_type
      && o.driver === s.driver && o.vehicle === s.vehicle && o.expiry_date === s.expiry_date
      && (o.number || '') === (s.number || ''));
    const { level, issues } = assess(s, type, asset, {
      duplicateOf: twin && (typeById[twin.document_type]?.name || 'another document'),
      mainAsset,
    });
    const label = `${type?.name || s.title_as_printed || 'Unknown'}${asset ? ` · ${asset.reg_no || asset.full_name}` : ''}`;
    return { ...s, type, asset, level: s.state === 'pending' ? level : null, issues, label };
  }), [suggestions, typeById, assetOf, mainAsset]);

  const selected = rows.find((r) => r.id === selectedId);
  const pending = rows.filter((r) => r.state === 'pending');
  const ready = pending.filter((r) => r.level === 'green');

  // ── Editing ───────────────────────────────────────────────────────────────
  const update = (sid, patch) => {
    dirty.current = true;
    setSuggestions((prev) => prev.map((s) => {
      if (s.id !== sid) return s;
      const next = { ...s, ...patch };
      // Keep expiry in step with categories/issue date unless the user typed one
      const type = typeById[next.document_type];
      if (!next.expiry_manual && type && ('endorsements' in patch || 'issue_date' in patch || 'document_type' in patch)) {
        const derived = derivedExpiry(type, next);
        if (derived) {
          next.expiry_date = derived.format('YYYY-MM-DD');
          next.expiry_source = acceptedList(type).length ? 'printed' : 'calculated';
        }
      }
      return next;
    }));
  };

  const setType = (s, typeId) => {
    const type = typeById[typeId];
    const patch = { document_type: typeId };
    if (type) {
      patch.subject = type.applies_to === 'driver' ? 'driver' : 'vehicle';
      const asset = assetOf(s);
      const fits = asset && (type.applies_to === 'driver' ? !!s.driver : asset.type === type.applies_to);
      if (!fits) { patch.driver = null; patch.vehicle = null; }
    }
    update(s.id, patch);
  };

  const setAsset = (s, value) => {
    if (s.subject === 'driver') { update(s.id, { driver: value || null, vehicle: null }); return; }
    const vehicle = vehicleById[value];
    const patch = { vehicle: value || null, driver: null };
    // Mulkiya/RAS exist for trucks and trailers — follow the vehicle
    const type = typeById[s.document_type];
    if (vehicle && type && type.applies_to !== vehicle.type) {
      const twin = types.find((t) => t.name === type.name && t.applies_to === vehicle.type);
      if (twin) patch.document_type = twin.id;
    }
    update(s.id, patch);
  };

  const updatePart = (sid, index, patch) => {
    const s = suggestions.find((x) => x.id === sid);
    update(sid, { parts: s.parts.map((p, i) => (i === index ? { ...p, ...patch } : p)) });
  };

  const addPart = (part) => {
    if (!selected) return;
    const rotation = part.rotation ?? selected.parts[0]?.rotation ?? 0;
    update(selected.id, { parts: [...selected.parts, { ...part, rotation }] });
  };

  // "Add another part" — e.g. a card's back side the reader missed on another page
  const suggestedPartPage = (s) => {
    const used = new Set(s.parts.map((p) => p.page));
    return source.pages.find((p) => !used.has(p.page) && !p.blank)?.page ?? page;
  };
  const startCropOn = (target) => {
    setPage(target);
    setDrawMode(true);
  };

  const removePart = (index) => update(selected.id, { parts: selected.parts.filter((_, i) => i !== index) });

  const addDocument = () => {
    const s = {
      id: newId(), state: 'pending', document_type: null, type_as_read: '', title_as_printed: '',
      subject: 'vehicle', driver: null, vehicle: null, printed_ids: [], read_as: '', number: '',
      issue_date: '', expiry_date: '', expiry_source: '', endorsements: [],
      parts: [{ page, box: [], rotation: 0 }], confidence: 'high', notes: '', current_document: null, current_expiry: '',
    };
    dirty.current = true;
    setSuggestions((prev) => [...prev, s]);
    setSelectedId(s.id);
  };

  // ── Actions ───────────────────────────────────────────────────────────────
  const payloadFor = (s) => ({
    suggestion_id: s.id,
    document_type: s.document_type,
    driver: s.driver || null,
    vehicle: s.vehicle || null,
    number: s.number || '',
    issue_date: s.issue_date || null,
    expiry_date: s.expiry_date || null,
    endorsements: (s.endorsements || []).filter((e) => e.name).map((e) => ({ name: e.name, expiry_date: e.expiry_date || null })),
    parts: s.parts,
  });

  const mergeStates = (serverSource) => {
    const state = Object.fromEntries(serverSource.suggestions.map((s) => [s.id, s]));
    setSuggestions((prev) => prev.map((s) => (state[s.id] ? { ...s, state: state[s.id].state, document: state[s.id].document } : s)));
    setSource((prev) => ({ ...prev, status: serverSource.status, counts: serverSource.counts }));
  };

  const selectNextPending = (afterId) => {
    const order = rows.filter((r) => r.state === 'pending' && r.id !== afterId);
    const next = order[0];
    setSelectedId(next?.id || null);
    if (next?.parts[0]) setPage(next.parts[0].page);
  };

  const confirm = async (s, { quiet = false } = {}) => {
    // Persist drafts first so a manually added suggestion exists server-side
    await saveSuggestions(source.id, suggestions);
    dirty.current = false;
    const res = await confirmSuggestion(source.id, payloadFor(s));
    mergeStates(res.data.source);
    if (!quiet) {
      message.success(res.data.filed_as_history ? 'Filed as history (older than the current one)' : 'Filed');
      selectNextPending(s.id);
    }
    return res;
  };

  const handleConfirm = async (s) => {
    setBusy(s.id);
    try {
      await confirm(s);
    } catch (err) {
      message.error(errorText(err, 'Could not file this document'), 6);
    } finally {
      setBusy(null);
    }
  };

  const handleConfirmReady = async () => {
    setBusy('all');
    let done = 0;
    for (const s of ready) {
      try {
        await confirm(s, { quiet: true });
        done += 1;
      } catch (err) {
        message.error(`${s.label}: ${errorText(err, 'failed')}`, 6);
      }
    }
    message.success(`${done} document${done === 1 ? '' : 's'} filed`);
    selectNextPending(null);
    setBusy(null);
  };

  const handleSkip = async (s) => {
    setBusy(s.id);
    try {
      await saveSuggestions(source.id, suggestions);
      dirty.current = false;
      const res = await skipSuggestions(source.id, [s.id]);
      mergeStates(res.data);
      selectNextPending(s.id);
    } catch (err) {
      message.error(errorText(err, 'Failed to skip'));
    } finally {
      setBusy(null);
    }
  };

  const handlePreview = async (s) => {
    try {
      await previewParts(source.id, s.parts);
    } catch (err) {
      message.error(await blobErrorText(err, 'Preview failed'));
    }
  };

  const handleReprocess = async () => {
    try {
      await reprocessSource(source.id);
      message.success('Sent back to the reader');
      navigate('/documents/inbox');
    } catch (err) {
      message.error(errorText(err, 'Failed'));
    }
  };

  if (!source) return <div style={{ padding: 60, textAlign: 'center' }}><Spin /></div>;

  const pageInfo = source.pages.find((p) => p.page === page);
  const pagesUsed = new Set(rows.filter((r) => r.state !== 'skipped').flatMap((r) => r.parts.map((p) => p.page)));
  const editable = canEdit && selected?.state === 'pending';

  // ── Render ────────────────────────────────────────────────────────────────
  const typeOptions = ['truck', 'trailer', 'driver'].map((kind) => ({
    label: `${APPLIES_LABEL[kind]} documents`,
    options: types.filter((t) => t.applies_to === kind).map((t) => ({ value: t.id, label: t.name })),
  }));

  const assetOptions = (s) => {
    if (s.subject === 'driver') {
      return drivers.map((d) => ({ value: d.id, label: `${d.full_name} · ${d.civil_id}` }));
    }
    const kind = s.type?.applies_to;
    return vehicles
      .filter((v) => !kind || kind === 'driver' || v.type === kind)
      .map((v) => ({ value: v.id, label: `${v.reg_no} · ${v.type === 'truck' ? 'Truck' : 'Trailer'}` }));
  };

  const renderEditor = (s) => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {s.issues.map((i) => <Note key={i.text} color={LEVEL_COLOR[i.level]}>{i.text}</Note>)}
      {s.notes && <Note color={colors.info}>Reader: {s.notes}</Note>}

      <div>
        <Text type="secondary" style={{ fontSize: 12 }}>Document type</Text>
        <Select style={{ width: '100%' }} value={s.document_type} options={typeOptions} placeholder="Choose type"
          disabled={!editable} onChange={(v) => setType(s, v)} showSearch optionFilterProp="label" />
        {s.title_as_printed && <Text type="secondary" style={{ fontSize: 11 }}>Printed title: {s.title_as_printed}</Text>}
      </div>

      <div>
        <Text type="secondary" style={{ fontSize: 12 }}>
          {s.subject === 'driver' ? 'Driver' : 'Vehicle'}
          {s.read_as && <> — read as <Text code>{s.read_as}</Text></>}
        </Text>
        <Select style={{ width: '100%' }} value={s.subject === 'driver' ? s.driver : s.vehicle}
          options={assetOptions(s)} placeholder={`Choose ${s.subject === 'driver' ? 'driver' : 'vehicle'}`}
          disabled={!editable} onChange={(v) => setAsset(s, v)} showSearch optionFilterProp="label" allowClear />
        {editable && !s.document_type && (
          <Button size="small" type="link" style={{ padding: 0 }}
            onClick={() => update(s.id, { subject: s.subject === 'driver' ? 'vehicle' : 'driver', driver: null, vehicle: null })}>
            This is a {s.subject === 'driver' ? 'vehicle' : 'driver'} document
          </Button>
        )}
      </div>

      <Row gutter={8}>
        <Col span={24}>
          <Text type="secondary" style={{ fontSize: 12 }}>Number</Text>
          <Input value={s.number} disabled={!editable} onChange={(e) => update(s.id, { number: e.target.value })} />
        </Col>
      </Row>
      <Row gutter={8}>
        <Col span={12}>
          <Text type="secondary" style={{ fontSize: 12 }}>Issue date</Text>
          <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" disabled={!editable}
            value={s.issue_date ? dayjs(s.issue_date) : null}
            onChange={(d) => update(s.id, { issue_date: d ? d.format('YYYY-MM-DD') : '' })} />
        </Col>
        <Col span={12}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            Expiry {s.expiry_source && <Tag style={{ fontSize: 10, marginLeft: 4 }}>{s.expiry_manual ? 'entered' : s.expiry_source}</Tag>}
          </Text>
          <DatePicker style={{ width: '100%' }} format="DD/MM/YYYY" disabled={!editable}
            value={s.expiry_date ? dayjs(s.expiry_date) : null}
            onChange={(d) => update(s.id, { expiry_date: d ? d.format('YYYY-MM-DD') : '', expiry_manual: true })} />
        </Col>
      </Row>

      {(acceptedList(s.type).length > 0 || s.endorsements?.length > 0) && (
        <div>
          <Text type="secondary" style={{ fontSize: 12 }}>
            Categories {acceptedList(s.type).length > 0 && `(accepted: ${acceptedList(s.type).join(' / ')})`}
          </Text>
          {(s.endorsements || []).map((e, i) => (
            <Row key={i} gutter={6} style={{ marginTop: 4 }} align="middle">
              <Col flex="auto">
                <Input size="small" value={e.name} disabled={!editable}
                  suffix={accepts(s.type, e.name) ? <CheckOutlined style={{ color: colors.success }} /> : null}
                  onChange={(ev) => update(s.id, { endorsements: s.endorsements.map((x, j) => (j === i ? { ...x, name: ev.target.value } : x)) })} />
              </Col>
              <Col flex="130px">
                <DatePicker size="small" format="DD/MM/YYYY" disabled={!editable} style={{ width: '100%' }}
                  value={e.expiry_date ? dayjs(e.expiry_date) : null}
                  onChange={(d) => update(s.id, { endorsements: s.endorsements.map((x, j) => (j === i ? { ...x, expiry_date: d ? d.format('YYYY-MM-DD') : '' } : x)) })} />
              </Col>
              {editable && (
                <Col flex="24px">
                  <Button size="small" type="text" danger icon={<DeleteOutlined />}
                    onClick={() => update(s.id, { endorsements: s.endorsements.filter((_, j) => j !== i) })} />
                </Col>
              )}
            </Row>
          ))}
          {editable && (
            <Button size="small" type="dashed" icon={<PlusOutlined />} style={{ marginTop: 4 }}
              onClick={() => update(s.id, { endorsements: [...(s.endorsements || []), { name: '', expiry_date: '' }] })}>
              Category
            </Button>
          )}
        </div>
      )}

      <div>
        <Text type="secondary" style={{ fontSize: 12 }}>Pages / crops</Text>
        {s.parts.map((p, i) => (
          <Row key={i} align="middle" style={{ marginTop: 4 }} gutter={6}>
            <Col flex="auto">
              <Button size="small" type={p.page === page ? 'primary' : 'default'} onClick={() => setPage(p.page)}
                icon={p.box?.length ? <BorderOuterOutlined /> : <FileOutlined />}>
                Page {p.page} · {p.box?.length ? 'cropped' : 'whole page'}{p.rotation ? ` · ↻${p.rotation}°` : ''}
              </Button>
            </Col>
            {editable && (
              <>
                <Col><Tooltip title="Rotate 90°"><Button size="small" icon={<RotateRightOutlined />}
                  onClick={() => updatePart(s.id, i, { rotation: ((p.rotation || 0) + 90) % 360 })} /></Tooltip></Col>
                {p.box?.length > 0 && (
                  <Col><Tooltip title="Use the whole page"><Button size="small" icon={<FileOutlined />}
                    onClick={() => updatePart(s.id, i, { box: [] })} /></Tooltip></Col>
                )}
                <Col><Button size="small" danger icon={<DeleteOutlined />} onClick={() => removePart(i)} /></Col>
              </>
            )}
          </Row>
        ))}
        {editable && source.pages.length > 0 && (() => {
          const target = partPage ?? suggestedPartPage(s);
          return (
            <div style={{ marginTop: 8 }}>
              <Text style={{ fontSize: 12, color: colors.textSecondary }}>
                Add another part (e.g. the back side):
              </Text>
              <Space.Compact style={{ display: 'flex', marginTop: 4 }}>
                <Select size="small" value={target} onChange={setPartPage} style={{ width: 96 }}
                  options={source.pages.map((p) => ({ value: p.page, label: `Page ${p.page}` }))} />
                <Button size="small" icon={<BorderOuterOutlined />} onClick={() => startCropOn(target)}>
                  Crop from page {target}
                </Button>
                <Button size="small" icon={<FileOutlined />}
                  disabled={s.parts.some((p) => p.page === target && !p.box?.length)}
                  onClick={() => { addPart({ page: target, box: [] }); setPage(target); }}>
                  Whole page
                </Button>
              </Space.Compact>
            </div>
          );
        })()}
      </div>

      <Space wrap style={{ marginTop: 4 }}>
        <Button icon={<EyeOutlined />} onClick={() => handlePreview(s)} disabled={!s.parts.length}>Preview PDF</Button>
        {editable && (
          <>
            <Button icon={<CloseOutlined />} loading={busy === s.id} onClick={() => handleSkip(s)}>Skip</Button>
            <Button type="primary" icon={<CheckOutlined />} loading={busy === s.id}
              disabled={s.level === 'red'} onClick={() => handleConfirm(s)}>
              Confirm
            </Button>
          </>
        )}
      </Space>
    </div>
  );

  return (
    <>
      {/* Header */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 12 }} gutter={[8, 8]}>
        <Col>
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/documents/inbox')} />
            <Text style={{ color: colors.textPrimary, fontWeight: 700, fontSize: 15 }}>{source.original_name}</Text>
            <Tag>{source.page_count} pages</Tag>
            <Tag color="gold">{pending.length} to review</Tag>
            {source.counts.confirmed > 0 && <Tag color="green">{source.counts.confirmed} filed</Tag>}
          </Space>
        </Col>
        <Col>
          <Space>
            <Button icon={<FilePdfOutlined />} onClick={() => openOriginal(source.id)}>Original</Button>
            {canEdit && source.counts.confirmed === 0 && (
              <Popconfirm title="Read this upload again?" description="Your edits on this page will be replaced."
                onConfirm={handleReprocess}>
                <Button icon={<ReloadOutlined />}>Reprocess</Button>
              </Popconfirm>
            )}
            {canEdit && <Button icon={<PlusOutlined />} onClick={addDocument}>Add document</Button>}
            {canEdit && (
              <Button type="primary" icon={<CheckOutlined />} disabled={!ready.length} loading={busy === 'all'}
                onClick={handleConfirmReady}>
                Confirm all ready ({ready.length})
              </Button>
            )}
          </Space>
        </Col>
      </Row>

      {source.error && (
        <Alert type="warning" showIcon icon={<WarningOutlined />} style={{ marginBottom: 12 }}
          message={source.error}
          description="Use “Add document” to file the pages by hand." />
      )}

      <Row gutter={14} wrap={false}>
        {/* Page strip */}
        <Col flex="96px" style={{ maxHeight: 'calc(100vh - 210px)', overflowY: 'auto' }}>
          {source.pages.map((p) => (
            <div key={p.page} onClick={() => setPage(p.page)} style={{
              marginBottom: 8, cursor: 'pointer', borderRadius: 4, padding: 2,
              border: `2px solid ${p.page === page ? colors.primary : 'transparent'}`,
              opacity: p.blank && !pagesUsed.has(p.page) ? 0.4 : 1,
            }}>
              <Badge dot={pagesUsed.has(p.page)} color={colors.success} offset={[-4, 4]}>
                {images[p.page]
                  ? <img src={images[p.page]} alt="" style={{ width: 84, display: 'block', background: '#fff' }} />
                  : <div style={{ width: 84, height: 110, background: colors.bgElevated }} />}
              </Badge>
              <div style={{ fontSize: 11, color: colors.textSecondary, textAlign: 'center' }}>
                {p.page}{p.blank ? ' · blank' : ''}
              </div>
            </div>
          ))}
        </Col>

        {/* Page */}
        <Col flex="auto" style={{ minWidth: 0 }}>
          {editable && (
            <Space style={{ marginBottom: 8 }} wrap>
              <Text style={{ fontSize: 12, color: colors.textSecondary }}>Editing: <b style={{ color: colors.textPrimary }}>{selected.label}</b></Text>
              <Button size="small" type={drawMode ? 'primary' : 'default'} icon={<BorderOuterOutlined />}
                onClick={() => setDrawMode(!drawMode)}>
                {drawMode ? 'Drag on the page to crop…' : 'Draw crop on this page'}
              </Button>
              <Button size="small" icon={<FileOutlined />}
                onClick={() => addPart({ page, box: [] })}
                disabled={selected.parts.some((p) => p.page === page && !p.box?.length)}>
                Add whole page {page}
              </Button>
            </Space>
          )}
          {drawMode && editable && (
            <div style={{
              borderLeft: `3px solid ${colors.primary}`, background: `${colors.primary}1f`, color: colors.textPrimary,
              padding: '6px 10px', fontSize: 12, borderRadius: 4, marginBottom: 8,
              maxWidth: pageInfo && pageInfo.width > pageInfo.height ? 1000 : 760,
            }}>
              Drag a box on page {page} around the part to add to <b>{selected.label}</b>.{' '}
              <Button size="small" type="link" style={{ padding: 0 }} onClick={() => setDrawMode(false)}>Cancel</Button>
            </div>
          )}
          <div style={{ maxWidth: pageInfo && pageInfo.width > pageInfo.height ? 1000 : 760 }}>
            <PageCanvas
              src={images[page]}
              page={page}
              documents={rows.filter((r) => r.state === 'pending')}
              selectedId={editable ? selectedId : null}
              drawMode={drawMode && editable}
              onSelect={(sid) => setSelectedId(sid)}
              onChangeBox={(sid, index, box) => updatePart(sid, index, { box })}
              onDrawBox={(box) => { addPart({ page, box }); setDrawMode(false); setPartPage(null); }}
            />
          </div>
        </Col>

        {/* Documents */}
        <Col flex="400px" style={{ maxHeight: 'calc(100vh - 210px)', overflowY: 'auto' }}>
          {rows.length === 0 && <Empty description="No documents found yet — use Add document" />}
          {rows.map((r) => {
            const open = r.id === selectedId;
            return (
              <div key={r.id} style={{
                background: colors.bgContainer, borderRadius: 6, marginBottom: 8, padding: 10,
                border: `1px solid ${open ? colors.primary : colors.border}`,
                opacity: r.state === 'skipped' ? 0.5 : 1,
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}
                  onClick={() => { setSelectedId(open ? null : r.id); if (!open && r.parts[0]) setPage(r.parts[0].page); }}>
                  {r.state === 'pending'
                    ? <span style={{ width: 10, height: 10, borderRadius: '50%', background: LEVEL_COLOR[r.level], flexShrink: 0 }} />
                    : <Tag color={r.state === 'confirmed' ? 'green' : 'default'} style={{ margin: 0 }}>{r.state === 'confirmed' ? 'Filed' : 'Skipped'}</Tag>}
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ color: colors.textPrimary, fontWeight: 600, fontSize: 13 }}>{r.type?.name || r.title_as_printed || 'Unknown document'}</div>
                    <div style={{ color: colors.textSecondary, fontSize: 12 }}>
                      {r.asset ? (r.asset.reg_no || r.asset.full_name) : <span style={{ color: colors.error }}>No match{r.read_as ? ` (${r.read_as})` : ''}</span>}
                      {' · '}exp {fmt(r.expiry_date)}
                    </div>
                  </div>
                </div>
                {open && <div style={{ marginTop: 10 }}>{renderEditor(r)}</div>}
              </div>
            );
          })}
        </Col>
      </Row>
    </>
  );
};

export default Review;
