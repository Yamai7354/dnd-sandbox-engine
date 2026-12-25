import React, { useState, useEffect } from 'react';
import { Users } from 'lucide-react';

const API = '';

const LABEL_COLORS = {
  Allied: '#22c55e',
  Friendly: '#86efac',
  Neutral: 'var(--text-secondary)',
  Unfriendly: '#f59e0b',
  Hostile: 'var(--accent-red)',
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
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '3px', gap: '8px' }}>
              <span style={{ fontSize: '0.72rem', color: 'var(--text-primary)' }}>{f.name}</span>
              <span style={{ fontSize: '0.65rem', color: LABEL_COLORS[f.label] || 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                {f.label} - {f.reputation}
              </span>
            </div>
            <RepBar score={f.reputation} />
          </div>
        ))}
      </div>
    </div>
  );
}
