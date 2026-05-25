import React, { useState, useEffect } from 'react';
import { MapPin, Navigation, Clock, Swords, Compass } from 'lucide-react';

const API = 'http://127.0.0.1:8000';

const DEST_TYPES = ['settlement', 'dungeon', 'wilderness', 'ruins', 'temple', 'forest', 'mountain'];

export default function TravelPanel() {
  const [location, setLocation] = useState('Unknown');
  const [destination, setDestination] = useState('');
  const [destType, setDestType] = useState('settlement');
  const [tension, setTension] = useState(50);
  const [traveling, setTraveling] = useState(false);
  const [result, setResult] = useState(null);
  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    const fetchLoc = async () => {
      try {
        const res = await fetch(`${API}/api/location`);
        if (res.ok) {
          const data = await res.json();
          if (data.current_location && data.current_location !== 'unknown') {
            setLocation(data.current_location);
          }
        }
      } catch { /* offline */ }
    };
    fetchLoc();
    const interval = setInterval(fetchLoc, 10000);
    return () => clearInterval(interval);
  }, []);

  const handleTravel = async () => {
    if (!destination.trim() || traveling) return;
    setTraveling(true);
    setResult(null);
    try {
      const res = await fetch(`${API}/api/move`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          destination: destination.trim(),
          destination_type: destType,
          origin_type: 'settlement',
          region_tension: Math.max(0, Math.min(100, tension)),
        }),
      });
      const data = await res.json();
      setResult(data);
      if (data.new_location) setLocation(data.new_location);
      else setLocation(destination.trim());
    } catch {
      setResult({ error: 'Travel failed — connection lost.' });
    } finally {
      setTraveling(false);
    }
  };

  const inputStyle = {
    background: 'rgba(255,255,255,0.05)',
    border: '1px solid rgba(255,255,255,0.1)',
    borderRadius: '4px',
    color: 'var(--text-primary)',
    outline: 'none',
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '0.75rem' }}>
        <Compass size={16} color="var(--accent-blue)" />
        <span style={{ fontSize: '0.875rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Travel
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '10px', fontSize: '0.72rem' }}>
        <MapPin size={11} color="var(--accent-green)" />
        <span style={{ color: 'var(--text-secondary)' }}>Currently:</span>
        <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>{location}</span>
      </div>

      <input
        type="text"
        placeholder="Destination name…"
        value={destination}
        onChange={e => setDestination(e.target.value)}
        onKeyDown={e => e.key === 'Enter' && handleTravel()}
        style={{
          ...inputStyle,
          width: '100%', boxSizing: 'border-box',
          padding: '6px 8px', fontSize: '0.75rem', marginBottom: '6px',
        }}
      />

      <div style={{ display: 'flex', gap: '6px', alignItems: 'center', marginBottom: '6px' }}>
        <select
          value={destType}
          onChange={e => setDestType(e.target.value)}
          style={{ ...inputStyle, flex: 1, padding: '4px 6px', fontSize: '0.68rem' }}
        >
          {DEST_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
        </select>
        <button
          onClick={() => setShowAdvanced(v => !v)}
          style={{ padding: '4px 8px', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.08)', background: 'none', color: '#555', fontSize: '0.62rem', cursor: 'pointer', whiteSpace: 'nowrap' }}
        >
          {showAdvanced ? 'Less' : 'Advanced'}
        </button>
      </div>
      {showAdvanced && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '8px', padding: '6px 8px', borderRadius: '4px', background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.06)' }}>
          <span style={{ fontSize: '0.65rem', color: '#555', flex: 1 }}>Region danger level (0 = safe, 100 = deadly)</span>
          <input
            type="number"
            min={0} max={100}
            value={tension}
            onChange={e => setTension(Number(e.target.value))}
            style={{ ...inputStyle, width: '48px', padding: '4px 4px', textAlign: 'center', fontSize: '0.68rem' }}
          />
        </div>
      )}

      <button
        onClick={handleTravel}
        disabled={traveling || !destination.trim()}
        style={{
          width: '100%', padding: '6px', borderRadius: '4px', border: 'none',
          background: traveling ? 'rgba(59,130,246,0.08)' : 'rgba(59,130,246,0.2)',
          color: traveling ? '#555' : 'var(--accent-blue)',
          fontSize: '0.75rem', fontWeight: 600,
          cursor: traveling || !destination.trim() ? 'not-allowed' : 'pointer',
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px',
        }}
      >
        <Navigation size={12} />
        {traveling ? 'Traveling…' : 'Depart'}
      </button>

      {result && (
        <div style={{
          marginTop: '8px', padding: '6px 8px', borderRadius: '4px', fontSize: '0.7rem',
          background: result.error ? 'rgba(239,68,68,0.08)' : 'rgba(255,255,255,0.03)',
          border: `1px solid ${result.error ? 'rgba(239,68,68,0.2)' : 'rgba(255,255,255,0.05)'}`,
        }}>
          {result.error ? (
            <span style={{ color: 'var(--accent-red)' }}>{result.error}</span>
          ) : (
            <>
              <div style={{ color: 'var(--accent-green)', fontWeight: 600, marginBottom: '3px' }}>
                Arrived: {result.new_location || destination}
              </div>
              <div style={{ color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
                  <Clock size={9} /> {result.travel_hours ?? '?'}h
                </span>
                {result.encounter_triggered && (
                  <span style={{ color: result.combat_started ? 'var(--accent-red)' : '#f59e0b', display: 'flex', alignItems: 'center', gap: '3px' }}>
                    {result.combat_started
                      ? <><Swords size={9} /> Combat!</>
                      : '⚠ Encounter'}
                  </span>
                )}
              </div>
              {result.narrative && (
                <p style={{ color: '#666', marginTop: '4px', lineHeight: '1.3', marginBottom: 0 }}>
                  {result.narrative.substring(0, 100)}…
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
