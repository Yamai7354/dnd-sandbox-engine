import React, { useState, useEffect, useCallback } from 'react';
import { MapPin, Navigation, Clock, Swords, Compass, Lock, Sparkles, RefreshCw } from 'lucide-react';

const API = '';

export default function TravelPanel() {
  const [currentLoc,  setCurrentLoc]  = useState(null);   // full location object or null
  const [adjacent,    setAdjacent]    = useState([]);
  const [traveling,   setTraveling]   = useState(false);
  const [result,      setResult]      = useState(null);
  const [selected,    setSelected]    = useState(null);    // adjacent loc picked for travel
  const [exploring,   setExploring]   = useState(false);  // generating a new adjacent location
  const [exploreKind, setExploreKind] = useState('wilderness');

  // ── data ──────────────────────────────────────────────────────────────────

  const loadLocation = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/location`);
      if (!res.ok) return;
      const { current_location, map_location_id } = await res.json();

      if (map_location_id) {
        // Fetch full location detail + all travel destinations in parallel
        const [detRes, destRes] = await Promise.all([
          fetch(`${API}/api/map/location/${map_location_id}`),
          fetch(`${API}/api/travel/destinations`),
        ]);
        if (detRes.ok) setCurrentLoc(await detRes.json());
        if (destRes.ok) setAdjacent(await destRes.json());
        return;
      }

      // Fallback: just the name string
      setCurrentLoc({ name: current_location || 'Unknown', kind: 'unknown' });
      setAdjacent([]);
    } catch { /* offline */ }
  }, []);

  useEffect(() => {
    loadLocation();
    const iv = setInterval(loadLocation, 15000);
    return () => clearInterval(iv);
  }, [loadLocation]);

  // ── travel ────────────────────────────────────────────────────────────────

  const handleTravel = async () => {
    if (!selected || traveling) return;
    setTraveling(true);
    setResult(null);
    try {
      const res = await fetch(`${API}/api/move`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          destination:      selected.name,
          destination_type: selected.kind || 'settlement',
          origin_type:      currentLoc?.kind || 'settlement',
          region_tension:   Math.round((selected.danger_level || 1) * 20),
        }),
      });
      const data = await res.json();
      setResult(data);
      // Refresh map location after travel
      await loadLocation();
      setSelected(null);
    } catch {
      setResult({ error: 'Travel failed — connection lost.' });
    } finally {
      setTraveling(false);
    }
  };

  // ── explore: generate a new adjacent location ─────────────────────────────

  const handleExplore = async () => {
    if (exploring) return;
    setExploring(true);
    setResult(null);
    try {
      // Place new location adjacent to current
      const cx = currentLoc?.x ?? 0;
      const cy = currentLoc?.y ?? 0;
      // Pick an empty adjacent grid cell
      const usedCoords = new Set(adjacent.map(a => `${a.x},${a.y}`));
      const offsets = [[1,0],[-1,0],[0,1],[0,-1],[1,1],[-1,1],[1,-1],[-1,-1]];
      let nx = cx + 1, ny = cy;
      for (const [dx, dy] of offsets) {
        if (!usedCoords.has(`${cx+dx},${cy+dy}`)) { nx = cx + dx; ny = cy + dy; break; }
      }

      const res = await fetch(`${API}/api/map/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind:               exploreKind,
          x:                  nx,
          y:                  ny,
          danger_level:       Math.min(5, (currentLoc?.danger_level || 1) + Math.floor(Math.random() * 2)),
          region_context:     currentLoc?.region || '',
          connect_to_id:      currentLoc?.id || '',
          connect_travel_days: 1 + Math.floor(Math.random() * 2),
        }),
      });
      const newLoc = await res.json();
      setResult({ explored: true, name: newLoc.name, kind: newLoc.kind });
      await loadLocation();
    } catch (e) {
      setResult({ error: 'Exploration failed.' });
    } finally {
      setExploring(false);
    }
  };

  // ── render ────────────────────────────────────────────────────────────────

  const inputBase = {
    background: 'rgba(255,255,255,0.05)',
    border: '1px solid rgba(255,255,255,0.08)',
    borderRadius: 4,
    color: 'var(--text-primary)',
    outline: 'none',
  };

  const dangerColor = (d) => ['','#22c55e','#84cc16','#f59e0b','#ef4444','#7c3aed'][Math.min(d||1,5)];

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: '0.75rem' }}>
        <Compass size={16} color="var(--accent-blue)" />
        <span style={{ fontSize: '0.875rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Travel
        </span>
        <button onClick={loadLocation} title="Refresh"
          style={{ marginLeft: 'auto', background: 'none', border: 'none', color: '#444', cursor: 'pointer', padding: 0 }}>
          <RefreshCw size={11} />
        </button>
      </div>

      {/* Current location */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10,
        padding: '6px 8px', borderRadius: 6, background: 'rgba(34,197,94,0.06)', border: '1px solid rgba(34,197,94,0.12)' }}>
        <MapPin size={11} color="#22c55e" />
        <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)' }}>Currently:</span>
        <span style={{ fontSize: '0.75rem', color: '#22c55e', fontWeight: 600 }}>
          {currentLoc?.name || 'Unknown'}
        </span>
        {currentLoc?.x !== undefined && (
          <span style={{ fontSize: '0.6rem', color: '#444', marginLeft: 'auto' }}>
            ({currentLoc.x}, {currentLoc.y})
          </span>
        )}
      </div>

      {/* Adjacent destinations */}
      {adjacent.length > 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginBottom: 8 }}>
          <div style={{ fontSize: '0.62rem', color: '#555', marginBottom: 2 }}>Known destinations:</div>
          {adjacent.map(loc => {
            const isSel   = selected?.id === loc.id;
            const locked  = !loc.accessible;
            const dCol    = dangerColor(loc.danger_level);
            return (
              <button
                key={loc.id}
                onClick={() => !locked && setSelected(isSel ? null : loc)}
                style={{
                  width: '100%', textAlign: 'left',
                  padding: '6px 8px', borderRadius: 6,
                  border: isSel ? '1px solid rgba(59,130,246,0.4)' : '1px solid rgba(255,255,255,0.06)',
                  background: isSel ? 'rgba(59,130,246,0.1)' : 'rgba(255,255,255,0.02)',
                  cursor: locked ? 'not-allowed' : 'pointer',
                  opacity: locked ? 0.5 : 1,
                  transition: '0.15s',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ fontSize: '0.75rem', fontWeight: 600, color: isSel ? 'var(--accent-blue)' : 'var(--text-primary)', flex: 1 }}>
                    {loc.name}
                  </span>
                  {locked && <Lock size={10} color="#9ca3af" />}
                  <span style={{ fontSize: '0.62rem', color: dCol }}>⚠ {loc.danger_level}/5</span>
                  <span style={{ fontSize: '0.62rem', color: '#555', display: 'flex', alignItems: 'center', gap: 2 }}>
                    <Clock size={9} /> {loc.travel_hours != null ? `${loc.travel_hours}h` : loc.distance != null ? `${loc.distance}d` : '?'}
                  </span>
                </div>
                <div style={{ fontSize: '0.62rem', color: '#555', marginTop: 2 }}>
                  {loc.kind}{loc.region ? ` · ${loc.region}` : ''}{locked && loc.access_condition ? ` · 🔒 ${loc.access_condition}` : ''}
                </div>
              </button>
            );
          })}
        </div>
      ) : (
        <div style={{ fontSize: '0.68rem', color: '#444', marginBottom: 8, textAlign: 'center', padding: '8px 0' }}>
          No known destinations — explore to discover new areas
        </div>
      )}

      {/* Travel button */}
      <button
        onClick={handleTravel}
        disabled={traveling || !selected || !selected.accessible}
        style={{
          width: '100%', padding: '6px', borderRadius: 4, border: 'none',
          background: (traveling || !selected) ? 'rgba(59,130,246,0.08)' : 'rgba(59,130,246,0.2)',
          color: (traveling || !selected) ? '#444' : 'var(--accent-blue)',
          fontSize: '0.75rem', fontWeight: 600,
          cursor: (traveling || !selected) ? 'not-allowed' : 'pointer',
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
          marginBottom: 6,
        }}
      >
        <Navigation size={12} />
        {traveling ? 'Traveling…' : selected ? `Depart to ${selected.name}` : 'Select a destination'}
      </button>

      {/* Explore divider */}
      <div style={{ borderTop: '1px solid rgba(255,255,255,0.05)', paddingTop: 8, marginTop: 2 }}>
        <div style={{ fontSize: '0.62rem', color: '#555', marginBottom: 6 }}>Explore unknown territory:</div>
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <select
            value={exploreKind}
            onChange={e => setExploreKind(e.target.value)}
            style={{ ...inputBase, flex: 1, padding: '4px 6px', fontSize: '0.68rem' }}
          >
            {['wilderness','dungeon','ruin','cave','settlement','landmark'].map(k => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <button
            onClick={handleExplore}
            disabled={exploring || !currentLoc?.id}
            style={{
              padding: '4px 10px', borderRadius: 4, border: 'none', cursor: 'pointer',
              background: exploring ? 'rgba(139,92,246,0.08)' : 'rgba(139,92,246,0.2)',
              color: exploring ? '#555' : '#c4b5fd',
              fontSize: '0.68rem', fontWeight: 600,
              display: 'flex', alignItems: 'center', gap: 4, whiteSpace: 'nowrap',
            }}
          >
            <Sparkles size={10} />
            {exploring ? 'Discovering…' : 'Discover'}
          </button>
        </div>
      </div>

      {/* Result */}
      {result && (
        <div style={{
          marginTop: 8, padding: '6px 8px', borderRadius: 4, fontSize: '0.7rem',
          background: result.error ? 'rgba(239,68,68,0.08)' : 'rgba(255,255,255,0.03)',
          border: `1px solid ${result.error ? 'rgba(239,68,68,0.2)' : 'rgba(255,255,255,0.05)'}`,
        }}>
          {result.error ? (
            <span style={{ color: 'var(--accent-red)' }}>{result.error}</span>
          ) : result.explored ? (
            <span style={{ color: '#c4b5fd' }}>
              Discovered: <strong>{result.name}</strong> ({result.kind}) — added to map
            </span>
          ) : (
            <>
              <div style={{ color: 'var(--accent-green)', fontWeight: 600, marginBottom: 3 }}>
                Arrived: {result.new_location || selected?.name}
              </div>
              <div style={{ color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 8 }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: 3 }}>
                  <Clock size={9} /> {result.travel_hours ?? '?'}h
                </span>
                {result.encounter_triggered && (
                  <span style={{ color: result.combat_started ? 'var(--accent-red)' : '#f59e0b', display: 'flex', alignItems: 'center', gap: 3 }}>
                    {result.combat_started ? <><Swords size={9} /> Combat!</> : '⚠ Encounter'}
                  </span>
                )}
              </div>
              {result.narrative && (
                <p style={{ color: '#666', marginTop: 4, lineHeight: 1.3, marginBottom: 0 }}>
                  {result.narrative.length > 100 ? result.narrative.slice(0, 100) + '…' : result.narrative}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
