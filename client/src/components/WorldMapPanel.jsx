import React, { useState, useEffect, useCallback } from 'react';
import { MapPin, Compass, ArrowRight, RefreshCw } from 'lucide-react';
import { apiHeaders } from '../apiHeaders';

const API = '';

export default function WorldMapPanel({ refreshKey = 0, onTraveled, starterId }) {
  const [mapState, setMapState] = useState(null);
  const [loading, setLoading] = useState(false);
  const [traveling, setTraveling] = useState(null);
  const [error, setError] = useState('');

  const loadMap = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/map`, { headers: apiHeaders() });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setMapState(await res.json());
    } catch (err) {
      setError(`Could not load discovered map (${err.message || 'offline'}).`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMap();
  }, [loadMap, refreshKey]);

  const handleTravel = async (destination) => {
    if (traveling || !mapState) return;
    setTraveling(destination);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/travel`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ destination, expected_revision: mapState.revision }),
      });
      if (!res.ok) {
        let detail = `HTTP ${res.status}`;
        try {
          const data = await res.json();
          if (data?.detail) detail = data.detail;
        } catch { /* non-JSON */ }
        throw new Error(detail);
      }
      const result = await res.json();
      await loadMap();
      if (onTraveled) onTraveled(result);
    } catch (err) {
      setError(err.message || 'Travel failed.');
    } finally {
      setTraveling(null);
    }
  };

  const locations = mapState?.locations || [];
  const routes = mapState?.routes || [];
  const reachable = mapState?.reachable_destinations || [];

  if (starterId === 'open_road') {
    const hub = locations.find(l=>l.name==='Stoneglass Harbor');
    const hubRoutes = new Set(routes.flatMap(r=>r.from.toLowerCase()==='stoneglass harbor'?[r.to.toLowerCase()]:r.to.toLowerCase()==='stoneglass harbor'?[r.from.toLowerCase()]:[]));
    const neighbors = locations.filter(l=>hubRoutes.has(l.name.toLowerCase()));
    const others = locations.filter(l=>l!==hub&&!neighbors.includes(l));
    const node = loc => <div key={loc.name} className={'harbor-map-node'+(loc.is_current?' current':'')}>
      <MapPin size={24} strokeWidth={1.5}/><strong>{loc.name}</strong><small>{loc.is_current?'You are here':loc.kind}</small>
      {!loc.is_current&&reachable.some(r=>r.toLowerCase()===loc.name.toLowerCase())&&<button type="button" disabled={Boolean(traveling)} onClick={()=>handleTravel(loc.name)}>{traveling===loc.name?'Traveling…':'Travel'} <ArrowRight size={13}/></button>}
    </div>;
    return <div className="harbor-map"><header><Compass size={30} strokeWidth={1}/><h3>Stoneglass Coast</h3><p>Travel along discovered paths.</p></header>
      {error&&<p className="scene-error">{error}</p>}{loading&&!mapState&&<p>Opening map…</p>}
      {hub&&<div className="harbor-map-top">{node(hub)}</div>}
      {neighbors.length>0&&<div className="harbor-map-neighbors">{neighbors.map(node)}</div>}
      {others.length>0&&<div className="harbor-map-other">{others.map(node)}</div>}
      {locations.find(l=>l.is_current)?.description&&<p className="harbor-map-description">{locations.find(l=>l.is_current).description}</p>}
      <button className="quiet-button" onClick={loadMap} disabled={loading}><RefreshCw size={14}/> Refresh</button></div>;
  }

  return (
    <div className="glass-panel" style={{ padding: '1rem', display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Compass size={16} color="var(--accent-blue)" />
          <span style={{ fontSize: '0.85rem', textTransform: 'uppercase', color: 'var(--text-secondary)', fontWeight: 600 }}>
            Discovered Map
          </span>
        </div>
        <button
          type="button"
          onClick={loadMap}
          disabled={loading}
          title="Refresh map"
          style={{
            padding: '4px 6px',
            borderRadius: '4px',
            border: '1px solid rgba(255,255,255,0.1)',
            background: 'rgba(255,255,255,0.04)',
            color: 'var(--text-secondary)',
            cursor: 'pointer',
          }}
        >
          <RefreshCw size={12} />
        </button>
      </div>

      {error && (
        <div style={{ fontSize: '0.75rem', padding: '6px 8px', borderRadius: '6px', background: 'rgba(239,68,68,0.12)', color: '#f87171' }}>
          {error}
        </div>
      )}

      {mapState && (
        <>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
            Current area:{' '}
            <strong style={{ color: 'var(--text-primary)' }}>
              {mapState.current_location || 'Unknown'}
            </strong>
            <span style={{ marginLeft: '8px', opacity: 0.6 }}>rev {mapState.revision}</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
              Discovered Areas ({locations.length})
            </div>
            {locations.map((loc) => {
              const isReachable = reachable.some((r) => r.toLowerCase() === loc.name.toLowerCase());
              return (
                <div
                  key={loc.name}
                  style={{
                    padding: '8px 10px',
                    borderRadius: '6px',
                    border: loc.is_current ? '1px solid rgba(52,211,153,0.45)' : '1px solid rgba(255,255,255,0.08)',
                    background: loc.is_current ? 'rgba(16,185,129,0.1)' : 'rgba(255,255,255,0.03)',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem', fontWeight: 600 }}>
                      <MapPin size={13} color={loc.is_current ? '#34d399' : 'var(--accent-blue)'} />
                      <span>{loc.name}</span>
                      {loc.is_current && (
                        <span style={{ fontSize: '0.62rem', color: '#34d399', textTransform: 'uppercase' }}>Here</span>
                      )}
                    </div>
                    {!loc.is_current && isReachable && (
                      <button
                        type="button"
                        onClick={() => handleTravel(loc.name)}
                        disabled={Boolean(traveling)}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: '4px',
                          padding: '3px 8px',
                          borderRadius: '4px',
                          border: 'none',
                          cursor: 'pointer',
                          background: 'rgba(59,130,246,0.22)',
                          color: '#60a5fa',
                          fontSize: '0.7rem',
                          fontWeight: 600,
                        }}
                      >
                        {traveling === loc.name ? 'Moving…' : 'Travel'}
                        <ArrowRight size={11} />
                      </button>
                    )}
                  </div>
                  {loc.description && (
                    <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', marginTop: '4px' }}>
                      {loc.description}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {routes.length > 0 && (
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px' }}>
              <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)', marginBottom: '4px' }}>
                Known Routes ({routes.length})
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                {routes.map((rt, idx) => (
                  <div key={idx} style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                    {rt.from} ↔ {rt.to}
                  </div>
                ))}
              </div>
            </div>
          )}

          {reachable.length === 0 && (
            <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
              No known outbound routes yet. Explore through play to discover connected paths.
            </div>
          )}
        </>
      )}
    </div>
  );
}
