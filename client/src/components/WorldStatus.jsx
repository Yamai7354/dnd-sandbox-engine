import React, { useEffect, useState } from 'react';
import { Globe, AlertTriangle, Shield, Hexagon, FastForward } from 'lucide-react';

export default function WorldStatus() {
  const [worldData, setWorldData] = useState({
    globalTension: 65,
    activeThreats: 2,
    activeQuests: 3,
    status: 'Running'
  });
  const [days, setDays] = useState(1);
  const [advancing, setAdvancing] = useState(false);
  const [tick, setTick] = useState(null);

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await fetch('http://127.0.0.1:8000/api/dm/world_view');
        if (res.ok) {
          const data = await res.json();
          // Assuming data mapping, fallback to defaults if incomplete
          setWorldData({
            globalTension: data.global_tension ?? (data.tensions?.["High Tension Zones"]?.length > 0 ? 85 : 45),
            activeThreats: (data.tensions?.["High Tension Zones"] || []).length,
            activeQuests: (data.active_quests || []).length,
            status: 'Synced'
          });
        }
      } catch (err) {
        setWorldData(prev => ({ ...prev, status: 'Simulated Data (Offline API)' }));
      }
    };
    
    // Poll every 10 seconds
    fetchStatus();
    const interval = setInterval(fetchStatus, 10000);
    return () => clearInterval(interval);
  }, []);

  const advanceTime = async () => {
    if (advancing) return;
    setAdvancing(true);
    try {
      const res = await fetch('http://127.0.0.1:8000/api/time/advance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ days: Math.max(1, days) }),
      });
      if (res.ok) {
        const data = await res.json();
        setTick(data.new_tick);
      }
    } catch { /* offline */ }
    finally { setAdvancing(false); }
  };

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
      </div>

      <div className="glass-panel status-card">
        <div className="status-header">
          <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <AlertTriangle size={16} /> Active Threats
          </span>
        </div>
        <div className="status-value" style={{ color: worldData.activeThreats > 0 ? '#f59e0b' : 'inherit' }}>
          {worldData.activeThreats}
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

      <div className="glass-panel status-card" style={{ flexGrow: 1 }}>
        <div className="status-header">
          <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Shield size={16} /> Live Feed
          </span>
        </div>
        <div className="status-list">
          <div className="status-item">
            <span style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>Network</span>
            <span style={{ fontSize: '0.875rem', color: worldData.status.includes('Offline') ? 'var(--accent-red)' : 'var(--accent-green)' }}>
              {worldData.status}
            </span>
          </div>
          <div className="status-item">
            <span style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>Status</span>
            <span style={{ fontSize: '0.875rem', color: 'var(--accent-green)' }}>Session Active</span>
          </div>
          {tick !== null && (
            <div className="status-item">
              <span style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>World Tick</span>
              <span style={{ fontSize: '0.8rem', color: 'var(--accent-purple)' }}>{tick}</span>
            </div>
          )}
        </div>
        {/* Time advance controls */}
        <div style={{ marginTop: '10px', borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px', display: 'flex', alignItems: 'center', gap: '6px' }}>
          <FastForward size={11} color="var(--accent-purple)" />
          <span style={{ fontSize: '0.65rem', color: '#555', whiteSpace: 'nowrap' }}>Advance</span>
          <input
            type="number"
            min={1} max={30}
            value={days}
            onChange={e => setDays(Number(e.target.value))}
            style={{
              width: '40px', padding: '3px 4px', textAlign: 'center',
              background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)',
              borderRadius: '4px', color: 'var(--text-primary)', fontSize: '0.68rem', outline: 'none',
            }}
          />
          <span style={{ fontSize: '0.65rem', color: '#555' }}>day{days !== 1 ? 's' : ''}</span>
          <button
            onClick={advanceTime}
            disabled={advancing}
            style={{
              marginLeft: 'auto', padding: '3px 10px', borderRadius: '4px', border: 'none',
              background: advancing ? 'rgba(139,92,246,0.05)' : 'rgba(139,92,246,0.15)',
              color: advancing ? '#555' : 'var(--accent-purple)',
              fontSize: '0.68rem', cursor: advancing ? 'not-allowed' : 'pointer', fontWeight: 600,
            }}
          >
            {advancing ? '…' : 'Go'}
          </button>
        </div>
      </div>
    </div>
  );
}
