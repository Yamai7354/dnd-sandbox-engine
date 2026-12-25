import React, { useState, useRef, useEffect } from 'react';
import { Send, User, Server } from 'lucide-react';
import { VoiceMicButton, SpeakButton } from './VoiceControls';
import { apiHeaders } from '../apiHeaders';

const API = '';

function renderInlineMarkdown(text) {
  const cleaned = (text || '').replace(/\[\s*cue\s*:\s*[^\]]+\]\s*/gi, '').trim();
  const parts = cleaned.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return <em key={idx}>{part.slice(1, -1)}</em>;
    }
    return part;
  });
}

export default function ChatPanel() {
  const [messages, setMessages] = useState([
    { role: 'dm', content: 'Welcome to the D&D Sandbox Engine. Click Start Story to begin.' }
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [currentLocation, setCurrentLocation] = useState('');
  const [hp, setHp] = useState(20);
  const [maxHp, setMaxHp] = useState(20);
  const [playerDead, setPlayerDead] = useState(false);
  const [pendingRoll, setPendingRoll] = useState(null);
  const [autoRoll, setAutoRoll] = useState(() => localStorage.getItem('dnd_auto_roll') === 'true');
  const [suggestions, setSuggestions] = useState([]);
  const scrollRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`${API}/api/v2/dm/session`, { headers: apiHeaders() });
        if (!res.ok) return;
        const data = await res.json();
        if (cancelled) return;
        if (Array.isArray(data.messages) && data.messages.length > 0) {
          setMessages(data.messages);
        }
        if (data.location) setCurrentLocation(data.location);
        if (typeof data.hp === 'number') setHp(data.hp);
        if (typeof data.max_hp === 'number') setMaxHp(data.max_hp);
        setPlayerDead(Boolean(data.player_dead));
      } catch {
        // Keep welcome message if backend is unreachable
      }
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo(0, scrollRef.current.scrollHeight);
    }
  }, [messages, loading]);

  const handleSend = async (overrideText, opts = {}) => {
    const text = overrideText ?? input;
    if (!text.trim() || (loading && !opts.force)) return;

    const userMsg = text.trim();
    if (!opts.skipUserBubble) {
      setMessages(prev => [...prev, { role: 'user', content: userMsg }]);
    }
    setInput('');
    setSuggestions([]);
    setPendingRoll(null);
    setLoading(true);

    try {
      const playerId = localStorage.getItem('dnd_player_id') || 'player_1';
      const payload = {
        message: userMsg,
        player_id: playerId,
        auto_roll: autoRoll,
        ...(opts.rollCheck ? { roll_check: true } : {}),
        ...(opts.rollResult ? { roll_result: opts.rollResult } : {}),
        ...(opts.dc != null ? { dc: opts.dc } : {}),
        ...(opts.advantage ? { advantage: opts.advantage } : {}),
      };
      const res = await fetch(`${API}/api/v2/dm/turn/stream`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify(payload),
      });

      if (!res.ok || !res.body) throw new Error('Stream unavailable');

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let dmContent = '';
      let firstToken = true;
      let buffer = '';
      let metaRoll = null;

      outer: while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop();

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          let data;
          try { data = JSON.parse(line.slice(6)); } catch { continue; }

          if (data.type === 'roll_required') {
            setPendingRoll(data);
            setLoading(false);
            return;
          }
          if (data.type === 'meta') {
            if (data.roll) metaRoll = data.roll.summary;
            if (typeof data.hp === 'number') setHp(data.hp);
            if (typeof data.max_hp === 'number') setMaxHp(data.max_hp);
            if (data.player_dead) setPlayerDead(true);
          }
          if (data.type === 'error' || data.error) {
            const errMsg = data.message || data.error || 'DM request failed.';
            setMessages(prev => [...prev, { role: 'dm', content: errMsg }]);
            firstToken = false;
            break outer;
          }
          if (data.type === 'done' || data.done) {
            const chips = data.suggested_actions || data.suggestions || [];
            if (chips.length && !data.player_dead) setSuggestions(chips);
            if (data.location) setCurrentLocation(data.location);
            if (typeof data.hp === 'number') setHp(data.hp);
            if (typeof data.max_hp === 'number') setMaxHp(data.max_hp);
            if (data.player_dead) setPlayerDead(true);
            const badges = [];
            if (metaRoll) badges.push(`🎲 ${metaRoll}`);
            if (data.damage_taken > 0) badges.push(`💔 -${data.damage_taken} HP`);
            if (data.player_dead) badges.push('☠ DEAD');
            if (data.location) badges.push(`📍 ${data.location}`);
            if (data.clocks_ticked?.length) badges.push(`⏳ ${data.clocks_ticked.length} clock`);
            if (data.memory_promoted) badges.push(`🧠 Saved (${data.memory_reason || 'episode'})`);
            if (data.director_updated) badges.push('📋 Plot updated');
            if (badges.length) {
              setMessages(prev => {
                const msgs = [...prev];
                if (msgs.length) msgs[msgs.length - 1] = { ...msgs[msgs.length - 1], badges };
                return msgs;
              });
            }
            break outer;
          }
          const tok = data.type === 'token' ? data.text : data.token;
          if (tok) {
            dmContent += tok;
            const entry = { role: 'dm', content: dmContent, roll: metaRoll };
            if (firstToken) {
              firstToken = false;
              setLoading(false);
              setMessages(prev => [...prev, entry]);
            } else {
              setMessages(prev => {
                const msgs = [...prev];
                msgs[msgs.length - 1] = entry;
                return msgs;
              });
            }
          }
        }
      }

      // Stream ended with no content (error or empty) — show fallback
      if (firstToken) {
        setMessages(prev => [
          ...prev,
          { role: 'dm', content: 'The Dungeon Master pauses, lost in thought. Try again in a moment.' },
        ]);
      }
    } catch (err) {
      console.error(err);
      setMessages(prev => [
        ...prev,
        { role: 'dm', content: 'The connection was lost. Make sure the backend is running and try again.' },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleRollPending = async () => {
    if (!pendingRoll || loading) return;
    setLoading(true);
    try {
      const rRes = await fetch(`${API}/api/v2/roll`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({
          label: pendingRoll.label || 'Check',
          modifier: pendingRoll.modifier || 0,
          dc: pendingRoll.dc ?? null,
          advantage: pendingRoll.advantage || null,
        }),
      });
      if (!rRes.ok) throw new Error('Roll failed');
      const rollResult = await rRes.json();
      await handleSend(pendingRoll.message, {
        force: true,
        skipUserBubble: true,
        rollCheck: true,
        rollResult,
        dc: pendingRoll.dc,
        advantage: pendingRoll.advantage,
      });
    } catch {
      setMessages(prev => [...prev, { role: 'dm', content: 'Could not roll the dice. Try again.' }]);
      setLoading(false);
    }
  };

  const handleStartStory = async () => {
    if (loading) return;
    setLoading(true);
    setSuggestions([]);
    try {
      const playerId = localStorage.getItem('dnd_player_id') || 'player_1';
      const genre = localStorage.getItem('dnd_genre') || '';
      const res = await fetch(`${API}/api/v2/dm/start`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ world_idea: genre, player_id: playerId }),
      });
      if (!res.ok) {
        let detail = `HTTP ${res.status}`;
        try {
          const errData = await res.json();
          if (errData?.detail) detail = `${res.status}: ${errData.detail}`;
        } catch { /* non-JSON */ }
        throw new Error(detail);
      }
      const data = await res.json();
      setMessages([{ role: 'dm', content: data.text }]);
      if (data.starting_location) setCurrentLocation(data.starting_location);
      if (typeof data.hp === 'number') setHp(data.hp);
      if (typeof data.max_hp === 'number') setMaxHp(data.max_hp);
      setPlayerDead(Boolean(data.player_dead));
      if (data.suggested_actions?.length) setSuggestions(data.suggested_actions);
    } catch (err) {
      setMessages(prev => [...prev, { role: 'dm', content: `Could not launch the opening scene (${err.message || 'connection failed'}).` }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="glass-panel chat-container">
      <div className="app-header">
        <h1 style={{ fontSize: 'clamp(1.1rem, 4.5vw, 1.5rem)', whiteSpace: 'nowrap' }}>
          Dungeon Master
          {(currentLocation || typeof hp === 'number') && (
            <span style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.68rem', fontWeight: 600, color: 'var(--text-secondary)', marginTop: '2px' }}>
              {currentLocation && <span>📍 {currentLocation}</span>}
              <span style={{ color: playerDead ? '#f87171' : hp / maxHp > 0.5 ? '#34d399' : hp / maxHp > 0.25 ? '#fbbf24' : '#f87171' }}>
                {playerDead ? '☠ DEAD (0/' + maxHp + ')' : `❤ ${hp}/${maxHp}`}
              </span>
            </span>
          )}
        </h1>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexShrink: 0 }}>
          <button
            type="button"
            onClick={() => setAutoRoll(prev => {
              const next = !prev;
              localStorage.setItem('dnd_auto_roll', String(next));
              return next;
            })}
            title="Toggle automatic vs. player-rolled dice"
            style={{
              padding: '5px 8px',
              borderRadius: '6px',
              border: '1px solid rgba(255,255,255,0.16)',
              background: autoRoll ? 'rgba(16,185,129,0.2)' : 'rgba(255,255,255,0.06)',
              color: autoRoll ? '#34d399' : 'var(--text-secondary)',
              fontSize: '0.72rem',
              fontWeight: 600,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            {autoRoll ? 'Auto Dice' : 'Manual Dice'}
          </button>
          <button
            type="button"
            onClick={handleStartStory}
            disabled={loading}
            style={{
              padding: '5px 10px',
              borderRadius: '6px',
              border: '1px solid rgba(139,92,246,0.35)',
              background: 'rgba(139,92,246,0.18)',
              color: 'var(--text-primary)',
              fontSize: '0.75rem',
              fontWeight: 600,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            Start Story
          </button>
          <div className="indicator-ok"></div>
          <span style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>Ready</span>
        </div>
      </div>

      <div className="chat-history" ref={scrollRef}>
        {messages.map((msg, i) => (
          <div key={i} className={`message ${msg.role}`}>
            <div className="message-label" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                {msg.role === 'user' ? <User size={14} /> : <Server size={14} />}
                {msg.role === 'user' ? 'You' : 'Dungeon Master'}
              </span>
              {msg.role === 'dm' && msg.content && <SpeakButton text={msg.content} label="Listen" />}
            </div>
            <div style={{ whiteSpace: 'pre-wrap' }}>{renderInlineMarkdown(msg.content)}</div>
            {msg.badges?.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '6px' }}>
                {msg.badges.map((b, bi) => (
                  <span key={bi} style={{ fontSize: '0.66rem', padding: '2px 6px', borderRadius: '999px', background: 'rgba(255,255,255,0.06)', color: 'var(--text-secondary)' }}>
                    {b}
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}
        {loading && (
          <div className="message dm">
            <div className="message-label">Dungeon Master</div>
            <div className="loading-dots">The Dungeon Master is thinking...</div>
          </div>
        )}
      </div>

      {pendingRoll && !loading && (
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', padding: '8px 12px', marginTop: '8px', borderRadius: '10px', border: '1px solid rgba(139,92,246,0.45)', background: 'rgba(139,92,246,0.14)' }}>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-primary)' }}>
            🎲 <strong>{pendingRoll.label}</strong>{pendingRoll.dc != null ? ` (DC ${pendingRoll.dc})` : ''}{pendingRoll.advantage ? ` · ${pendingRoll.advantage}` : ''}
          </span>
          <button
            type="button"
            onClick={handleRollPending}
            style={{ padding: '6px 12px', borderRadius: '8px', border: 'none', background: 'var(--accent-purple)', color: '#fff', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer', whiteSpace: 'nowrap' }}
          >
            Roll Dice
          </button>
        </div>
      )}

      {suggestions.length > 0 && !loading && !pendingRoll && (
        <div className="suggestion-chips">
          {suggestions.map((s, i) => (
            <button
              key={i}
              className="suggestion-chip"
              onClick={() => handleSend(s)}
            >
              {s}
            </button>
          ))}
        </div>
      )}

      <div className="chat-input-wrapper" onClick={() => inputRef.current?.focus()}>
        <VoiceMicButton
          disabled={loading}
          onTranscript={(text) => setInput((prev) => (prev ? `${prev} ${text}` : text))}
        />
        <input
          ref={inputRef}
          type="text"
          className="chat-input"
          value={input}
          disabled={playerDead}
          onChange={(e) => { setInput(e.target.value); if (e.target.value) setSuggestions([]); }}
          onKeyDown={(e) => e.key === 'Enter' && handleSend()}
          placeholder={playerDead ? 'You died — click Start Story to begin a new run.' : 'What do you do?'}
          autoFocus
        />
        <button
          className="send-button"
          onClick={() => handleSend()}
          disabled={loading || !input.trim()}
        >
          <Send size={18} />
        </button>
      </div>
    </div>
  );
}
