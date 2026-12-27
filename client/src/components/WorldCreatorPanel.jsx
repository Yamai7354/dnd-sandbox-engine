import React, { useState } from 'react';
import { Sparkles, CheckCircle2, AlertTriangle } from 'lucide-react';
import { apiHeaders } from '../apiHeaders';

const API = '';

export default function WorldCreatorPanel({ onWorldCreated, onBusyChange }) {
  const [concept, setConcept] = useState('');
  const [style, setStyle] = useState('');
  const [seed, setSeed] = useState('2026');
  const [profile, setProfile] = useState('standard');
  const [busy, setBusy] = useState(false);
  const [stages, setStages] = useState([]);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState('');

  const handleGenerate = async () => {
    if (!concept.trim() || busy) return;
    setBusy(true);
    onBusyChange?.(true);
    setError('');
    setSummary(null);
    setStages([]);
    try {
      const parsedSeed = parseInt(seed, 10) || 2026;
      const res = await fetch(`${API}/api/v2/genesis/run`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({
          concept: concept.trim(),
          style: style.trim(),
          seed: parsedSeed,
          profile,
          compile: true,
          activate: true,
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setStages(data.completed_stages || []);
      setSummary(data.summary || null);
      if (onWorldCreated) onWorldCreated(data);
    } catch (err) {
      setError(err.message || 'World generation failed. Existing campaign was left untouched.');
    } finally {
      setBusy(false);
      onBusyChange?.(false);
    }
  };

  const inputStyle = {
    padding: '6px 8px',
    borderRadius: '4px',
    background: 'rgba(255,255,255,0.05)',
    border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)',
    fontSize: '0.76rem',
    outline: 'none',
    width: '100%',
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem', display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        <Sparkles size={16} color="var(--accent-purple)" />
        <span style={{ fontSize: '0.85rem', textTransform: 'uppercase', color: 'var(--text-secondary)', fontWeight: 600 }}>
          World Genesis
        </span>
      </div>

      <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
        Create a new compiled sandbox world without overwriting existing campaigns on failure.
      </div>

      <input
        style={inputStyle}
        placeholder="World concept (e.g. Orbital salvage station running low on air)"
        value={concept}
        onChange={(e) => setConcept(e.target.value)}
      />
      <div style={{ display: 'flex', gap: '6px' }}>
        <input
          style={inputStyle}
          placeholder="Tone/style (optional)"
          value={style}
          onChange={(e) => setStyle(e.target.value)}
        />
        <input
          style={{ ...inputStyle, width: '90px' }}
          type="number"
          value={seed}
          onChange={(e) => setSeed(e.target.value)}
          title="Deterministic seed"
        />
        <select style={{ ...inputStyle, width: '110px' }} value={profile} onChange={(e) => setProfile(e.target.value)}>
          <option value="compact">Compact</option>
          <option value="standard">Standard</option>
          <option value="expansive">Expansive</option>
        </select>
      </div>

      <button
        type="button"
        onClick={handleGenerate}
        disabled={busy || !concept.trim()}
        style={{
          padding: '6px 10px',
          borderRadius: '6px',
          border: '1px solid rgba(139,92,246,0.45)',
          background: 'rgba(139,92,246,0.2)',
          color: 'var(--text-primary)',
          fontSize: '0.76rem',
          fontWeight: 600,
          cursor: 'pointer',
        }}
      >
        {busy ? 'Compiling world…' : 'Generate & Enter World'}
      </button>

      {error && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', padding: '6px 8px', borderRadius: '6px', background: 'rgba(239,68,68,0.12)', color: '#f87171' }}>
          <AlertTriangle size={13} />
          <span>{error}</span>
        </div>
      )}

      {stages.length > 0 && (
        <div style={{ fontSize: '0.68rem', color: 'var(--text-secondary)' }}>
          Stages completed: {stages.join(' → ')}
        </div>
      )}

      {summary && (
        <div style={{ padding: '8px 10px', borderRadius: '6px', background: 'rgba(16,185,129,0.08)', border: '1px solid rgba(52,211,153,0.35)', fontSize: '0.74rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: '#34d399', fontWeight: 600 }}>
            <CheckCircle2 size={14} />
            <span>{summary.name} ({summary.genre})</span>
          </div>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '4px' }}>
            Start: {summary.starting_location} · Locations: {summary.counts?.locations} · Factions: {summary.counts?.factions} · Actors: {summary.counts?.actors}
          </div>
        </div>
      )}
    </div>
  );
}
