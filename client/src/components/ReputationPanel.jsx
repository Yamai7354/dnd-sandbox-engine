import React, { useState, useEffect } from 'react';
import { Users, Plus, Minus } from 'lucide-react';

const API = 'http://localhost:8000';

const LABEL_COLORS = {
  Allied:     '#22c55e',
  Friendly:   '#86efac',
  Neutral:    'var(--text-secondary)',
  Unfriendly: '#f59e0b',
  Hostile:    'var(--accent-red)',
};

function RepBar({ score }) {
  const pct = Math.max(0, Math.min(100, score));
  const color = score >= 80 ? '#22c55e' : score >= 60 ? '#86efac' : score >= 40 ? '#888' : score >= 20 ? '#f59e0b' : '#ef4444';
  return (
    <div style={{ background: 'rgba(255,255,255,0.06)', borderRadius: '3px', height: '4px', width: '100%' }}>
      <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: '3px', transition: 'width 0.4s' }} />
    </div>
  );
}

export default function ReputationPanel() {
  const [factions, setFactions] = useState([]);
  const [busy, setBusy] = useState({});

  const fetchRep = async () => {
    try {
      const res = await fetch(`${API}/api/reputation`);
      if (res.ok) setFactions(await res.json());
    } catch { /* offline */ }
  };

  useEffect(() => {
    fetchRep();
    const interval = setInterval(fetchRep, 15000);
    return () => clearInterval(interval);
  }, []);

  const adjustRep = async (factionId, delta) => {
    setBusy(prev => ({ ...prev, [factionId]: true }));
    try {
      await fetch(`${API}/api/reputation/update`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ faction_id: factionId, delta, reason: 'Manual adjustment' }),
      });
      await fetchRep();
    } catch { /* offline */ }
    finally { setBusy(prev => ({ ...prev, [factionId]: false })); }
  };

  if (factions.length === 0) return null;

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '0.75rem' }}>
        <Users size={16} color="var(--accent-purple)" />
        <span style={{ fontSize: '0.875rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Faction Standing
        </span>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
        {factions.map(f => (
          <div key={f.id}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '3px' }}>
              <span style={{ fontSize: '0.72rem', color: 'var(--text-primary)' }}>{f.name}</span>
              <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                <span style={{ fontSize: '0.65rem', color: LABEL_COLORS[f.label] || 'var(--text-secondary)' }}>
                  {f.label} · {f.reputation}
                </span>
                <button
                  onClick={() => adjustRep(f.id, -5)}
                  disabled={busy[f.id]}
                  title="Worsen this faction's opinion of you"
                  style={{ padding: '1px 4px', borderRadius: '3px', border: 'none', cursor: 'pointer', background: 'rgba(239,68,68,0.15)', color: '#ef4444', lineHeight: 1 }}
                >
                  <Minus size={9} />
                </button>
                <button
                  onClick={() => adjustRep(f.id, 5)}
                  disabled={busy[f.id]}
                  title="Improve this faction's opinion of you"
                  style={{ padding: '1px 4px', borderRadius: '3px', border: 'none', cursor: 'pointer', background: 'rgba(34,197,94,0.15)', color: '#22c55e', lineHeight: 1 }}
                >
                  <Plus size={9} />
                </button>
              </div>
            </div>
            <RepBar score={f.reputation} />
          </div>
        ))}
      </div>
    </div>
  );
}
