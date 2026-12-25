import React, { useState, useRef, useEffect } from 'react';
import { Send, User, Server } from 'lucide-react';
import { VoiceMicButton, SpeakButton } from './VoiceControls';

const API = '';

export default function ChatPanel() {
  const [messages, setMessages] = useState([
    { role: 'dm', content: 'Welcome to the D&D Sandbox Engine. Faction simulation is online. You are standing at the edge of the Whispering Woods. What do you do?' }
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [currentLocation, setCurrentLocation] = useState('Locations');
  const [suggestions, setSuggestions] = useState([]);
  const scrollRef = useRef(null);

  useEffect(() => {
    const fetchLocation = async () => {
      try {
        const res = await fetch(`${API}/api/location`);
        if (res.ok) {
          const data = await res.json();
          if (data.current_location && data.current_location !== 'unknown') {
            setCurrentLocation(`Locations/${data.current_location}`);
          }
        }
      } catch { /* offline */ }
    };
    fetchLocation();
    const interval = setInterval(fetchLocation, 15000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo(0, scrollRef.current.scrollHeight);
    }
  }, [messages, loading]);

  const handleSend = async (overrideText) => {
    const text = overrideText ?? input;
    if (!text.trim() || loading) return;

    const userMsg = text.trim();
    setMessages(prev => [...prev, { role: 'user', content: userMsg }]);
    setInput('');
    setSuggestions([]);
    setLoading(true);

    try {
      const genre = localStorage.getItem('dnd_genre') || '';
      const res = await fetch(`${API}/api/ask/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: userMsg, location_focus: currentLocation, genre }),
      });

      if (!res.ok || !res.body) throw new Error('Stream unavailable');

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let dmContent = '';
      let firstToken = true;
      let buffer = '';
      let streamDone = false;
      let streamError = false;

      outer: while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop(); // keep incomplete line for next chunk

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          // Parse JSON separately so malformed lines don't mask real events.
          let data;
          try { data = JSON.parse(line.slice(6)); } catch { continue; }

          if (data.error) { streamError = true; break outer; }
          if (data.done) {
            if (data.suggestions?.length) setSuggestions(data.suggestions);
            streamDone = true;
            break outer; // exit both loops — server is done
          }
          if (data.token) {
            dmContent += data.token;
            if (firstToken) {
              firstToken = false;
              setLoading(false);
              setMessages(prev => [...prev, { role: 'dm', content: dmContent }]);
            } else {
              setMessages(prev => {
                const msgs = [...prev];
                msgs[msgs.length - 1] = { role: 'dm', content: dmContent };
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

  return (
    <div className="glass-panel chat-container">
      <div className="app-header">
        <h1>Dungeon Master</h1>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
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
            <div style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</div>
          </div>
        ))}
        {loading && (
          <div className="message dm">
            <div className="message-label">Dungeon Master</div>
            <div className="loading-dots">The Dungeon Master is thinking...</div>
          </div>
        )}
      </div>

      {suggestions.length > 0 && !loading && (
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

      <div className="chat-input-wrapper">
        <VoiceMicButton
          disabled={loading}
          onTranscript={(text) => setInput((prev) => (prev ? `${prev} ${text}` : text))}
        />
        <input
          type="text"
          className="chat-input"
          value={input}
          onChange={(e) => { setInput(e.target.value); if (e.target.value) setSuggestions([]); }}
          onKeyDown={(e) => e.key === 'Enter' && handleSend()}
          placeholder="What do you do?"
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
