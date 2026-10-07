import React, { useRef, useState } from 'react';
import { Spin } from 'antd';
import { LEVEL_COLOR } from './rules';

// One page image with document boxes on top (0–1000 coordinates).
// The selected document's boxes can be moved/resized; in draw mode a drag on
// the page creates a new box for it.
const clamp = (v) => Math.max(0, Math.min(1000, v));

const PageCanvas = ({ src, page, documents, selectedId, drawMode, onChangeBox, onDrawBox, onSelect }) => {
  const ref = useRef(null);
  const [drag, setDrag] = useState(null);     // {mode, docId, partIndex, start, box}
  const [draft, setDraft] = useState(null);   // box being drawn

  const toUnits = (e) => {
    const rect = ref.current.getBoundingClientRect();
    return [clamp(((e.clientX - rect.left) / rect.width) * 1000), clamp(((e.clientY - rect.top) / rect.height) * 1000)];
  };

  const startDrag = (e, mode, docId, partIndex, box) => {
    e.stopPropagation();
    e.preventDefault();
    if (docId !== selectedId) { onSelect(docId); return; }
    e.currentTarget.setPointerCapture?.(e.pointerId);
    setDrag({ mode, docId, partIndex, start: toUnits(e), box });
  };

  const onPointerDown = (e) => {
    if (!drawMode || !selectedId) return;
    e.preventDefault();
    const [x, y] = toUnits(e);
    ref.current.setPointerCapture?.(e.pointerId);
    setDraft({ start: [x, y], box: [x, y, x, y] });
  };

  const onPointerMove = (e) => {
    if (draft) {
      const [x, y] = toUnits(e);
      const [sx, sy] = draft.start;
      setDraft({ ...draft, box: [Math.min(sx, x), Math.min(sy, y), Math.max(sx, x), Math.max(sy, y)] });
      return;
    }
    if (!drag) return;
    const [x, y] = toUnits(e);
    const dx = x - drag.start[0];
    const dy = y - drag.start[1];
    let [x0, y0, x1, y1] = drag.box;
    if (drag.mode === 'move') {
      const w = x1 - x0;
      const h = y1 - y0;
      x0 = clamp(Math.min(x0 + dx, 1000 - w)); y0 = clamp(Math.min(y0 + dy, 1000 - h));
      x1 = x0 + w; y1 = y0 + h;
    } else {
      if (drag.mode.includes('w')) x0 = clamp(Math.min(x0 + dx, x1 - 20));
      if (drag.mode.includes('e')) x1 = clamp(Math.max(x1 + dx, x0 + 20));
      if (drag.mode.includes('n')) y0 = clamp(Math.min(y0 + dy, y1 - 20));
      if (drag.mode.includes('s')) y1 = clamp(Math.max(y1 + dy, y0 + 20));
    }
    onChangeBox(drag.docId, drag.partIndex, [x0, y0, x1, y1].map(Math.round));
  };

  const onPointerUp = () => {
    if (draft) {
      const [x0, y0, x1, y1] = draft.box.map(Math.round);
      if (x1 - x0 > 15 && y1 - y0 > 15) onDrawBox([x0, y0, x1, y1]);
      setDraft(null);
    }
    setDrag(null);
  };

  const boxStyle = (box) => ({
    position: 'absolute',
    left: `${box[0] / 10}%`, top: `${box[1] / 10}%`,
    width: `${(box[2] - box[0]) / 10}%`, height: `${(box[3] - box[1]) / 10}%`,
  });

  const handles = ['nw', 'ne', 'sw', 'se'];

  return (
    <div
      ref={ref}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerLeave={onPointerUp}
      style={{
        position: 'relative', width: '100%', userSelect: 'none', touchAction: 'none',
        cursor: drawMode ? 'crosshair' : 'default', background: '#fff', borderRadius: 4,
      }}
    >
      {src ? <img src={src} alt={`Page ${page}`} draggable={false} style={{ width: '100%', display: 'block', borderRadius: 4 }} />
        : <div style={{ height: 600, display: 'flex', alignItems: 'center', justifyContent: 'center' }}><Spin /></div>}

      {documents.flatMap((doc) => doc.parts.map((part, index) => {
        if (part.page !== page) return null;
        const selected = doc.id === selectedId;
        const colour = LEVEL_COLOR[doc.level] || '#9ca3af';
        if (!part.box?.length) {
          return selected ? (
            <div key={`${doc.id}-${index}`} style={{ position: 'absolute', inset: 0, border: `3px dashed ${colour}`, pointerEvents: 'none' }}>
              <span style={{ background: colour, color: '#111', fontSize: 11, padding: '1px 6px', fontWeight: 700 }}>
                Whole page — {doc.label}
              </span>
            </div>
          ) : null;
        }
        return (
          <div
            key={`${doc.id}-${index}`}
            onPointerDown={(e) => startDrag(e, 'move', doc.id, index, part.box)}
            style={{
              ...boxStyle(part.box),
              border: `${selected ? 3 : 2}px solid ${colour}`,
              background: selected ? `${colour}22` : 'transparent',
              opacity: selected || !selectedId ? 1 : 0.45,
              cursor: selected ? 'move' : 'pointer',
              zIndex: selected ? 3 : 2,
            }}
          >
            <span style={{
              position: 'absolute', top: -1, left: -1, background: colour, color: '#111',
              fontSize: 11, padding: '1px 6px', fontWeight: 700, whiteSpace: 'nowrap', maxWidth: '100%', overflow: 'hidden',
            }}>
              {doc.label}{part.rotation ? ` ↻${part.rotation}°` : ''}
            </span>
            {selected && handles.map((h) => (
              <div key={h} onPointerDown={(e) => startDrag(e, h, doc.id, index, part.box)} style={{
                position: 'absolute', width: 14, height: 14, background: colour, border: '2px solid #111',
                [h.includes('n') ? 'top' : 'bottom']: -8, [h.includes('w') ? 'left' : 'right']: -8,
                cursor: `${h}-resize`,
              }} />
            ))}
          </div>
        );
      }))}

      {draft && <div style={{ ...boxStyle(draft.box), border: '2px dashed #E1C233', background: '#E1C23322', zIndex: 4 }} />}
    </div>
  );
};

export default PageCanvas;
