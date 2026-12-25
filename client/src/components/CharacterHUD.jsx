import React, { useState, useEffect, useCallback } from 'react';
import { Heart, Shield, Star, TrendingUp, Moon, Coffee } from 'lucide-react';

const API = '';

const XP_THRESHOLDS = [0, 0, 300, 900, 2700, 6500, 14000, 23000, 34000, 48000, 64000,
  85000, 100000, 120000, 140000, 165000, 195000, 225000, 265000, 305000, 355000];

function StatPill({ label, value, color = 'var(--text-secondary)' }) {
  return (
    <div style={{ textAlign: 'center', padding: '4px 6px', borderRadius: '4px', background: 'rgba(255,255,255,0.03)', minWidth: '44px' }}>
      <div style={{ fontSize: '0.75rem', fontWeight: 700, color }}>{value >= 0 ? `+${value}` : value}</div>
      <div style={{ fontSize: '0.55rem', color: '#555', textTransform: 'uppercase' }}>{label}</div>
    </div>
  );
}

function Bar({ value, max, color, label }) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.6rem', color: 'var(--text-secondary)', marginBottom: '2px' }}>
        <span>{label}</span>
        <span style={{ color }}>{value}/{max}</span>
      </div>
      <div style={{ height: '5px', background: 'rgba(255,255,255,0.06)', borderRadius: '3px' }}>
        <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: '3px', transition: 'width 0.4s' }} />
      </div>
    </div>
  );
}

export default function CharacterHUD() {
  const [character, setCharacter] = useState(null);
  const [restBusy, setRestBusy] = useState(null); // 'short' | 'long' | null
  const [restMsg, setRestMsg] = useState('');
  const [savedAt, setSavedAt] = useState(null);

  const fetchChar = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/character`);
      if (res.ok) {
        const data = await res.json();
        setCharacter(data.character);
        setSavedAt(new Date());
      }
    } catch { /* offline */ }
  }, []);

  useEffect(() => {
    fetchChar();
    const interval = setInterval(fetchChar, 8000);
    return () => clearInterval(interval);
  }, [fetchChar]);

  const doRest = async (type) => {
    setRestBusy(type);
    setRestMsg('');
    try {
      const res = await fetch(`${API}/api/rest/${type}`, { method: 'POST' });
      const data = await res.json();
      if (data.error) {
        setRestMsg(`⚠ ${data.error}`);
      } else {
        const healed = data.hp_restored > 0 ? `+${data.hp_restored} HP` : 'HP full';
        const slots = data.slots_restored || data.spell_slots_restored;
        setRestMsg(slots ? `${healed} · ${slots} slot${slots !== 1 ? 's' : ''} back` : healed);
        await fetchChar();
      }
    } catch {
      setRestMsg('⚠ Rest failed — server unreachable');
    } finally {
      setRestBusy(null);
      setTimeout(() => setRestMsg(''), 4000);
    }
  };

  if (!character) return null;

  const level = character.level || 1;
  const xp = character.xp || 0;
  const xpNext = XP_THRESHOLDS[Math.min(level + 1, 20)] || 355000;
  const xpPrev = XP_THRESHOLDS[Math.min(level, 20)] || 0;
  const xpPct = xpNext > xpPrev ? ((xp - xpPrev) / (xpNext - xpPrev)) * 100 : 100;

  const mods = character.stat_modifiers || {};
  const hpColor = character.hp / character.max_hp > 0.5 ? '#22c55e'
    : character.hp / character.max_hp > 0.25 ? '#f59e0b' : '#ef4444';

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      {/* Header row */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.75rem' }}>
        <div>
          <div style={{ fontSize: '0.95rem', fontWeight: 700, color: 'var(--text-primary)' }}>{character.name}</div>
          <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', marginTop: '1px' }}>
            {character.alignment} {character.race} {character.character_class}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          {savedAt && (
            <span title={`Synced ${savedAt.toLocaleTimeString()}`} style={{ fontSize: '0.55rem', color: '#22c55e', opacity: 0.6 }}>● saved</span>
          )}
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', padding: '3px 8px', borderRadius: '10px', background: 'rgba(139,92,246,0.12)', border: '1px solid rgba(139,92,246,0.3)' }}>
            <Star size={10} color="var(--accent-purple)" />
            <span style={{ fontSize: '0.7rem', fontWeight: 700, color: 'var(--accent-purple)' }}>Lv {level}</span>
          </div>
        </div>
      </div>

      {/* HP + AC bars */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginBottom: '0.75rem' }}>
        <Bar value={character.hp} max={character.max_hp} color={hpColor} label="HP" />
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
          <Shield size={10} />
          <span>AC {character.ac}</span>
        </div>
      </div>

      {/* XP bar */}
      <div style={{ marginBottom: '0.75rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.6rem', color: 'var(--text-secondary)', marginBottom: '2px' }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}><TrendingUp size={9} /> XP</span>
          <span>{xp} / {xpNext}</span>
        </div>
        <div style={{ height: '4px', background: 'rgba(255,255,255,0.06)', borderRadius: '3px' }}>
          <div style={{ width: `${Math.min(100, xpPct)}%`, height: '100%', background: 'var(--accent-purple)', borderRadius: '3px', transition: 'width 0.4s' }} />
        </div>
      </div>

      {/* Rest buttons */}
      <div style={{ display: 'flex', gap: '6px', alignItems: 'center', marginBottom: '0.5rem' }}>
        {[
          { type: 'short', label: 'Short Rest', Icon: Coffee, color: '#f59e0b', bg: 'rgba(245,158,11,0.1)' },
          { type: 'long',  label: 'Long Rest',  Icon: Moon,   color: 'var(--accent-blue)', bg: 'rgba(59,130,246,0.1)' },
        ].map(({ type, label, Icon, color, bg }) => (
          <button
            key={type}
            onClick={() => doRest(type)}
            disabled={!!restBusy}
            style={{
              flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '4px',
              padding: '5px 6px', borderRadius: '5px', border: `1px solid ${color}33`,
              cursor: restBusy ? 'not-allowed' : 'pointer',
              background: restBusy === type ? color + '22' : bg,
              color, fontSize: '0.65rem', fontWeight: 600, transition: 'all 0.15s',
              opacity: restBusy && restBusy !== type ? 0.5 : 1,
            }}
          >
            <Icon size={10} />
            {restBusy === type ? 'Resting…' : label}
          </button>
        ))}
      </div>
      {restMsg && (
        <div style={{ fontSize: '0.62rem', color: '#22c55e', marginBottom: '0.5rem', textAlign: 'center' }}>
          ✓ {restMsg}
        </div>
      )}

      {/* Stat modifiers */}
      {Object.keys(mods).length > 0 && (
        <div>
          <div style={{ fontSize: '0.55rem', color: '#555', textTransform: 'uppercase', marginBottom: '4px' }}>Ability Bonuses</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
            {Object.entries(mods).map(([stat, val]) => (
              <StatPill
                key={stat}
                label={stat.slice(0, 3).toUpperCase()}
                value={val}
                color={val > 0 ? '#22c55e' : val < 0 ? '#ef4444' : 'var(--text-secondary)'}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
