import React, { useState, useEffect } from 'react';
import { BookOpen, GitBranch, ChevronDown } from 'lucide-react';

export default function JournalPanel() {
  const [entries, setEntries] = useState([]);
  const [decisions, setDecisions] = useState([]);
  const [activeTab, setActiveTab] = useState('journal'); // journal | decisions
  const [expanded, setExpanded] = useState(true);

  useEffect(() => {
    const fetchJournal = async () => {
      try {
        const [jRes, dRes] = await Promise.all([
          fetch('http://127.0.0.1:8000/api/journal?limit=15'),
          fetch('http://127.0.0.1:8000/api/journal/decisions?limit=10'),
        ]);
        if (jRes.ok) setEntries(await jRes.json());
        if (dRes.ok) setDecisions(await dRes.json());
      } catch (err) {
        console.error('Journal fetch failed', err);
      }
    };
    fetchJournal();
    const interval = setInterval(fetchJournal, 8000);
    return () => clearInterval(interval);
  }, []);

  const categoryIcon = (cat) => {
    switch (cat) {
      case 'quest': return '📜';
      case 'decision': return '⚖️';
      case 'discovery': return '🔍';
      case 'event': return '⚡';
      default: return '📝';
    }
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      <div
        style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer' }}
        onClick={() => setExpanded(!expanded)}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <BookOpen size={16} color="var(--accent-purple)" />
          <span style={{ fontSize: '0.875rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
            Journal
          </span>
        </div>
        <ChevronDown size={14} style={{ transform: expanded ? 'rotate(180deg)' : 'rotate(0)', transition: '0.2s' }} />
      </div>

      {expanded && (
        <div style={{ marginTop: '12px' }}>
          {/* Tab Switcher */}
          <div style={{ display: 'flex', gap: '4px', marginBottom: '10px' }}>
            <button
              onClick={(e) => { e.stopPropagation(); setActiveTab('journal'); }}
              style={{
                flex: 1, padding: '6px', borderRadius: '6px', border: 'none', cursor: 'pointer',
                fontSize: '0.75rem', fontWeight: 600,
                background: activeTab === 'journal' ? 'rgba(139,92,246,0.2)' : 'rgba(255,255,255,0.05)',
                color: activeTab === 'journal' ? 'var(--accent-purple)' : 'var(--text-secondary)',
              }}
            >
              <BookOpen size={12} style={{ verticalAlign: 'middle', marginRight: '4px' }} />
              Log
            </button>
            <button
              onClick={(e) => { e.stopPropagation(); setActiveTab('decisions'); }}
              style={{
                flex: 1, padding: '6px', borderRadius: '6px', border: 'none', cursor: 'pointer',
                fontSize: '0.75rem', fontWeight: 600,
                background: activeTab === 'decisions' ? 'rgba(59,130,246,0.2)' : 'rgba(255,255,255,0.05)',
                color: activeTab === 'decisions' ? 'var(--accent-blue)' : 'var(--text-secondary)',
              }}
            >
              <GitBranch size={12} style={{ verticalAlign: 'middle', marginRight: '4px' }} />
              Decisions
            </button>
          </div>

          {/* Journal Tab */}
          {activeTab === 'journal' && (
            <div style={{ maxHeight: '200px', overflowY: 'auto' }}>
              {entries.length === 0 && (
                <div style={{ fontSize: '0.8rem', color: '#444', textAlign: 'center', padding: '16px' }}>
                  No entries yet. Your story awaits.
                </div>
              )}
              {entries.map((e, i) => (
                <div key={e.id || i} style={{
                  padding: '8px 0', borderBottom: '1px solid rgba(255,255,255,0.05)',
                  fontSize: '0.8rem',
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '2px' }}>
                    <span>
                      <span style={{ marginRight: '4px' }}>{categoryIcon(e.category)}</span>
                      <span style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{e.title}</span>
                    </span>
                    <span style={{ fontSize: '0.65rem', color: '#555' }}>
                      {e.timestamp ? new Date(e.timestamp).toLocaleTimeString() : ''}
                    </span>
                  </div>
                  <div style={{ color: 'var(--text-secondary)', fontSize: '0.75rem', paddingLeft: '20px' }}>
                    {e.content}
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Decisions Tab */}
          {activeTab === 'decisions' && (
            <div style={{ maxHeight: '200px', overflowY: 'auto' }}>
              {decisions.length === 0 && (
                <div style={{ fontSize: '0.8rem', color: '#444', textAlign: 'center', padding: '16px' }}>
                  No major decisions recorded yet.
                </div>
              )}
              {decisions.map((d, i) => (
                <div key={d.id || i} style={{
                  padding: '8px', marginBottom: '6px',
                  background: 'rgba(59,130,246,0.08)', borderRadius: '8px',
                  border: '1px solid rgba(59,130,246,0.15)',
                }}>
                  <div style={{ fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                    ⚖️ {d.situation}
                  </div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--accent-green)' }}>
                    → {d.choice_made}
                  </div>
                  {d.alternatives && d.alternatives.length > 0 && (
                    <div style={{ fontSize: '0.65rem', color: '#555', marginTop: '2px' }}>
                      Alt: {d.alternatives.join(', ')}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
