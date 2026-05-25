import React, { useEffect, useState } from 'react';
import { Map, Navigation } from 'lucide-react';

const API = 'http://127.0.0.1:8000';

export default function DynamicMap() {
  const [markers, setMarkers] = useState([]);
  const [playerLocation, setPlayerLocation] = useState('Unknown');

  useEffect(() => {
    const fetchMarkers = async () => {
      try {
        const res = await fetch(`${API}/api/map/markers`);
        if (res.ok) {
          const data = await res.json();
          setMarkers(data.markers || []);
          setPlayerLocation(data.player_location || 'Unknown');
        }
      } catch {
        // offline — keep existing markers
      }
    };

    fetchMarkers();
    const interval = setInterval(fetchMarkers, 15000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Map size={16} color="var(--accent-blue)" />
          <span style={{ fontSize: '0.875rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
            Regional Tracker
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '4px', fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
          <Navigation size={10} />
          {playerLocation}
        </div>
      </div>

      <div className="map-container" style={{ position: 'relative' }}>
        <div className="map-grid" />
        {markers.map(m => (
          <div
            key={m.id}
            className="map-marker"
            style={{
              left: `${m.x}%`,
              top: `${m.y}%`,
              background: m.color || 'var(--accent-red)',
              width: m.is_player ? '12px' : '8px',
              height: m.is_player ? '12px' : '8px',
              borderRadius: '50%',
              position: 'absolute',
              transform: 'translate(-50%, -50%)',
              boxShadow: m.is_player ? `0 0 8px ${m.color || '#fff'}` : undefined,
              cursor: 'pointer',
              zIndex: m.is_player ? 2 : 1,
            }}
            title={m.name}
          />
        ))}
        {markers.length === 0 && (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.65rem', color: '#555' }}>
            No locations discovered yet
          </div>
        )}
      </div>

      {markers.length > 0 && (
        <div style={{ marginTop: '0.5rem', display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
          {markers.filter(m => !m.is_player).slice(0, 5).map(m => (
            <span key={m.id} style={{ fontSize: '0.6rem', padding: '2px 6px', borderRadius: '10px', background: 'rgba(255,255,255,0.05)', color: 'var(--text-secondary)' }}>
              <span style={{ display: 'inline-block', width: '6px', height: '6px', borderRadius: '50%', background: m.color, marginRight: '4px', verticalAlign: 'middle' }} />
              {m.name}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
