import React, { useEffect, useState } from 'react';
import { Sliders, Undo2, Download, Plus, Trash2, Sparkles } from 'lucide-react';
import { SpeakButton } from './VoiceControls';
import { apiHeaders } from '../apiHeaders';

const fieldStyle = {
  width: '100%',
  padding: '8px 10px',
  borderRadius: '8px',
  border: '1px solid rgba(255,255,255,0.12)',
  background: '#13131d',
  color: 'var(--text-primary)',
  fontSize: '0.82rem',
};

const btnStyle = (bg = 'rgba(139,92,246,0.22)') => ({
  padding: '7px 10px',
  borderRadius: '7px',
  border: '1px solid rgba(255,255,255,0.1)',
  background: bg,
  color: 'var(--text-primary)',
  fontSize: '0.76rem',
  fontWeight: 600,
  cursor: 'pointer',
  display: 'inline-flex',
  alignItems: 'center',
  gap: '5px',
});

export default function RulesPanel() {
  const [presets, setPresets] = useState([]);
  const [ruleset, setRuleset] = useState(null);
  const [clocks, setClocks] = useState([]);
  const [newClock, setNewClock] = useState('');
  const [patchRequest, setPatchRequest] = useState('');
  const [proposal, setProposal] = useState(null);
  const [recap, setRecap] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [voices, setVoices] = useState([]);
  const [sessionPitch, setSessionPitch] = useState(null);
  const [worldIdea, setWorldIdea] = useState('');
  const [lore, setLore] = useState([]);
  const [loreTitle, setLoreTitle] = useState('');
  const [loreKeywords, setLoreKeywords] = useState('');
  const [loreContent, setLoreContent] = useState('');
  const [lorePinned, setLorePinned] = useState(false);
  const [genConcept, setGenConcept] = useState('');
  const [genStyle, setGenStyle] = useState('');
  const [genResult, setGenResult] = useState(null);
  const [genBusy, setGenBusy] = useState(false);
  const [directorNotes, setDirectorNotes] = useState(null);
  const [showDirector, setShowDirector] = useState(false);
  const [diag, setDiag] = useState(null);
  const [showDiag, setShowDiag] = useState(false);

  const loadDiagnostics = async () => {
    try {
      const res = await fetch('/api/v2/diagnostics', { headers: apiHeaders() });
      if (res.ok) setDiag(await res.json());
      else setStatusMsg(`Diagnostics failed (${res.status}).`);
    } catch {
      setStatusMsg('Could not reach /api/v2/diagnostics.');
    }
  };

  const loadDirector = async () => {
    try {
      const res = await fetch('/api/v2/dm/director', { headers: apiHeaders() });
      if (res.ok) {
        const data = await res.json();
        setDirectorNotes(data.notes || null);
      }
    } catch {
      setStatusMsg('Could not load Director notes.');
    }
  };

  const runWorldGenerator = async () => {
    if (!genConcept.trim() || genBusy) return;
    setGenBusy(true);
    setStatusMsg('Generating bespoke world, ruleset, lore & clocks…');
    try {
      const res = await fetch('/api/v2/world/generate', {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ concept: genConcept.trim(), style: genStyle.trim(), apply_ruleset: true }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setGenResult(data);
      setStatusMsg(`World "${data.name}" generated and active!`);
      await loadAll();
    } catch (err) {
      setStatusMsg(`World generation failed (${err.message}).`);
    } finally {
      setGenBusy(false);
    }
  };

  const loadAll = async () => {
    try {
      const [pRes, rRes, cRes, lRes] = await Promise.all([
        fetch('/api/v2/rulesets/presets'),
        fetch('/api/v2/ruleset'),
        fetch('/api/v2/clocks'),
        fetch('/api/v2/lore'),
      ]);
      if (pRes.ok) setPresets((await pRes.json()).presets || []);
      if (rRes.ok) setRuleset(await rRes.json());
      if (cRes.ok) setClocks((await cRes.json()).clocks || []);
      if (lRes.ok) setLore((await lRes.json()).entries || []);
    } catch {
      setStatusMsg('Could not reach v2 rules API.');
    }
    try {
      const sRes = await fetch('/api/v2/speech/status');
      if (sRes.ok) {
        const sData = await sRes.json();
        if (sData.configured) {
          const vRes = await fetch('/api/v2/speech/voices');
          if (vRes.ok) setVoices((await vRes.json()).voices || []);
        }
      }
    } catch {
      // ElevenLabs disabled or unavailable
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const selectPreset = async (presetId) => {
    const res = await fetch('/api/v2/ruleset', {
      method: 'PUT',
      headers: apiHeaders(),
      body: JSON.stringify({ preset_id: presetId }),
    });
    if (res.ok) {
      setRuleset(await res.json());
      setStatusMsg(`Switched to ${presetId}`);
    }
  };

  const saveVoiceField = async (voicePatch) => {
    const res = await fetch('/api/v2/ruleset/patch', {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify({ voice: voicePatch }),
    });
    if (res.ok) {
      setRuleset(await res.json());
      setStatusMsg('DM voice updated.');
    }
  };

  const proposePatch = async () => {
    if (!patchRequest.trim()) return;
    setStatusMsg('Drafting rule tweak…');
    const res = await fetch('/api/v2/ruleset/propose', {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify({ request: patchRequest }),
    });
    if (res.ok) {
      setProposal(await res.json());
      setStatusMsg('Review proposed rule patch below.');
    } else {
      setStatusMsg('Could not propose rule patch.');
    }
  };

  const applyProposal = async () => {
    if (!proposal?.patch) return;
    const res = await fetch('/api/v2/ruleset/patch', {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify(proposal.patch),
    });
    if (res.ok) {
      setRuleset(await res.json());
      setProposal(null);
      setPatchRequest('');
      setStatusMsg('Rule patch applied!');
    }
  };

  const addClock = async () => {
    if (!newClock.trim()) return;
    const res = await fetch('/api/v2/clocks', {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify({ label: newClock.trim(), segments: 6, kind: 'threat' }),
    });
    if (res.ok) {
      setNewClock('');
      loadAll();
    }
  };

  const tickClock = async (id) => {
    const res = await fetch(`/api/v2/clocks/${id}/tick`, {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify({ amount: 1 }),
    });
    if (res.ok) {
      const data = await res.json();
      setStatusMsg(data.triggered ? `Clock triggered: ${data.clock.label}!` : `Ticked ${data.clock.label}`);
      loadAll();
    }
  };

  const deleteClock = async (id) => {
    await fetch(`/api/v2/clocks/${id}`, { method: 'DELETE', headers: apiHeaders() });
    loadAll();
  };

  const fetchRecap = async () => {
    setStatusMsg('Writing recap…');
    const res = await fetch('/api/v2/dm/recap', { method: 'POST', headers: apiHeaders() });
    if (res.ok) {
      const data = await res.json();
      setRecap(data.recap || '');
      setStatusMsg('');
    }
  };

  const undoTurn = async () => {
    const res = await fetch('/api/v2/dm/undo', { method: 'POST', headers: apiHeaders() });
    if (res.ok) {
      const data = await res.json();
      setStatusMsg(`Undid: ${data.undone}`);
      loadAll();
    } else {
      setStatusMsg('Nothing to undo.');
    }
  };

  const exportCampaign = async () => {
    const res = await fetch('/api/v2/campaign/export', { headers: apiHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `dnd-campaign-${ruleset?.id || 'export'}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const addLore = async () => {
    if (!loreTitle.trim() || !loreContent.trim()) return;
    const res = await fetch('/api/v2/lore', {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify({
        title: loreTitle.trim(),
        content: loreContent.trim(),
        keywords: loreKeywords.split(',').map((k) => k.trim()).filter(Boolean),
        pinned: lorePinned,
      }),
    });
    if (res.ok) {
      setLoreTitle('');
      setLoreKeywords('');
      setLoreContent('');
      setLorePinned(false);
      setStatusMsg('Lore indexed into KGK + Qdrant.');
      loadAll();
    }
  };

  const deleteLore = async (id) => {
    await fetch(`/api/v2/lore/${id}`, { method: 'DELETE', headers: apiHeaders() });
    loadAll();
  };

  const runSessionZero = async () => {
    if (!worldIdea.trim()) return;
    setStatusMsg('Pitching Session Zero hooks…');
    const res = await fetch('/api/v2/dm/session-zero', {
      method: 'POST',
      headers: apiHeaders(),
      body: JSON.stringify({ world_idea: worldIdea }),
    });
    if (res.ok) {
      setSessionPitch(await res.json());
      setStatusMsg('');
    } else {
      setStatusMsg('Session Zero pitch failed.');
    }
  };

  return (
    <div className="glass-panel" style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <strong style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontSize: '0.9rem' }}>
          <Sliders size={15} /> Rules, Voice & Clocks
        </strong>
        <div style={{ display: 'flex', gap: '6px' }}>
          <button type="button" onClick={undoTurn} style={btnStyle('rgba(255,255,255,0.08)')}>
            <Undo2 size={13} /> Undo
          </button>
          <button type="button" onClick={exportCampaign} style={btnStyle('rgba(16,185,129,0.18)')}>
            <Download size={13} /> Export
          </button>
        </div>
      </div>

      {statusMsg && (
        <div style={{ fontSize: '0.75rem', color: 'var(--accent-purple)' }}>{statusMsg}</div>
      )}

      {ruleset && (
        <>
          <label style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>
            RuleSet Preset ({ruleset.core_roll} · {ruleset.stakes})
            <select
              value={ruleset.id}
              onChange={(e) => selectPreset(e.target.value)}
              style={{ ...fieldStyle, marginTop: '4px' }}
            >
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.core_roll})
                </option>
              ))}
            </select>
          </label>

          <label style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>
            DM Story Model (blank = .env default)
            <input
              value={ruleset.voice?.dm_voice_model || ''}
              onChange={(e) => setRuleset({ ...ruleset, voice: { ...ruleset.voice, dm_voice_model: e.target.value } })}
              onBlur={(e) => saveVoiceField({ dm_voice_model: e.target.value.trim() })}
              placeholder="e.g. deepseek/deepseek-v4.1-flash-1214"
              style={{ ...fieldStyle, marginTop: '4px' }}
            />
          </label>

          <label style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>
            ElevenLabs TTS Model
            <select
              value={ruleset.voice?.dm_tts_model || ''}
              onChange={(e) => saveVoiceField({ dm_tts_model: e.target.value })}
              style={{ ...fieldStyle, marginTop: '4px' }}
            >
              <option value="">Default (.env)</option>
              <option value="eleven_flash_v2_5">eleven_flash_v2_5 (fast / low latency)</option>
              <option value="eleven_turbo_v2_5">eleven_turbo_v2_5 (balanced)</option>
              <option value="eleven_multilingual_v2">eleven_multilingual_v2 (rich storytelling)</option>
              <option value="eleven_v3">eleven_v3 (expressive)</option>
            </select>
          </label>

          {voices.length > 0 && (
            <label style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>
              DM Audio Voice
              <select
                value={ruleset.voice?.dm_voice_id || ''}
                onChange={(e) => saveVoiceField({ dm_voice_id: e.target.value })}
                style={{ ...fieldStyle, marginTop: '4px' }}
              >
                <option value="">Default server voice</option>
                {voices.map((v) => (
                  <option key={v.voice_id} value={v.voice_id}>{v.name}</option>
                ))}
              </select>
            </label>
          )}

          <div style={{ display: 'flex', gap: '6px' }}>
            <input
              value={patchRequest}
              onChange={(e) => setPatchRequest(e.target.value)}
              placeholder='Custom rule tweak, e.g. "skip tracking supply"'
              style={fieldStyle}
            />
            <button type="button" onClick={proposePatch} style={btnStyle()}>
              Draft
            </button>
          </div>

          {proposal && (
            <div style={{ background: 'rgba(139,92,246,0.1)', padding: '8px', borderRadius: '8px', fontSize: '0.74rem' }}>
              <pre style={{ whiteSpace: 'pre-wrap', marginBottom: '6px' }}>
                {JSON.stringify(proposal.patch, null, 2)}
              </pre>
              <div style={{ display: 'flex', gap: '6px' }}>
                <button type="button" onClick={applyProposal} style={btnStyle('rgba(16,185,129,0.28)')}>
                  Apply
                </button>
                <button type="button" onClick={() => setProposal(null)} style={btnStyle('rgba(255,255,255,0.08)')}>
                  Cancel
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {/* Dynamic Clocks */}
      <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)', fontWeight: 600 }}>Dynamic Clocks</div>
        <div style={{ display: 'flex', gap: '6px' }}>
          <input
            value={newClock}
            onChange={(e) => setNewClock(e.target.value)}
            placeholder="New threat or faction clock…"
            style={fieldStyle}
          />
          <button type="button" onClick={addClock} style={btnStyle()}>
            <Plus size={13} /> Add
          </button>
        </div>
        {clocks.map((c) => (
          <div key={c.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.76rem', gap: '6px' }}>
            <span>{c.completed ? '🔥 ' : ''}{c.label} ({c.filled}/{c.segments})</span>
            <div style={{ display: 'flex', gap: '4px' }}>
              <button type="button" onClick={() => tickClock(c.id)} style={btnStyle('rgba(239,68,68,0.2)')}>+1</button>
              <button type="button" onClick={() => deleteClock(c.id)} style={btnStyle('rgba(255,255,255,0.06)')}><Trash2 size={12} /></button>
            </div>
          </div>
        ))}
      </div>

      {/* World Lorebook */}
      <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)', fontWeight: 600 }}>World Lorebook (KGK + Qdrant)</div>
        <input
          value={loreTitle}
          onChange={(e) => setLoreTitle(e.target.value)}
          placeholder="Title (e.g. Glass Market)"
          style={fieldStyle}
        />
        <input
          value={loreKeywords}
          onChange={(e) => setLoreKeywords(e.target.value)}
          placeholder="Trigger keywords (comma-separated)"
          style={fieldStyle}
        />
        <textarea
          value={loreContent}
          onChange={(e) => setLoreContent(e.target.value)}
          placeholder="Lore fact or rule the DM should remember…"
          rows={2}
          style={{ ...fieldStyle, resize: 'vertical' }}
        />
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <label style={{ fontSize: '0.74rem', color: 'var(--text-secondary)', display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
            <input type="checkbox" checked={lorePinned} onChange={(e) => setLorePinned(e.target.checked)} />
            Always active (pinned)
          </label>
          <button type="button" onClick={addLore} style={btnStyle()}>
            <Plus size={13} /> Save Lore
          </button>
        </div>
        {lore.map((e) => (
          <div key={e.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.75rem', gap: '6px', background: 'rgba(255,255,255,0.03)', padding: '5px 8px', borderRadius: '6px' }}>
            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {e.pinned ? '📌 ' : ''}{e.title}
            </span>
            <button type="button" onClick={() => deleteLore(e.id)} style={btnStyle('rgba(255,255,255,0.06)')}><Trash2 size={12} /></button>
          </div>
        ))}
      </div>

      {/* Session Zero & Recap */}
      <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
          <button type="button" onClick={fetchRecap} style={btnStyle()}>
            <Sparkles size={13} /> Previously On…
          </button>
          {recap && <SpeakButton text={recap} voiceId={ruleset?.voice?.dm_voice_id} label="Play Recap" />}
        </div>
        {recap && <div style={{ fontSize: '0.78rem', lineHeight: 1.45, color: 'var(--text-primary)' }}>{recap}</div>}

        <div style={{ display: 'flex', gap: '6px', marginTop: '4px' }}>
          <input
            value={worldIdea}
            onChange={(e) => setWorldIdea(e.target.value)}
            placeholder="Session Zero world idea (e.g. sky-pirate noir)…"
            style={fieldStyle}
          />
          <button type="button" onClick={runSessionZero} style={btnStyle()}>
            Pitch
          </button>
        </div>
        {sessionPitch?.hooks && (
          <div style={{ fontSize: '0.75rem', display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <strong>{sessionPitch.title}</strong>
            {sessionPitch.hooks.map((h, i) => (
              <div key={i} style={{ background: 'rgba(255,255,255,0.04)', padding: '6px 8px', borderRadius: '6px' }}>
                <div><strong>{h.name}</strong>: {h.pitch}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Genre-Agnostic World Generator */}
      <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)', fontWeight: 600 }}>World Generator (Any Genre)</div>
        <input
          value={genConcept}
          onChange={(e) => setGenConcept(e.target.value)}
          placeholder="Concept (e.g. drifting space station mystery)…"
          style={fieldStyle}
        />
        <input
          value={genStyle}
          onChange={(e) => setGenStyle(e.target.value)}
          placeholder="Tone / style (optional, e.g. tense, noir, cozy)"
          style={fieldStyle}
        />
        <button type="button" onClick={runWorldGenerator} disabled={genBusy || !genConcept.trim()} style={btnStyle('rgba(16,185,129,0.22)')}>
          <Sparkles size={13} /> {genBusy ? 'Building World…' : 'Generate World & Rules'}
        </button>
        {genResult && (
          <div style={{ fontSize: '0.74rem', background: 'rgba(255,255,255,0.04)', padding: '8px', borderRadius: '6px', display: 'flex', flexDirection: 'column', gap: '3px' }}>
            <strong>{genResult.name} ({genResult.genre})</strong>
            <span style={{ color: 'var(--text-secondary)' }}>{genResult.tagline}</span>
            <span>Start: <strong>{genResult.starting_location}</strong> · Clocks: {genResult.clocks?.length || 0} · Lore: {genResult.lore_count || 0}</span>
          </div>
        )}
      </div>

      {/* Director's Notebook (Spoiler-Protected) */}
      <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <button
          type="button"
          onClick={() => {
            const next = !showDirector;
            setShowDirector(next);
            if (next) loadDirector();
          }}
          style={btnStyle('rgba(255,255,255,0.06)')}
        >
          {showDirector ? 'Hide Director Notebook' : "Peek Director's Notebook (Spoilers)"}
        </button>
        {showDirector && (
          <div style={{ fontSize: '0.74rem', background: 'rgba(255,255,255,0.03)', padding: '8px', borderRadius: '6px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
            {!directorNotes ? (
              <span style={{ color: 'var(--text-secondary)' }}>No world generated yet. Click Start Story or Generate World.</span>
            ) : (
              <>
                <div><strong>Arc:</strong> {directorNotes.current_arc || directorNotes.premise}</div>
                <div style={{ color: 'var(--text-secondary)' }}>Turn {directorNotes.turn_counter} · Last planned: {directorNotes.last_planned_turn} · Chapters: {directorNotes.chapter_summaries?.length || 0}</div>
                {directorNotes.active_threads?.length > 0 && <div><strong>Threads:</strong> {directorNotes.active_threads.join(' · ')}</div>}
                {directorNotes.chapter_summaries?.length > 0 && (
                  <div><strong>Chapters:</strong> {directorNotes.chapter_summaries[directorNotes.chapter_summaries.length - 1]}</div>
                )}
              </>
            )}
          </div>
        )}
      </div>

      {/* Diagnostics */}
      <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <div style={{ display: 'flex', gap: '6px' }}>
          <button
            type="button"
            onClick={() => {
              const next = !showDiag;
              setShowDiag(next);
              if (next) loadDiagnostics();
            }}
            style={btnStyle('rgba(255,255,255,0.06)')}
          >
            {showDiag ? 'Hide Diagnostics' : 'Diagnostics'}
          </button>
          {showDiag && (
            <button type="button" onClick={loadDiagnostics} style={btnStyle()}>Refresh</button>
          )}
          <a
            href="/api/v2/kg/view?scope=overview"
            target="_blank"
            rel="noreferrer"
            style={{ ...btnStyle('rgba(16,185,129,0.18)'), textDecoration: 'none' }}
          >
            View KG
          </a>
        </div>
        {showDiag && diag && (
          <div style={{ fontSize: '0.72rem', background: 'rgba(255,255,255,0.03)', padding: '8px', borderRadius: '6px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
              {Object.entries(diag.services || {}).map(([name, info]) => (
                <span key={name} style={{ color: info.ok ? '#34d399' : '#f87171' }}>
                  {info.ok ? '●' : '○'} {name}
                </span>
              ))}
            </div>
            <div>KG: <strong>{diag.kg?.entities}</strong> nodes / <strong>{diag.kg?.statements}</strong> edges ({diag.kg?.kgk_db_mb} MB, {diag.kg?.journal_mode})</div>
            <div>Qdrant: <code>{diag.kg?.collection}</code> · Speech: {diag.speech?.enabled ? 'ON' : 'OFF'}</div>
            <div>Director: turn {diag.director?.turn_counter} · loc: <strong>{diag.director?.current_location}</strong> · ch: {diag.director?.chapters}</div>
            <div>Ruleset: {diag.counts?.active_ruleset} · Clocks: {diag.counts?.clocks} · Lore: {diag.counts?.lore_entries}</div>
          </div>
        )}
      </div>
    </div>
  );
}
