import React from 'react';
import GlassCard from '../components/ui/GlassCard';
import { useGameState } from '../hooks/useGameState';

const Dashboard = () => {
  const { state } = useGameState();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem' }}>
      <div>
        <h1>Campaign Overview</h1>
        <p className="text-muted">Currently tracking the active world state.</p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '1.5rem' }}>
        <GlassCard title="Active Location">
          <h2 className="text-blue">{state?.currentLocation || "Unknown Wilderness"}</h2>
          <p style={{ marginTop: '0.5rem', color: 'var(--text-muted)' }}>The party is currently exploring this sector.</p>
        </GlassCard>

        <GlassCard title="Recent Logs">
          <ul style={{ listStyle: 'none', padding: 0, margin: 0, color: 'var(--text-muted)' }}>
            <li style={{ padding: '0.5rem 0', borderBottom: '1px solid var(--glass-border)' }}>[DM] The goblins attack!</li>
            <li style={{ padding: '0.5rem 0', borderBottom: '1px solid var(--glass-border)' }}>[System] Elara took 4 slashing damage.</li>
            <li style={{ padding: '0.5rem 0' }}>[Thorin] "I will crush them!"</li>
          </ul>
        </GlassCard>

        <GlassCard title="Quick Actions">
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button className="glass-panel hover-lift" style={{ border: 'none', padding: '0.5rem 1rem', color: '#fff', cursor: 'pointer' }}>Roll Initiative</button>
            <button className="glass-panel hover-lift" style={{ border: 'none', padding: '0.5rem 1rem', color: '#fff', cursor: 'pointer' }}>Generate NPC</button>
          </div>
        </GlassCard>
      </div>
    </div>
  );
};

export default Dashboard;
