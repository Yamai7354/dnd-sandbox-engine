import React, { useState } from 'react';
import { Globe, Sparkles, Loader2, CheckCircle2 } from 'lucide-react';

const API = 'http://localhost:8000';

const TONES = ['heroic', 'dark', 'political', 'arcane', 'survival'];

export default function WorldBuilder({ onClose }) {
  const [step, setStep] = useState(0);
  const [form, setForm] = useState({
    world_name: '',
    tone: 'heroic',
    starting_region: '',
    faction_count: 2,
  });
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [seedLoading, setSeedLoading] = useState(false);
  const [seedResult, setSeedResult] = useState(null);

  const set = (key, val) => setForm(f => ({ ...f, [key]: val }));

  const initialize = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API}/api/world/initialize`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });
      setResult(await res.json());
      setStep(2);
    } finally {
      setLoading(false);
    }
  };

  const seedVault = async () => {
    setSeedLoading(true);
    try {
      const res = await fetch(`${API}/api/world/seed_from_vault`, { method: 'POST' });
      setSeedResult(await res.json());
    } finally {
      setSeedLoading(false);
    }
  };

  const inputStyle = {
    width: '100%', padding: '6px 8px', borderRadius: '4px',
    border: '1px solid rgba(255,255,255,0.1)', background: 'rgba(255,255,255,0.05)',
    color: 'var(--text-primary)', fontSize: '0.8rem', outline: 'none', boxSizing: 'border-box',
  };

  const btnStyle = (active) => ({
    padding: '4px 10px', borderRadius: '4px', border: `1px solid ${active ? 'rgba(139,92,246,0.5)' : 'rgba(255,255,255,0.1)'}`,
    background: active ? 'rgba(139,92,246,0.2)' : 'rgba(255,255,255,0.03)',
    color: active ? 'var(--accent-purple)' : 'var(--text-secondary)',
    cursor: 'pointer', fontSize: '0.72rem',
  });

  return (
    <div className="glass-panel" style={{ padding: '1.25rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '1rem' }}>
        <Globe size={18} color="var(--accent-blue)" />
        <span style={{ fontWeight: 700, fontSize: '0.9rem', textTransform: 'uppercase', color: 'var(--text-primary)' }}>
          World Builder
        </span>
      </div>

      {step < 2 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          <div>
            <label style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', display: 'block', marginBottom: '4px' }}>World Name</label>
            <input style={inputStyle} value={form.world_name} onChange={e => set('world_name', e.target.value)} placeholder="e.g. The Shattered Reach" />
          </div>

          <div>
            <label style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', display: 'block', marginBottom: '4px' }}>Tone</label>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {TONES.map(t => (
                <button key={t} style={btnStyle(form.tone === t)} onClick={() => set('tone', t)}>
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', display: 'block', marginBottom: '4px' }}>Starting Region</label>
            <input style={inputStyle} value={form.starting_region} onChange={e => set('starting_region', e.target.value)} placeholder="e.g. Ironhaven" />
          </div>

          <div>
            <label style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', display: 'block', marginBottom: '4px' }}>Starting Factions: {form.faction_count}</label>
            <input type="range" min="1" max="4" value={form.faction_count} onChange={e => set('faction_count', +e.target.value)}
              style={{ width: '100%', accentColor: 'var(--accent-purple)' }} />
          </div>

          <button
            onClick={initialize}
            disabled={loading || !form.world_name || !form.starting_region}
            style={{
              display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px',
              padding: '8px', borderRadius: '6px', border: 'none', cursor: 'pointer',
              background: 'rgba(139,92,246,0.2)', color: 'var(--accent-purple)',
              fontSize: '0.8rem', fontWeight: 600, marginTop: '0.25rem',
            }}
          >
            {loading ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
            {loading ? 'Generating World…' : 'Initialize World'}
          </button>

          <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '0.75rem' }}>
            <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', marginBottom: '6px' }}>Already have a world set up? Load it in:</div>
            <button
              onClick={seedVault}
              disabled={seedLoading}
              style={{ display: 'flex', alignItems: 'center', gap: '4px', padding: '6px 10px', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.1)', background: 'rgba(255,255,255,0.03)', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '0.72rem' }}
            >
              {seedLoading ? <Loader2 size={10} className="animate-spin" /> : null}
              Load Existing World
            </button>
            {seedResult && (
              <div style={{ fontSize: '0.65rem', color: '#22c55e', marginTop: '6px' }}>
                Seeded {seedResult.seeded} entities from vault.
              </div>
            )}
          </div>
        </div>
      )}

      {step === 2 && result && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: '#22c55e', fontSize: '0.8rem', fontWeight: 600 }}>
            <CheckCircle2 size={16} />
            World created!
          </div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-primary)' }}>
            <strong>{result.world_name}</strong> · {result.tone} tone
          </div>
          {result.location && (
            <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
              Starting region: {result.location.name}
            </div>
          )}
          <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
            Factions: {result.factions.map(f => f.name).filter(Boolean).join(', ') || 'None generated'}
          </div>
          <button onClick={() => setStep(0)} style={{ alignSelf: 'flex-start', padding: '4px 8px', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.1)', background: 'none', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '0.7rem', marginTop: '0.25rem' }}>
            Build Another
          </button>
        </div>
      )}
    </div>
  );
}
