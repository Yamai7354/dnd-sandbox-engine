import React, { useEffect, useState } from 'react';
import { Globe, Hexagon } from 'lucide-react';

export default function WorldStatus() {
  const [worldData, setWorldData] = useState({
    globalTension: 65,
    activeQuests: 3,
    status: 'Running',
  });

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await fetch('/api/dm/world_view');
        if (res.ok) {
          const data = await res.json();
          setWorldData({
            globalTension: data.global_tension ?? (data.tensions?.["High Tension Zones"]?.length > 0 ? 85 : 45),
            activeQuests: (data.active_quests || []).length,
            status: 'Synced',
          });
        }
      } catch (err) {
        setWorldData(prev => ({ ...prev, status: 'Offline' }));
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 10000);
    return () => clearInterval(interval);
  }, []);

  const getTensionTag = (val) => {
    if (val > 75) return 'high';
    if (val > 40) return 'medium';
    return 'low';
  };

  return (
    <div className="status-grid">
      <div className="glass-panel status-card">
        <div className="status-header">
          <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Globe size={16} /> Global Tension
          </span>
          <span className={`tag ${getTensionTag(worldData.globalTension)}`}>
            {worldData.globalTension > 75 ? 'Critical' : worldData.globalTension > 40 ? 'Elevated' : 'Stable'}
          </span>
        </div>
        <div className="status-value">{worldData.globalTension}%</div>
        <div style={{ marginTop: '0.4rem', fontSize: '0.65rem', color: worldData.status === 'Offline' ? 'var(--accent-red)' : 'var(--text-secondary)' }}>
          {worldData.status}
        </div>
      </div>

      <div className="glass-panel status-card">
        <div className="status-header">
          <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Hexagon size={16} /> Open Quests
          </span>
        </div>
        <div className="status-value" style={{ color: 'var(--accent-purple)' }}>
          {worldData.activeQuests} Hooks
        </div>
      </div>
    </div>
  );
}
