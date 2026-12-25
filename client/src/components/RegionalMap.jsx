import React, { useState, useEffect, useRef, useCallback } from 'react';
import { MapPin, Swords, Skull, RefreshCw, Plus, Lock, X } from 'lucide-react';

const API = '';
const CELL  = 110;   // pixels per world-unit
const R_LOC = 20;    // location circle radius

// ── colour helpers ────────────────────────────────────────────────────────────

const KIND_COLOR = {
  settlement: '#60a5fa',
  dungeon:    '#f87171',
  wilderness: '#4ade80',
  ruin:       '#9ca3af',
  cave:       '#c084fc',
  landmark:   '#fbbf24',
};

const DANGER_COLOR = ['', '#22c55e', '#84cc16', '#f59e0b', '#ef4444', '#7c3aed'];

const kind_letter = { settlement: 'S', dungeon: 'D', wilderness: 'W', ruin: 'R', cave: 'C', landmark: 'L' };

// world (x,y) → SVG pixel
const toSVG = (wx, wy) => ({ px: wx * CELL, py: wy * CELL });


// ── DungeonMap sub-component ─────────────────────────────────────────────────

const ROOM_COLOR = {
  entrance:  '#3b82f6',
  corridor:  '#6b7280',
  chamber:   '#8b5cf6',
  trap:      '#ef4444',
  treasure:  '#f59e0b',
  shrine:    '#10b981',
  boss:      '#dc2626',
};
const ROOM_SZ = 70;
const ROOM_GAP = 10;

function DungeonMap({ dungeon, onClose }) {
  const [data, setData]     = useState(null);
  const [selected, setSelected] = useState(null);
  const [clearing, setClearing] = useState(false);

  useEffect(() => {
    fetch(`${API}/api/map/dungeon/${dungeon.id}`)
      .then(r => r.json())
      .then(setData)
      .catch(console.error);
  }, [dungeon.id]);

  const clearRoom = async (room) => {
    if (clearing) return;
    setClearing(true);
    await fetch(`${API}/api/map/room/${room.id}/clear`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ looted: room.has_treasure }),
    });
    setData(prev => ({
      ...prev,
      rooms: prev.rooms.map(r => r.id === room.id ? { ...r, cleared: true, looted: room.has_treasure } : r),
    }));
    setSelected(r => r?.id === room.id ? { ...r, cleared: true } : r);
    setClearing(false);
  };

  if (!data) return (
    <div style={{ padding: '2rem', textAlign: 'center', color: '#666' }}>Loading dungeon…</div>
  );

  const rooms = data.rooms || [];
  const conns = data.connections || [];

  // Bounds for SVG viewBox
  const xs = rooms.map(r => r.x);
  const ys = rooms.map(r => r.y);
  const minX = Math.min(...xs, 0), maxX = Math.max(...xs, 0);
  const minY = Math.min(...ys, 0), maxY = Math.max(...ys, 0);
  const pad  = 50;
  const svgW = (maxX - minX + 1) * (ROOM_SZ + ROOM_GAP) + pad * 2;
  const svgH = (maxY - minY + 1) * (ROOM_SZ + ROOM_GAP) + pad * 2;

  const roomPx = (r) => ({
    x: pad + (r.x - minX) * (ROOM_SZ + ROOM_GAP),
    y: pad + (r.y - minY) * (ROOM_SZ + ROOM_GAP),
  });
  const roomById = Object.fromEntries(rooms.map(r => [r.id, r]));

  // Deduplicate connections (bidirectional)
  const seen = new Set();
  const dedupConns = conns.filter(c => {
    const key = [c.from_id, c.to_id].sort().join('|');
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });

  return (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.85)', zIndex: 200, display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <div style={{ padding: '12px 16px', borderBottom: '1px solid rgba(255,255,255,0.08)', display: 'flex', alignItems: 'center', gap: '10px', flexShrink: 0 }}>
        <Skull size={16} color="#f87171" />
        <span style={{ fontWeight: 700, color: '#f87171', fontSize: '0.9rem' }}>{dungeon.name}</span>
        <span style={{ fontSize: '0.7rem', color: '#666', marginLeft: 4 }}>Dungeon Map</span>
        <button onClick={onClose} style={{ marginLeft: 'auto', background: 'none', border: 'none', color: '#666', cursor: 'pointer' }}>
          <X size={16} />
        </button>
      </div>

      <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
        {/* SVG */}
        <div style={{ flex: 1, overflow: 'auto', padding: '8px' }}>
          <svg width={svgW} height={svgH} style={{ display: 'block', minWidth: svgW }}>
            {/* Connection lines */}
            {dedupConns.map((c, i) => {
              const a = roomById[c.from_id], b = roomById[c.to_id];
              if (!a || !b) return null;
              const ap = roomPx(a), bp = roomPx(b);
              return (
                <line key={i}
                  x1={ap.x + ROOM_SZ / 2} y1={ap.y + ROOM_SZ / 2}
                  x2={bp.x + ROOM_SZ / 2} y2={bp.y + ROOM_SZ / 2}
                  stroke="rgba(255,255,255,0.15)" strokeWidth={3}
                />
              );
            })}
            {/* Rooms */}
            {rooms.map(room => {
              const { x, y } = roomPx(room);
              const col   = ROOM_COLOR[room.room_type] || '#6b7280';
              const alpha = room.cleared ? 0.35 : 1;
              const isSel = selected?.id === room.id;
              return (
                <g key={room.id} onClick={() => setSelected(room)} style={{ cursor: 'pointer' }}>
                  <rect x={x} y={y} width={ROOM_SZ} height={ROOM_SZ} rx={6}
                    fill={`${col}${room.cleared ? '30' : '18'}`}
                    stroke={isSel ? '#fff' : col}
                    strokeWidth={isSel ? 2.5 : 1.5}
                    opacity={alpha}
                  />
                  {/* Room type label */}
                  <text x={x + ROOM_SZ / 2} y={y + ROOM_SZ / 2 - 4}
                    textAnchor="middle" fontSize={9} fill={col} opacity={alpha} fontWeight={600}
                  >
                    {room.room_type.toUpperCase()}
                  </text>
                  {/* Status icons */}
                  {room.has_treasure && !room.looted && (
                    <text x={x + ROOM_SZ - 8} y={y + 12} fontSize={10} textAnchor="middle">💰</text>
                  )}
                  {room.has_trap && (
                    <text x={x + 8} y={y + 12} fontSize={10} textAnchor="middle">⚠️</text>
                  )}
                  {room.cleared && (
                    <text x={x + ROOM_SZ / 2} y={y + ROOM_SZ - 6}
                      textAnchor="middle" fontSize={8} fill="#4ade80">cleared</text>
                  )}
                </g>
              );
            })}
          </svg>
        </div>

        {/* Room detail panel */}
        {selected && (
          <div style={{ width: 240, borderLeft: '1px solid rgba(255,255,255,0.08)', padding: '14px', overflowY: 'auto', flexShrink: 0 }}>
            <div style={{ fontWeight: 700, color: ROOM_COLOR[selected.room_type], fontSize: '0.85rem', marginBottom: 6, textTransform: 'capitalize' }}>
              {selected.room_type}
            </div>
            <div style={{ fontSize: '0.65rem', color: '#555', marginBottom: 8 }}>
              Floor {selected.floor} • Grid ({selected.x}, {selected.y})
            </div>
            {selected.description && (
              <p style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', lineHeight: 1.4, marginBottom: 10 }}>
                {selected.description}
              </p>
            )}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginBottom: 10 }}>
              {selected.has_treasure && <span style={{ fontSize: '0.65rem', color: '#f59e0b' }}>💰 Contains treasure {selected.looted ? '(looted)' : ''}</span>}
              {selected.has_trap     && <span style={{ fontSize: '0.65rem', color: '#ef4444' }}>⚠️ Trap present</span>}
              {selected.locked       && <span style={{ fontSize: '0.65rem', color: '#9ca3af' }}>🔒 Locked</span>}
            </div>
            {!selected.cleared && (
              <button
                onClick={() => clearRoom(selected)}
                disabled={clearing}
                style={{
                  width: '100%', padding: '6px', borderRadius: 4, border: 'none', cursor: 'pointer',
                  background: 'rgba(239,68,68,0.15)', color: '#f87171', fontSize: '0.72rem', fontWeight: 600,
                }}
              >
                {clearing ? 'Clearing…' : 'Clear Room'}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Legend */}
      <div style={{ padding: '8px 16px', borderTop: '1px solid rgba(255,255,255,0.06)', display: 'flex', gap: 12, flexWrap: 'wrap', flexShrink: 0 }}>
        {Object.entries(ROOM_COLOR).map(([type, col]) => (
          <span key={type} style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: '0.62rem', color: col }}>
            <span style={{ width: 8, height: 8, borderRadius: 2, background: col, display: 'inline-block' }} />
            {type}
          </span>
        ))}
      </div>
    </div>
  );
}


// ── Location detail card ──────────────────────────────────────────────────────

function LocationDetail({ loc, threats, adjacent, currentId, onEnterDungeon, onClose }) {
  const danger = loc.danger_level || 1;
  const dColor = DANGER_COLOR[Math.min(danger, 5)] || '#9ca3af';

  return (
    <div style={{
      position: 'absolute', bottom: 8, left: 8, right: 8,
      background: 'rgba(15,15,20,0.96)', border: '1px solid rgba(255,255,255,0.1)',
      borderRadius: 10, padding: '12px 14px', zIndex: 10,
    }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8, marginBottom: 6 }}>
        <div style={{ flex: 1 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontWeight: 700, fontSize: '0.9rem', color: KIND_COLOR[loc.kind] || '#fff' }}>
              {loc.name}
            </span>
            {loc.id === currentId && (
              <span style={{ fontSize: '0.6rem', background: 'rgba(34,197,94,0.15)', color: '#22c55e', padding: '1px 5px', borderRadius: 3 }}>HERE</span>
            )}
            {!loc.accessible && (
              <Lock size={11} color="#9ca3af" />
            )}
          </div>
          <div style={{ fontSize: '0.65rem', color: '#666', marginTop: 2 }}>
            {loc.kind} • ({loc.x}, {loc.y}) •&nbsp;
            <span style={{ color: dColor }}>danger {danger}/5</span>
            {loc.region ? ` • ${loc.region}` : ''}
          </div>
        </div>
        <button onClick={onClose} style={{ background: 'none', border: 'none', color: '#444', cursor: 'pointer' }}>
          <X size={14} />
        </button>
      </div>

      {loc.description && (
        <p style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', lineHeight: 1.4, marginBottom: 8 }}>
          {loc.description}
        </p>
      )}

      {loc.atmosphere && (
        <p style={{ fontSize: '0.68rem', color: '#888', fontStyle: 'italic', lineHeight: 1.35, marginBottom: 8 }}>
          {loc.atmosphere}
        </p>
      )}

      {/* Threats */}
      {threats?.length > 0 && (
        <div style={{ marginBottom: 8 }}>
          {threats.map(t => (
            <span key={t.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 3, fontSize: '0.62rem',
              background: 'rgba(239,68,68,0.1)', color: '#f87171', padding: '2px 6px', borderRadius: 3, marginRight: 4 }}>
              <Swords size={9} /> {t.name}
            </span>
          ))}
        </div>
      )}

      {/* Access condition */}
      {!loc.accessible && loc.access_condition && (
        <div style={{ fontSize: '0.65rem', color: '#9ca3af', marginBottom: 8 }}>
          🔒 {loc.access_condition}
        </div>
      )}

      {/* Adjacent */}
      {adjacent?.length > 0 && (
        <div style={{ fontSize: '0.62rem', color: '#555', marginBottom: 8 }}>
          Connects to: {adjacent.map(a => `${a.name} (${a.travel_days}d)`).join(', ')}
        </div>
      )}

      {/* Enter dungeon button */}
      {loc.kind === 'dungeon' && (
        <button
          onClick={() => onEnterDungeon(loc)}
          style={{
            width: '100%', padding: '6px', borderRadius: 4, border: 'none', cursor: 'pointer',
            background: 'rgba(239,68,68,0.15)', color: '#f87171', fontSize: '0.75rem', fontWeight: 600,
          }}
        >
          <Skull size={11} style={{ display: 'inline', marginRight: 5 }} />
          Enter Dungeon
        </button>
      )}
    </div>
  );
}


// ── Main RegionalMap component ────────────────────────────────────────────────

export default function RegionalMap() {
  const [mapData,      setMapData]      = useState({ locations: [], connections: [] });
  const [currentId,    setCurrentId]    = useState(null);
  const [selected,     setSelected]     = useState(null);
  const [detailData,   setDetailData]   = useState(null);
  const [dungeon,      setDungeon]      = useState(null);
  const [loading,      setLoading]      = useState(true);
  const [generating,   setGenerating]   = useState(false);
  const [showGenForm,  setShowGenForm]  = useState(false);
  const [genForm,      setGenForm]      = useState({ kind: 'wilderness', x: 1, y: 0, danger_level: 2, genre: '' });

  // Pan/zoom state
  const [transform,    setTransform]    = useState({ x: 0, y: 0, scale: 1 });
  const dragging  = useRef(false);
  const dragStart = useRef({ mx: 0, my: 0, tx: 0, ty: 0 });
  const svgRef    = useRef(null);

  // ── data fetching ─────────────────────────────────────────────────────────

  const loadMap = useCallback(async () => {
    try {
      const [mapRes, locRes] = await Promise.all([
        fetch(`${API}/api/map`),
        fetch(`${API}/api/location`),
      ]);
      const md = await mapRes.json();
      const ld = await locRes.json();
      setMapData(md);
      setCurrentId(ld.map_location_id || null);
    } catch (e) {
      console.error('Map load failed', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadMap(); }, [loadMap]);

  const loadDetail = async (locId) => {
    try {
      const res = await fetch(`${API}/api/map/location/${locId}`);
      setDetailData(await res.json());
    } catch { setDetailData(null); }
  };

  const handleLocClick = (loc) => {
    setSelected(loc);
    loadDetail(loc.id);
  };

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      const res = await fetch(`${API}/api/map/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...genForm, discovered: true }),
      });
      const newLoc = await res.json();
      setMapData(prev => ({ ...prev, locations: [...prev.locations, newLoc] }));
      setShowGenForm(false);
    } catch (e) {
      console.error('Generate failed', e);
    } finally {
      setGenerating(false);
    }
  };

  // ── pan/zoom handlers ─────────────────────────────────────────────────────

  const onMouseDown = (e) => {
    if (e.button !== 0) return;
    dragging.current  = true;
    dragStart.current = { mx: e.clientX, my: e.clientY, tx: transform.x, ty: transform.y };
  };

  const onMouseMove = (e) => {
    if (!dragging.current) return;
    setTransform(t => ({
      ...t,
      x: dragStart.current.tx + (e.clientX - dragStart.current.mx),
      y: dragStart.current.ty + (e.clientY - dragStart.current.my),
    }));
  };

  const onMouseUp = () => { dragging.current = false; };

  const onWheel = (e) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.1 : 0.9;
    setTransform(t => ({ ...t, scale: Math.min(2.5, Math.max(0.3, t.scale * factor)) }));
  };

  // SVG bounds
  const locs  = mapData.locations || [];
  const conns = mapData.connections || [];
  const allX  = locs.map(l => l.x * CELL);
  const allY  = locs.map(l => l.y * CELL);
  const pad   = 80;
  const minX  = Math.min(...allX, -pad);
  const minY  = Math.min(...allY, -pad);
  const maxX  = Math.max(...allX, pad);
  const maxY  = Math.max(...allY, pad);
  const svgW  = maxX - minX + pad * 2;
  const svgH  = maxY - minY + pad * 2;
  const offX  = -minX + pad;
  const offY  = -minY + pad;

  const locById = Object.fromEntries(locs.map(l => [l.id, l]));

  // Deduplicate bidirectional connections
  const seen = new Set();
  const dedupConns = conns.filter(c => {
    const key = [c.from_id, c.to_id].sort().join('|');
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });

  return (
    <div className="glass-panel" style={{ padding: 0, overflow: 'hidden', position: 'relative', minHeight: 320 }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '10px 14px',
        borderBottom: '1px solid rgba(255,255,255,0.05)', flexShrink: 0 }}>
        <MapPin size={14} color="var(--accent-blue)" />
        <span style={{ fontSize: '0.8rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Regional Map
        </span>
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 6 }}>
          <button onClick={() => setShowGenForm(v => !v)} title="Generate new location"
            style={{ background: 'none', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 4, color: '#666', padding: '3px 7px', cursor: 'pointer', fontSize: '0.65rem', display: 'flex', alignItems: 'center', gap: 4 }}>
            <Plus size={10} /> New
          </button>
          <button onClick={loadMap} title="Refresh"
            style={{ background: 'none', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 4, color: '#444', padding: '3px 6px', cursor: 'pointer' }}>
            <RefreshCw size={10} />
          </button>
        </div>
      </div>

      {/* Generate form */}
      {showGenForm && (
        <div style={{ padding: '10px 14px', borderBottom: '1px solid rgba(255,255,255,0.05)',
          background: 'rgba(139,92,246,0.05)', display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'flex-end' }}>
          {[
            { label: 'Kind', key: 'kind', type: 'select', options: ['wilderness','settlement','dungeon','ruin','cave','landmark'] },
            { label: 'X', key: 'x', type: 'number' },
            { label: 'Y', key: 'y', type: 'number' },
            { label: 'Danger', key: 'danger_level', type: 'number' },
          ].map(({ label, key, type, options }) => (
            <div key={key}>
              <label style={{ fontSize: '0.6rem', color: '#555', display: 'block', marginBottom: 2 }}>{label}</label>
              {type === 'select' ? (
                <select value={genForm[key]} onChange={e => setGenForm(f => ({ ...f, [key]: e.target.value }))}
                  style={{ background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 3, color: '#ccc', fontSize: '0.68rem', padding: '3px 4px' }}>
                  {options.map(o => <option key={o}>{o}</option>)}
                </select>
              ) : (
                <input type="number" value={genForm[key]}
                  onChange={e => setGenForm(f => ({ ...f, [key]: Number(e.target.value) }))}
                  style={{ width: 46, background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 3, color: '#ccc', fontSize: '0.68rem', padding: '3px 4px' }}
                />
              )}
            </div>
          ))}
          <button onClick={handleGenerate} disabled={generating}
            style={{ padding: '4px 10px', borderRadius: 4, border: 'none', cursor: 'pointer',
              background: generating ? 'rgba(139,92,246,0.1)' : 'rgba(139,92,246,0.25)', color: '#c4b5fd', fontSize: '0.68rem', fontWeight: 600 }}>
            {generating ? 'Generating…' : 'Generate'}
          </button>
        </div>
      )}

      {/* Map canvas */}
      <div
        style={{ height: 340, overflow: 'hidden', cursor: dragging.current ? 'grabbing' : 'grab', position: 'relative' }}
        onMouseDown={onMouseDown}
        onMouseMove={onMouseMove}
        onMouseUp={onMouseUp}
        onMouseLeave={onMouseUp}
        onWheel={onWheel}
      >
        {loading && (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#444', fontSize: '0.75rem' }}>
            Loading map…
          </div>
        )}
        {!loading && locs.length === 0 && (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', gap: 8 }}>
            <MapPin size={24} color="#333" />
            <span style={{ color: '#444', fontSize: '0.72rem' }}>No locations yet — generate one to start</span>
          </div>
        )}

        <svg
          ref={svgRef}
          width={svgW}
          height={svgH}
          style={{ display: 'block', transformOrigin: 'top left', transform: `translate(${transform.x}px, ${transform.y}px) scale(${transform.scale})` }}
        >
          {/* Connection lines */}
          {dedupConns.map((c, i) => {
            const a = locById[c.from_id], b = locById[c.to_id];
            if (!a || !b) return null;
            const ax = a.x * CELL + offX, ay = a.y * CELL + offY;
            const bx = b.x * CELL + offX, by = b.y * CELL + offY;
            const midX = (ax + bx) / 2, midY = (ay + by) / 2;
            return (
              <g key={i}>
                <line x1={ax} y1={ay} x2={bx} y2={by}
                  stroke="rgba(255,255,255,0.12)" strokeWidth={1.5} strokeDasharray="6 4" />
                <text x={midX} y={midY - 4} textAnchor="middle"
                  fontSize={9} fill="rgba(255,255,255,0.3)">
                  {c.travel_days}d
                </text>
              </g>
            );
          })}

          {/* Location nodes */}
          {locs.map(loc => {
            const cx      = loc.x * CELL + offX;
            const cy      = loc.y * CELL + offY;
            const col     = KIND_COLOR[loc.kind] || '#9ca3af';
            const dCol    = DANGER_COLOR[Math.min(loc.danger_level || 1, 5)];
            const isHere  = loc.id === currentId;
            const isSel   = selected?.id === loc.id;
            const dim     = !loc.discovered;
            const letter  = kind_letter[loc.kind] || '?';

            return (
              <g key={loc.id} onClick={() => handleLocClick(loc)} style={{ cursor: 'pointer' }}>
                {/* Danger ring */}
                <circle cx={cx} cy={cy} r={R_LOC + 5}
                  fill="none" stroke={dCol} strokeWidth={1.5}
                  opacity={dim ? 0.12 : 0.5}
                />
                {/* Main circle */}
                <circle cx={cx} cy={cy} r={R_LOC}
                  fill={`${col}${dim ? '14' : '22'}`}
                  stroke={isSel ? '#fff' : col}
                  strokeWidth={isHere ? 2.5 : isSel ? 2 : 1.5}
                  opacity={dim ? 0.25 : 1}
                />
                {/* Current location pulse ring */}
                {isHere && (
                  <circle cx={cx} cy={cy} r={R_LOC + 10}
                    fill="none" stroke="#22c55e" strokeWidth={1} opacity={0.4} />
                )}
                {/* Kind letter */}
                <text x={cx} y={cy + 4} textAnchor="middle"
                  fontSize={12} fontWeight={700}
                  fill={dim ? '#333' : col}
                >
                  {letter}
                </text>
                {/* Threat dot */}
                {!dim && (loc.active_threats > 0) && (
                  <circle cx={cx + R_LOC - 4} cy={cy - R_LOC + 4} r={5}
                    fill="#ef4444" stroke="#1a1a1a" strokeWidth={1} />
                )}
                {/* Lock icon for inaccessible */}
                {!loc.accessible && (
                  <text x={cx} y={cy - R_LOC - 4} textAnchor="middle" fontSize={10}>🔒</text>
                )}
                {/* Name label */}
                <text x={cx} y={cy + R_LOC + 14}
                  textAnchor="middle" fontSize={10}
                  fill={dim ? '#333' : 'rgba(255,255,255,0.7)'}
                  style={{ pointerEvents: 'none', userSelect: 'none' }}
                >
                  {dim ? '???' : loc.name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Legend */}
      <div style={{ padding: '6px 14px', borderTop: '1px solid rgba(255,255,255,0.05)',
        display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        {Object.entries(KIND_COLOR).map(([kind, col]) => (
          <span key={kind} style={{ display: 'flex', alignItems: 'center', gap: 3, fontSize: '0.58rem', color: col }}>
            <span style={{ width: 7, height: 7, borderRadius: '50%', background: col, display: 'inline-block' }} />
            {kind}
          </span>
        ))}
      </div>

      {/* Location detail overlay */}
      {selected && detailData && (
        <LocationDetail
          loc={detailData}
          threats={detailData.threats || []}
          adjacent={detailData.adjacent || []}
          currentId={currentId}
          onEnterDungeon={setDungeon}
          onClose={() => { setSelected(null); setDetailData(null); }}
        />
      )}

      {/* Dungeon map overlay */}
      {dungeon && (
        <DungeonMap dungeon={dungeon} onClose={() => setDungeon(null)} />
      )}
    </div>
  );
}
