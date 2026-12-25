import React, { useState, useEffect, useRef } from 'react';
import { Users, X, Send, Loader2, MessageCircle } from 'lucide-react';

const API = '';

const DISP_COLOR = {
  Friendly: '#22c55e',
  Neutral:  'var(--text-secondary)',
  Fearful:  '#f59e0b',
  Hostile:  'var(--accent-red)',
};

function NPCCard({ npc, selected, onClick }) {
  const color = DISP_COLOR[npc.disposition] || 'var(--text-secondary)';
  return (
    <button
      onClick={onClick}
      style={{
        flexShrink: 0,
        display: 'flex', flexDirection: 'column', alignItems: 'flex-start',
        gap: '2px', padding: '8px 10px', borderRadius: '6px', border: 'none',
        cursor: 'pointer', minWidth: '110px', textAlign: 'left',
        background: selected ? 'rgba(139,92,246,0.18)' : 'rgba(255,255,255,0.04)',
        outline: selected ? '1px solid rgba(139,92,246,0.5)' : '1px solid rgba(255,255,255,0.07)',
        transition: 'all 0.15s',
      }}
    >
      <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-primary)', lineHeight: 1.2 }}>
        {npc.name}
      </div>
      <div style={{ fontSize: '0.6rem', color: 'var(--text-secondary)' }}>
        {npc.race} {npc.occupation}
      </div>
      <div style={{ fontSize: '0.6rem', color, marginTop: '2px' }}>
        ● {npc.disposition || 'Neutral'}
      </div>
    </button>
  );
}

function DialogueLine({ entry }) {
  const isPlayer = entry.role === 'player';
  return (
    <div style={{
      display: 'flex',
      flexDirection: isPlayer ? 'row-reverse' : 'row',
      gap: '6px', alignItems: 'flex-start',
    }}>
      <div style={{
        maxWidth: '80%', padding: '7px 10px', borderRadius: '8px',
        fontSize: '0.72rem', lineHeight: 1.5,
        background: isPlayer ? 'rgba(139,92,246,0.18)' : 'rgba(255,255,255,0.06)',
        color: isPlayer ? 'var(--accent-purple)' : 'var(--text-primary)',
        borderBottomRightRadius: isPlayer ? '2px' : '8px',
        borderBottomLeftRadius: isPlayer ? '8px' : '2px',
      }}>
        {entry.text}
      </div>
    </div>
  );
}

export default function NPCPanel({ onClose }) {
  const [npcs, setNpcs] = useState([]);
  const [selected, setSelected] = useState(null);
  const [threads, setThreads] = useState({});   // { npc_id: [{role, text}] }
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const threadRef = useRef(null);

  useEffect(() => {
    (async () => {
      try {
        const res = await fetch(`${API}/api/npcs`);
        const data = await res.json();
        setNpcs(data);
        if (data.length > 0) {
          const first = data[0];
          setSelected(first);
          setThreads({ [first.id]: [{ role: 'npc', text: `${first.name} looks at you. "${greet(first)}"` }] });
        }
      } catch {}
      setLoading(false);
    })();
  }, []);

  useEffect(() => {
    if (threadRef.current) threadRef.current.scrollTop = threadRef.current.scrollHeight;
  }, [threads, selected]);

  const currentThread = selected ? (threads[selected.id] || []) : [];

  const send = async () => {
    if (!input.trim() || !selected || busy) return;
    const msg = input.trim();
    setInput('');

    const playerLine = { role: 'player', text: msg };
    setThreads(prev => ({
      ...prev,
      [selected.id]: [...(prev[selected.id] || []), playerLine],
    }));

    setBusy(true);
    try {
      const res = await fetch(`${API}/api/npc/talk`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ npc_id: selected.id, message: msg }),
      });
      const data = await res.json();
      if (data.response) {
        setThreads(prev => ({
          ...prev,
          [selected.id]: [...(prev[selected.id] || []), { role: 'npc', text: data.response }],
        }));
      }
    } catch {}
    setBusy(false);
  };

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
  };

  const selectNPC = (npc) => {
    setSelected(npc);
    if (!threads[npc.id]) {
      setThreads(prev => ({
        ...prev,
        [npc.id]: [{ role: 'npc', text: `${npc.name} looks at you. "${greet(npc)}"` }],
      }));
    }
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.8)', zIndex: 190,
      display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem',
    }}>
      <div className="glass-panel" style={{
        width: '100%', maxWidth: '560px', maxHeight: '88vh',
        display: 'flex', flexDirection: 'column', padding: '1.25rem', gap: '0.75rem',
        overflow: 'hidden',
      }}>
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Users size={16} color="var(--accent-purple)" />
            <span style={{ fontSize: '0.875rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--text-primary)' }}>
              Characters
            </span>
          </div>
          <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: '2px' }}>
            <X size={16} color="var(--text-secondary)" />
          </button>
        </div>

        {/* NPC selector strip */}
        {loading ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
            <Loader2 size={12} className="animate-spin" /> Loading characters…
          </div>
        ) : npcs.length === 0 ? (
          <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', padding: '0.5rem 0' }}>
            No characters encountered yet. Travel to meet NPCs.
          </div>
        ) : (
          <div style={{ display: 'flex', gap: '6px', overflowX: 'auto', paddingBottom: '4px', flexShrink: 0 }}>
            {npcs.map(npc => (
              <NPCCard
                key={npc.id}
                npc={npc}
                selected={selected?.id === npc.id}
                onClick={() => selectNPC(npc)}
              />
            ))}
          </div>
        )}

        {/* NPC description line */}
        {selected && (
          <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', fontStyle: 'italic', lineHeight: 1.4, flexShrink: 0 }}>
            {selected.description}
          </div>
        )}

        {/* Dialogue thread */}
        <div
          ref={threadRef}
          style={{
            flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '8px',
            minHeight: '120px', padding: '4px 0',
          }}
        >
          {currentThread.length === 0 && selected && (
            <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <MessageCircle size={12} />
              Say something to {selected.name}…
            </div>
          )}
          {currentThread.map((entry, i) => <DialogueLine key={i} entry={entry} />)}
          {busy && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
              <Loader2 size={10} className="animate-spin" />
              {selected?.name} is thinking…
            </div>
          )}
        </div>

        {/* Input */}
        {selected && (
          <div style={{ display: 'flex', gap: '6px', flexShrink: 0 }}>
            <input
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={`Say something to ${selected.name}…`}
              disabled={busy}
              style={{
                flex: 1, background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.12)',
                borderRadius: '6px', padding: '8px 10px', color: 'var(--text-primary)',
                fontSize: '0.8rem', outline: 'none',
              }}
            />
            <button
              onClick={send}
              disabled={busy || !input.trim()}
              style={{
                background: 'rgba(139,92,246,0.2)', border: '1px solid rgba(139,92,246,0.4)',
                borderRadius: '6px', padding: '8px 12px', cursor: busy ? 'not-allowed' : 'pointer',
                color: 'var(--accent-purple)', display: 'flex', alignItems: 'center',
              }}
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function greet(npc) {
  const greets = {
    Friendly: "Good to see you. What brings you my way?",
    Neutral:  "What do you want?",
    Fearful:  "Please — I don't want any trouble.",
    Hostile:  "You've got some nerve, talking to me.",
  };
  return greets[npc.disposition] || "What do you want?";
}
