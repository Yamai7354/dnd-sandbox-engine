import React, { useState, useEffect } from 'react';
import { GitMerge, CheckCircle2, Circle } from 'lucide-react';

const API = '';

export default function StoryTracker() {
  const [arcs, setArcs] = useState([]);

  const fetchArcs = async () => {
    try {
      const response = await fetch(`${API}/api/story/active`);
      const data = await response.json();
      setArcs(data);
    } catch {
      // offline - keep existing
    }
  };

  useEffect(() => {
    fetchArcs();
    const interval = setInterval(fetchArcs, 10000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="glass-panel" style={{ padding: '1rem', marginBottom: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '1rem' }}>
        <GitMerge size={18} color="var(--accent-purple)" />
        <span style={{ fontSize: '0.875rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Active Story Arcs
        </span>
      </div>

      {arcs.length === 0 ? (
        <div style={{ fontSize: '0.75rem', color: '#555', textAlign: 'center', padding: '1rem' }}>
          No active narrative threads detected.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          {arcs.map(arc => {
            const currentAct = arc.acts?.[String(arc.act)] || {};
            return (
              <div key={arc.id} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)', paddingBottom: '1rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', gap: '8px' }}>
                  <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)' }}>{arc.name}</div>
                  <div style={{ fontSize: '0.65rem', padding: '2px 8px', borderRadius: '12px', background: 'rgba(139,92,246,0.1)', color: 'var(--accent-purple)', border: '1px solid rgba(139,92,246,0.3)' }}>
                    {arc.theme}
                  </div>
                </div>

                <div style={{ position: 'relative', display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%', padding: '0 10px' }}>
                  <div style={{ position: 'absolute', top: '50%', left: '10px', right: '10px', height: '2px', background: 'rgba(255,255,255,0.1)', zIndex: 0 }} />
                  <div style={{ position: 'absolute', top: '50%', left: '10px', width: `${(arc.act - 1) * 50}%`, height: '2px', background: 'var(--accent-purple)', transition: 'width 0.4s ease-out', zIndex: 0 }} />
                  {[1, 2, 3].map(step => (
                    <div key={step} style={{ zIndex: 1, background: 'var(--bg-panel)', padding: '2px' }}>
                      {arc.act > step ? (
                        <CheckCircle2 size={16} color="var(--accent-green)" />
                      ) : arc.act === step ? (
                        <div style={{ width: '16px', height: '16px', borderRadius: '50%', background: 'var(--accent-purple)', border: '4px solid var(--bg-panel)', boxShadow: '0 0 8px var(--accent-purple)' }} />
                      ) : (
                        <Circle size={14} color="#333" />
                      )}
                    </div>
                  ))}
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.6rem', color: 'var(--text-secondary)', marginTop: '6px', padding: '0 4px' }}>
                  <span>ACT I</span><span>ACT II</span><span>ACT III</span>
                </div>

                <div style={{ marginTop: '0.75rem', padding: '0.5rem', borderRadius: '4px', background: 'rgba(255,255,255,0.02)', fontSize: '0.7rem' }}>
                  <div style={{ fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '2px' }}>
                    Current: {currentAct.title || 'Unknown Stage'}
                  </div>
                  <p style={{ color: '#666', lineHeight: '1.3' }}>
                    {currentAct.description
                      ? currentAct.description.length > 100
                        ? currentAct.description.substring(0, 100) + '...'
                        : currentAct.description
                      : ''}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
