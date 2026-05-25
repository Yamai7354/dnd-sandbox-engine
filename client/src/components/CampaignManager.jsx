import React, { useState, useEffect, useRef } from 'react';
import { Save, Upload, Download, Loader2, CheckCircle2, FolderOpen } from 'lucide-react';

const API = 'http://localhost:8000';

export default function CampaignManager() {
  const [slots, setSlots] = useState([]);
  const [slotName, setSlotName] = useState('');
  const [busy, setBusy] = useState('');
  const [message, setMessage] = useState('');
  const fileRef = useRef(null);

  const fetchSlots = async () => {
    try {
      const res = await fetch(`${API}/api/campaigns`);
      if (res.ok) setSlots(await res.json());
    } catch { /* offline */ }
  };

  useEffect(() => { fetchSlots(); }, []);

  const flash = (msg) => { setMessage(msg); setTimeout(() => setMessage(''), 3000); };

  const saveSlot = async () => {
    if (!slotName.trim()) return;
    setBusy('save');
    try {
      const res = await fetch(`${API}/api/campaign/save_slot`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ slot_name: slotName.trim() }),
      });
      const data = await res.json();
      flash(`Saved: ${data.saved}`);
      setSlotName('');
      fetchSlots();
    } finally { setBusy(''); }
  };

  const loadSlot = async (name) => {
    setBusy(`load_${name}`);
    try {
      const res = await fetch(`${API}/api/campaign/load_slot/${encodeURIComponent(name)}`, { method: 'POST' });
      const data = await res.json();
      flash(data.status === 'loaded' ? `Loaded: ${data.character}` : data.error);
    } finally { setBusy(''); }
  };

  const exportCampaign = async () => {
    setBusy('export');
    try {
      const res = await fetch(`${API}/api/campaign/export`);
      const data = await res.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `campaign_${data.character_name || 'export'}_${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      flash('Exported!');
    } finally { setBusy(''); }
  };

  const importCampaign = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy('import');
    try {
      const text = await file.text();
      const bundle = JSON.parse(text);
      const res = await fetch(`${API}/api/campaign/import`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bundle }),
      });
      const data = await res.json();
      flash(data.status === 'restored' ? `Restored: ${data.character}` : data.error);
    } catch { flash('Invalid file'); } finally { setBusy(''); e.target.value = ''; }
  };

  const inputStyle = {
    flex: 1, padding: '5px 8px', borderRadius: '4px',
    border: '1px solid rgba(255,255,255,0.1)', background: 'rgba(255,255,255,0.05)',
    color: 'var(--text-primary)', fontSize: '0.75rem', outline: 'none',
  };

  const btnSm = (color = 'rgba(255,255,255,0.05)') => ({
    display: 'flex', alignItems: 'center', gap: '4px', padding: '5px 10px',
    borderRadius: '4px', border: '1px solid rgba(255,255,255,0.1)',
    background: color, color: 'var(--text-secondary)',
    cursor: 'pointer', fontSize: '0.7rem', whiteSpace: 'nowrap',
  });

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '0.75rem' }}>
        <FolderOpen size={16} color="var(--accent-blue)" />
        <span style={{ fontSize: '0.875rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Save / Load Game
        </span>
      </div>

      {/* Save new slot */}
      <div style={{ display: 'flex', gap: '6px', marginBottom: '0.75rem' }}>
        <input
          style={inputStyle}
          value={slotName}
          onChange={e => setSlotName(e.target.value)}
          placeholder="Save name (e.g. Before the dungeon)…"
          onKeyDown={e => e.key === 'Enter' && saveSlot()}
        />
        <button onClick={saveSlot} disabled={!!busy || !slotName.trim()} style={{ ...btnSm('rgba(139,92,246,0.15)'), color: 'var(--accent-purple)' }}>
          {busy === 'save' ? <Loader2 size={10} className="animate-spin" /> : <Save size={10} />}
          Save
        </button>
      </div>

      {/* Export / Import */}
      <div style={{ display: 'flex', gap: '6px', marginBottom: '0.75rem' }}>
        <button onClick={exportCampaign} disabled={!!busy} style={btnSm()}>
          {busy === 'export' ? <Loader2 size={10} className="animate-spin" /> : <Download size={10} />}
          Export
        </button>
        <button onClick={() => fileRef.current?.click()} disabled={!!busy} style={btnSm()}>
          {busy === 'import' ? <Loader2 size={10} className="animate-spin" /> : <Upload size={10} />}
          Import
        </button>
        <input ref={fileRef} type="file" accept=".json" onChange={importCampaign} style={{ display: 'none' }} />
      </div>

      {/* Saved slots list */}
      {slots.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <div style={{ fontSize: '0.6rem', color: '#555', textTransform: 'uppercase', marginBottom: '2px' }}>Saved Slots</div>
          {slots.map(s => (
            <div key={s.name} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '4px 6px', borderRadius: '4px', background: 'rgba(255,255,255,0.03)' }}>
              <div>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-primary)' }}>{s.name}</div>
                <div style={{ fontSize: '0.6rem', color: '#555' }}>{s.character_name} · {s.saved_at?.slice(0, 16).replace('T', ' ')}</div>
              </div>
              <button onClick={() => loadSlot(s.name)} disabled={!!busy} style={{ ...btnSm('rgba(59,130,246,0.1)'), color: 'var(--accent-blue)', border: '1px solid rgba(59,130,246,0.2)' }}>
                {busy === `load_${s.name}` ? <Loader2 size={10} className="animate-spin" /> : null}
                Load
              </button>
            </div>
          ))}
        </div>
      )}

      {message && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginTop: '6px', fontSize: '0.7rem', color: '#22c55e' }}>
          <CheckCircle2 size={12} />
          {message}
        </div>
      )}
    </div>
  );
}
