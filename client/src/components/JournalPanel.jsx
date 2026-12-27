import React, { useState, useEffect, useCallback } from 'react';
import { BookOpen, Users, ScrollText, Plus } from 'lucide-react';
import { apiHeaders } from '../apiHeaders';

const API = '';

export default function JournalPanel({ refreshKey = 0 }) {
  const [journal, setJournal] = useState(null);
  const [noteTitle, setNoteTitle] = useState('');
  const [noteDetail, setNoteDetail] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const loadJournal = useCallback(async () => {
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/journal`, { headers: apiHeaders() });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setJournal(await res.json());
    } catch (err) {
      setError(`Could not load journal (${err.message || 'offline'}).`);
    }
  }, []);

  useEffect(() => {
    loadJournal();
  }, [loadJournal, refreshKey]);

  const handleAddNote = async () => {
    if (!noteTitle.trim() || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/journal`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({
          category: 'note',
          title: noteTitle.trim(),
          detail: noteDetail.trim(),
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setNoteTitle('');
      setNoteDetail('');
      await loadJournal();
    } catch (err) {
      setError(err.message || 'Could not save note.');
    } finally {
      setBusy(false);
    }
  };

  const quests = journal?.quests || [];
  const factions = journal?.factions || [];
  const entries = journal?.entries || [];
  const consequences = journal?.consequences || [];
  const facts = journal?.facts || [];

  const inputStyle = {
    padding: '5px 8px',
    borderRadius: '4px',
    background: 'rgba(255,255,255,0.05)',
    border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)',
    fontSize: '0.74rem',
    outline: 'none',
    width: '100%',
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem', display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        <BookOpen size={16} color="#fbbf24" />
        <span style={{ fontSize: '0.85rem', textTransform: 'uppercase', color: 'var(--text-secondary)', fontWeight: 600 }}>
          Journal & Standings
        </span>
      </div>

      {error && (
        <div style={{ fontSize: '0.72rem', padding: '6px 8px', borderRadius: '6px', background: 'rgba(239,68,68,0.12)', color: '#f87171' }}>
          {error}
        </div>
      )}

      <div>
        <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '5px' }}>
          <ScrollText size={11} /> Known Objectives ({quests.length})
        </div>
        {quests.length === 0 ? (
          <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>No known quests yet.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            {quests.map((q, idx) => (
              <div key={idx} style={{ padding: '6px 8px', borderRadius: '4px', background: 'rgba(255,255,255,0.03)', fontSize: '0.74rem' }}>
                <strong>{q.title}</strong>
                <span style={{ marginLeft: '6px', fontSize: '0.62rem', color: 'var(--text-secondary)' }}>({q.status})</span>
                {q.summary && <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '2px' }}>{q.summary}</div>}
              </div>
            ))}
          </div>
        )}
      </div>

      <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px' }}>
        <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)', marginBottom: '4px', display: 'flex', alignItems: 'center', gap: '5px' }}>
          <Users size={11} /> Known Standings ({factions.length})
        </div>
        {factions.length === 0 ? (
          <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>No faction standings discovered yet.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            {factions.map((f, idx) => (
              <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.74rem', padding: '4px 8px', borderRadius: '4px', background: 'rgba(255,255,255,0.03)' }}>
                <span>{f.name}</span>
                <span style={{ color: f.standing >= 2 ? '#34d399' : f.standing <= -2 ? '#f87171' : 'var(--text-secondary)' }}>
                  {f.attitude} ({f.standing >= 0 ? `+${f.standing}` : f.standing})
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {consequences.length > 0 && (
        <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px' }}>
          <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)', marginBottom: '4px' }}>
            Recent Consequences ({consequences.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            {consequences.slice(0, 6).map((c, idx) => (
              <div key={c.id || idx} style={{ fontSize: '0.72rem', padding: '4px 8px', borderRadius: '4px', background: 'rgba(255,255,255,0.03)' }}>
                <strong>{c.title}</strong>
                {c.detail && <div style={{ fontSize: '0.68rem', color: 'var(--text-secondary)' }}>{c.detail}</div>}
              </div>
            ))}
          </div>
        </div>
      )}

      {facts.length > 0 && (
        <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px' }}>
          <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)', marginBottom: '4px' }}>
            Discovered Leads ({facts.length})
          </div>
          {facts.map((f, idx) => (
            <div key={idx} style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
              • {f.label || f.key}
            </div>
          ))}
        </div>
      )}

      <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Add Journal Note
        </div>
        <input style={inputStyle} placeholder="Title" value={noteTitle} onChange={(e) => setNoteTitle(e.target.value)} />
        <input style={inputStyle} placeholder="Details (optional)" value={noteDetail} onChange={(e) => setNoteDetail(e.target.value)} />
        <button
          type="button"
          onClick={handleAddNote}
          disabled={busy || !noteTitle.trim()}
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '5px',
            padding: '5px 8px',
            borderRadius: '4px',
            border: '1px solid rgba(251,191,36,0.35)',
            background: 'rgba(251,191,36,0.12)',
            color: '#fbbf24',
            fontSize: '0.72rem',
            fontWeight: 600,
            cursor: 'pointer',
          }}
        >
          <Plus size={12} /> Save Note
        </button>
      </div>

      {entries.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', maxHeight: '180px', overflowY: 'auto' }}>
          {[...entries].reverse().map((e) => (
            <div key={e.entry_id} style={{ fontSize: '0.72rem', padding: '5px 8px', borderRadius: '4px', background: 'rgba(255,255,255,0.025)' }}>
              <strong>{e.title}</strong>
              <span style={{ marginLeft: '6px', fontSize: '0.6rem', color: 'var(--text-secondary)' }}>[{e.category}]</span>
              {e.detail && <div style={{ fontSize: '0.68rem', color: 'var(--text-secondary)' }}>{e.detail}</div>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
