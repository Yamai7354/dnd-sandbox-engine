import React, { useState, useEffect } from 'react';
import { ScrollText, CheckCircle2, Loader2 } from 'lucide-react';

const API = '';

const PRIORITY_LABEL = { 1: 'Common', 2: 'Notable', 3: 'Urgent' };
const PRIORITY_COLOR = {
  1: 'var(--text-secondary)',
  2: '#f59e0b',
  3: 'var(--accent-red)',
};

function QuestCard({ quest, onComplete, completing }) {
  const priority = quest.priority || 1;
  const who = Array.isArray(quest.who_involved)
    ? quest.who_involved.join(', ')
    : quest.who_involved || '';

  return (
    <div style={{
      padding: '0.75rem', borderRadius: '6px',
      background: 'rgba(255,255,255,0.03)',
      border: '1px solid rgba(255,255,255,0.07)',
      display: 'flex', flexDirection: 'column', gap: '5px',
    }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '8px' }}>
        <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--text-primary)', lineHeight: 1.3 }}>
          {quest.name}
        </div>
        <span style={{
          flexShrink: 0, fontSize: '0.58rem', fontWeight: 600, padding: '1px 6px',
          borderRadius: '8px', color: PRIORITY_COLOR[priority],
          border: `1px solid ${PRIORITY_COLOR[priority]}55`,
          background: `${PRIORITY_COLOR[priority]}11`,
        }}>
          {PRIORITY_LABEL[priority] || 'Common'}
        </span>
      </div>

      {who && (
        <div style={{ fontSize: '0.62rem', color: 'var(--accent-purple)', opacity: 0.8 }}>
          {who}
        </div>
      )}

      {quest.what_needed && (
        <div style={{ fontSize: '0.7rem', color: 'var(--text-primary)', lineHeight: 1.4 }}>
          {quest.what_needed}
        </div>
      )}

      {quest.why_matters && (
        <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', fontStyle: 'italic', lineHeight: 1.4 }}>
          {quest.why_matters}
        </div>
      )}

      <button
        onClick={() => onComplete(quest.id)}
        disabled={completing}
        style={{
          alignSelf: 'flex-end', marginTop: '2px',
          display: 'flex', alignItems: 'center', gap: '4px',
          padding: '4px 10px', borderRadius: '4px', border: 'none',
          cursor: completing ? 'not-allowed' : 'pointer',
          background: 'rgba(34,197,94,0.1)',
          color: '#22c55e', fontSize: '0.65rem', fontWeight: 600,
          opacity: completing ? 0.5 : 1,
        }}
      >
        {completing
          ? <><Loader2 size={10} className="animate-spin" /> Completing...</>
          : <><CheckCircle2 size={10} /> Mark Complete</>}
      </button>
    </div>
  );
}

export default function QuestPanel() {
  const [quests, setQuests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [completing, setCompleting] = useState(null);

  const fetchQuests = async () => {
    try {
      const res = await fetch(`${API}/api/quests`);
      if (res.ok) setQuests(await res.json());
    } catch {}
    setLoading(false);
  };

  useEffect(() => {
    fetchQuests();
    const interval = setInterval(fetchQuests, 15000);
    return () => clearInterval(interval);
  }, []);

  const handleComplete = async (questId) => {
    setCompleting(questId);
    try {
      const res = await fetch(`${API}/api/quests/${questId}/complete`, { method: 'POST' });
      const data = await res.json();
      if (!data.error) await fetchQuests();
    } catch (err) {
      console.error('Quest complete failed', err);
    }
    setCompleting(null);
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.75rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <ScrollText size={14} color="var(--accent-purple)" />
          <span style={{ fontSize: '0.8rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--text-secondary)' }}>
            Quests
          </span>
          {quests.length > 0 && (
            <span style={{ fontSize: '0.62rem', padding: '1px 6px', borderRadius: '8px', background: 'rgba(139,92,246,0.15)', color: 'var(--accent-purple)' }}>
              {quests.length}
            </span>
          )}
        </div>
      </div>

      {loading ? (
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
          <Loader2 size={12} className="animate-spin" /> Loading quests...
        </div>
      ) : quests.length === 0 ? (
        <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
          <div style={{ marginBottom: '4px' }}>No active quests.</div>
          <div style={{ fontSize: '0.62rem', opacity: 0.7 }}>
            Quests emerge from DM choices and world events as tension rises.
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          {quests.map(q => (
            <QuestCard
              key={q.id}
              quest={q}
              onComplete={handleComplete}
              completing={completing === q.id}
            />
          ))}
        </div>
      )}
    </div>
  );
}
