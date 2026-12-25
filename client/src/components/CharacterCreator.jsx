import React, { useState } from 'react';
import { UserPlus, Sparkles, Loader2, MessageCircle, ChevronRight } from 'lucide-react';

const API = '';

// ── Interview Mode ──────────────────────────────────────────────
function InterviewMode() {
  const [sessionId, setSessionId] = useState(null);
  const [question, setQuestion] = useState('');
  const [choices, setChoices] = useState([]);
  const [progress, setProgress] = useState('');
  const [answer, setAnswer] = useState('');
  const [loading, setLoading] = useState(false);
  const [character, setCharacter] = useState(null);

  const startInterview = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API}/api/interview/start`, { method: 'POST' });
      const data = await res.json();
      setSessionId(data.session_id);
      setQuestion(data.question);
      setChoices(data.choices || []);
      setProgress(data.progress);
    } catch (err) {
      console.error('Interview start failed', err);
    } finally {
      setLoading(false);
    }
  };

  const submitAnswer = async () => {
    if (!answer.trim() || loading) return;
    setLoading(true);
    try {
      const res = await fetch(`${API}/api/interview/answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, answer: answer.trim() }),
      });
      const data = await res.json();
      if (data.complete) {
        setCharacter(data.character);
        setChoices([]);
      } else {
        setQuestion(data.question);
        setChoices(data.choices || []);
        setProgress(data.progress);
        setAnswer('');
      }
    } catch (err) {
      console.error('Interview answer failed', err);
    } finally {
      setLoading(false);
    }
  };

  if (character) {
    return (
      <div style={{ padding: '0.75rem', borderRadius: '8px', background: 'rgba(59,130,246,0.1)', border: '1px solid rgba(59,130,246,0.2)' }}>
        <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--accent-blue)', marginBottom: '4px' }}>
          {character.name}
        </div>
        <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
          {character.alignment} {character.race} {character.character_class}
        </div>
        <p style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '8px', lineHeight: '1.4' }}>
          {character.backstory}
        </p>
        {character.ally && (
          <div style={{ fontSize: '0.7rem', color: '#22c55e', marginTop: '4px' }}>Ally: {character.ally}</div>
        )}
        {character.rival && (
          <div style={{ fontSize: '0.7rem', color: '#ef4444', marginTop: '2px' }}>Rival: {character.rival}</div>
        )}
        {character.signature_perk && (
          <div style={{ marginTop: '10px', padding: '8px', borderRadius: '6px', background: 'rgba(250,204,21,0.09)', border: '1px solid rgba(250,204,21,0.25)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', fontWeight: 700, color: '#facc15' }}>
              <Sparkles size={13} />
              Signature Perk: {character.signature_perk.name}
            </div>
            <p style={{ fontSize: '0.68rem', color: 'var(--text-secondary)', margin: '5px 0 0', lineHeight: '1.35' }}>
              {character.signature_perk.description}
            </p>
          </div>
        )}
        {character.signature_hook && (
          <div style={{ fontSize: '0.68rem', color: '#c4b5fd', marginTop: '7px', lineHeight: '1.35' }}>
            Story Hook: {character.signature_hook}
          </div>
        )}
        <button
          onClick={() => { setCharacter(null); setSessionId(null); setQuestion(''); setChoices([]); setAnswer(''); }}
          style={{ marginTop: '8px', fontSize: '0.7rem', background: 'none', border: '1px solid #333', color: '#666', padding: '4px 8px', borderRadius: '4px', cursor: 'pointer' }}
        >
          Start Over
        </button>
      </div>
    );
  }

  if (!sessionId) {
    return (
      <button
        onClick={startInterview}
        disabled={loading}
        style={{
          width: '100%', padding: '8px', borderRadius: '6px', border: 'none', cursor: 'pointer',
          background: 'linear-gradient(135deg, #7c3aed 0%, #4f46e5 100%)',
          color: 'white', fontWeight: 600, fontSize: '0.8rem',
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px',
        }}
      >
        {loading ? <Loader2 className="animate-spin" size={14} /> : <MessageCircle size={14} />}
        {loading ? 'Starting...' : 'Begin Interview'}
      </button>
    );
  }

  const choiceCardStyle = (selected) => ({
    width: '100%',
    textAlign: 'left',
    padding: '8px',
    borderRadius: '6px',
    border: selected ? '1px solid rgba(250,204,21,0.55)' : '1px solid rgba(255,255,255,0.1)',
    background: selected ? 'rgba(250,204,21,0.1)' : 'rgba(255,255,255,0.04)',
    color: 'var(--text-primary)',
    cursor: 'pointer',
    transition: '0.18s',
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
      <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textAlign: 'right' }}>
        Step {progress}
      </div>
      <div style={{ fontSize: '0.8rem', color: 'var(--text-primary)', lineHeight: '1.4', padding: '8px', background: 'rgba(255,255,255,0.04)', borderRadius: '6px' }}>
        {question}
      </div>
      {choices.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          {choices.map((choice) => {
            const selected = answer === choice.answer;
            return (
              <button
                key={choice.label}
                type="button"
                onClick={() => setAnswer(choice.answer)}
                style={choiceCardStyle(selected)}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', alignItems: 'center' }}>
                  <span style={{ fontSize: '0.76rem', fontWeight: 800, color: selected ? '#facc15' : 'var(--text-primary)' }}>
                    {choice.label}
                  </span>
                  <span style={{ fontSize: '0.62rem', color: '#93c5fd', whiteSpace: 'nowrap' }}>
                    {selected ? 'Chosen' : 'Pick'}
                  </span>
                </div>
                <div style={{ fontSize: '0.68rem', color: 'var(--text-secondary)', lineHeight: '1.35', marginTop: '4px' }}>
                  {choice.summary}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px', marginTop: '7px' }}>
                  <div style={{ fontSize: '0.64rem', color: '#86efac', lineHeight: '1.3' }}>
                    <strong>Upside:</strong> {(choice.pros || []).join(', ')}
                  </div>
                  <div style={{ fontSize: '0.64rem', color: '#fca5a5', lineHeight: '1.3' }}>
                    <strong>Tradeoff:</strong> {(choice.cons || []).join(', ')}
                  </div>
                </div>
                <div style={{ fontSize: '0.64rem', color: '#c4b5fd', lineHeight: '1.3', marginTop: '6px' }}>
                  Spark: {choice.hook}
                </div>
              </button>
            );
          })}
        </div>
      )}
      <div style={{ display: 'flex', gap: '6px' }}>
        <input
          type="text"
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submitAnswer()}
          placeholder="Pick a card or write your own twist..."
          style={{
            flex: 1, padding: '6px', borderRadius: '4px',
            background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)',
            color: 'white', fontSize: '0.8rem',
          }}
        />
        <button
          onClick={submitAnswer}
          disabled={loading || !answer.trim()}
          style={{
            padding: '6px 10px', borderRadius: '4px', border: 'none', cursor: 'pointer',
            background: 'rgba(59,130,246,0.8)', color: 'white',
          }}
        >
          {loading ? <Loader2 size={12} className="animate-spin" /> : <ChevronRight size={14} />}
        </button>
      </div>
    </div>
  );
}

// ── Quick Forge Mode ─────────────────────────────────────────────
function QuickForgeMode() {
  const [loading, setLoading] = useState(false);
  const [formData, setFormData] = useState({ race: 'Human', characterClass: 'Fighter', level: 1, origin: '' });
  const [result, setResult] = useState(null);

  const handleGenerate = async () => {
    setLoading(true);
    setResult(null);
    try {
      const res = await fetch(`${API}/api/generate/character`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          race: formData.race,
          character_class: formData.characterClass,
          level: parseInt(formData.level),
          origin_context: formData.origin,
        }),
      });
      setResult(await res.json());
    } catch (err) {
      console.error('Character generation failed', err);
    } finally {
      setLoading(false);
    }
  };

  const selectStyle = {
    width: '100%', padding: '6px', borderRadius: '4px',
    background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)', color: 'white',
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem' }}>
        <div>
          <label style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '4px' }}>Race</label>
          <select value={formData.race} onChange={(e) => setFormData({ ...formData, race: e.target.value })} style={selectStyle}>
            {['Human', 'Elf', 'Dwarf', 'Halfling', 'Orc', 'Tiefling', 'Dragonborn'].map(r => <option key={r}>{r}</option>)}
          </select>
        </div>
        <div>
          <label style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '4px' }}>Class</label>
          <select value={formData.characterClass} onChange={(e) => setFormData({ ...formData, characterClass: e.target.value })} style={selectStyle}>
            {['Fighter', 'Wizard', 'Rogue', 'Cleric', 'Paladin', 'Ranger', 'Bard', 'Druid'].map(c => <option key={c}>{c}</option>)}
          </select>
        </div>
      </div>
      <div>
        <label style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '4px' }}>Origin context (optional)</label>
        <input
          type="text"
          placeholder="e.g. A fugitive from the Iron Hills"
          value={formData.origin}
          onChange={(e) => setFormData({ ...formData, origin: e.target.value })}
          style={{ width: '100%', padding: '6px', borderRadius: '4px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)', color: 'white', boxSizing: 'border-box' }}
        />
      </div>
      <button
        onClick={handleGenerate}
        disabled={loading}
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px',
          padding: '8px', borderRadius: '6px', border: 'none', cursor: 'pointer',
          background: loading ? 'rgba(59,130,246,0.3)' : 'linear-gradient(135deg, #3b82f6 0%, #2563eb 100%)',
          color: 'white', fontWeight: 600, fontSize: '0.8rem',
        }}
      >
        {loading ? <Loader2 className="animate-spin" size={14} /> : <Sparkles size={14} />}
        {loading ? 'Forging...' : 'Forge Character'}
      </button>
      {result && (
        <div style={{ padding: '0.75rem', borderRadius: '8px', background: 'rgba(59,130,246,0.1)', border: '1px solid rgba(59,130,246,0.2)' }}>
          <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--accent-blue)' }}>{result.name}</div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>{result.alignment} {result.race} {result.character_class}</div>
          <p style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '8px', lineHeight: '1.4' }}>{result.backstory}</p>
          {result.signature_perk && (
            <div style={{ marginTop: '10px', padding: '8px', borderRadius: '6px', background: 'rgba(250,204,21,0.09)', border: '1px solid rgba(250,204,21,0.25)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', fontWeight: 700, color: '#facc15' }}>
                <Sparkles size={13} />
                Signature Perk: {result.signature_perk.name}
              </div>
              <p style={{ fontSize: '0.68rem', color: 'var(--text-secondary)', margin: '5px 0 0', lineHeight: '1.35' }}>
                {result.signature_perk.description}
              </p>
            </div>
          )}
          {result.signature_hook && (
            <div style={{ fontSize: '0.68rem', color: '#c4b5fd', marginTop: '7px', lineHeight: '1.35' }}>
              Story Hook: {result.signature_hook}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main Component ───────────────────────────────────────────────
export default function CharacterCreator() {
  const [mode, setMode] = useState('interview'); // 'interview' | 'forge'

  const tabStyle = (active) => ({
    flex: 1, padding: '6px', borderRadius: '4px', border: 'none', cursor: 'pointer', fontSize: '0.75rem', fontWeight: 600,
    background: active ? 'rgba(59,130,246,0.2)' : 'transparent',
    color: active ? 'var(--accent-blue)' : 'var(--text-secondary)',
    transition: '0.2s',
  });

  return (
    <div className="glass-panel" style={{ padding: '1rem', marginBottom: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '0.75rem' }}>
        <UserPlus size={18} color="var(--accent-blue)" />
        <span style={{ fontSize: '0.875rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Character Forge
        </span>
      </div>

      {/* Mode toggle */}
      <div style={{ display: 'flex', gap: '4px', marginBottom: '0.75rem', background: 'rgba(255,255,255,0.03)', borderRadius: '6px', padding: '2px' }}>
        <button style={tabStyle(mode === 'interview')} onClick={() => setMode('interview')}>
          Guided Interview
        </button>
        <button style={tabStyle(mode === 'forge')} onClick={() => setMode('forge')}>
          Quick Forge
        </button>
      </div>

      {mode === 'interview' ? <InterviewMode /> : <QuickForgeMode />}
    </div>
  );
}
