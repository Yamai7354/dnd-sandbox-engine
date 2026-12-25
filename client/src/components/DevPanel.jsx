import React, { useState, useEffect, useCallback } from 'react';
import {
  X, Cpu, Zap, GitBranch, CheckCircle2, XCircle, Loader2, Brain,
  Activity, BookOpen, AlertTriangle, RefreshCw, Terminal,
  ChevronDown, ChevronRight, ScrollText, BarChart3,
} from 'lucide-react';

const API = '';

// ─── Routing profile metadata ─────────────────────────────────────────────────

const PROFILE_META = {
  mac:     { label: 'Mac',     color: '#22c55e',           desc: 'All inference on Mac' },
  desktop: { label: 'Desktop', color: 'var(--accent-blue)', desc: 'All inference on Desktop' },
  split:   { label: 'Split',   color: '#f59e0b',            desc: 'Story → Desktop · Logic → Mac' },
};

// Colour coding for each task type badge
const TASK_COLOR = {
  story:   { bg: 'rgba(139,92,246,0.2)', fg: '#a78bfa' },
  villain: { bg: 'rgba(239,68,68,0.2)',  fg: '#f87171' },
  logic:   { bg: 'rgba(59,130,246,0.2)', fg: '#60a5fa' },
  intent:  { bg: 'rgba(34,197,94,0.2)',  fg: '#4ade80' },
  memory:  { bg: 'rgba(245,158,11,0.2)', fg: '#fbbf24' },
};
const tc = (t) => TASK_COLOR[t] || { bg: 'rgba(255,255,255,0.08)', fg: '#888' };

// ─── Tiny shared components ───────────────────────────────────────────────────

function Dot({ ok }) {
  if (ok == null) return <span style={{ width: 8, height: 8, borderRadius: '50%', background: '#444', display: 'inline-block', flexShrink: 0 }} />;
  return ok
    ? <CheckCircle2 size={13} color="#22c55e" style={{ flexShrink: 0 }} />
    : <XCircle     size={13} color="#ef4444" style={{ flexShrink: 0 }} />;
}

function TaskBadge({ type }) {
  const { bg, fg } = tc(type);
  return (
    <span style={{
      fontSize: '0.55rem', padding: '1px 5px', borderRadius: '3px',
      background: bg, color: fg, fontWeight: 700,
      fontFamily: 'monospace', textTransform: 'uppercase', letterSpacing: '0.05em',
      flexShrink: 0,
    }}>{type}</span>
  );
}

// ─── Collapsible LLM call entry (used in Calls / Story / Logic / Errors tabs) ──

function CallEntry({ entry }) {
  const [open, setOpen] = useState(false);
  const time = entry.ts ? entry.ts.slice(11, 19) : '—';   // HH:MM:SS
  const date = entry.ts ? entry.ts.slice(0,  10) : '';

  return (
    <div style={{ borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
      {/* Summary row — always visible */}
      <button
        onClick={() => setOpen(v => !v)}
        style={{
          width: '100%', display: 'flex', alignItems: 'center', gap: '6px',
          padding: '6px 10px', background: 'none', border: 'none', cursor: 'pointer',
          textAlign: 'left',
        }}
      >
        {open
          ? <ChevronDown  size={10} color="#555" style={{ flexShrink: 0 }} />
          : <ChevronRight size={10} color="#555" style={{ flexShrink: 0 }} />}
        <TaskBadge type={entry.task_type} />
        <Dot ok={entry.ok} />
        <span style={{ flex: 1, fontSize: '0.62rem', color: 'var(--text-secondary)', fontFamily: 'monospace', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {entry.model || '—'}
        </span>
        {entry.streaming && (
          <span style={{ fontSize: '0.55rem', color: '#555', flexShrink: 0 }}>stream</span>
        )}
        <span style={{ fontSize: '0.6rem', fontFamily: 'monospace', flexShrink: 0, color: entry.ok ? '#22c55e' : '#ef4444' }}>
          {entry.duration_ms != null ? `${entry.duration_ms}ms` : '…'}
        </span>
        <span style={{ fontSize: '0.57rem', color: '#444', flexShrink: 0, minWidth: 52, textAlign: 'right' }}>{time}</span>
      </button>

      {/* Expanded detail */}
      {open && (
        <div style={{ padding: '4px 10px 10px 26px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <div style={{ fontSize: '0.58rem', color: '#555', fontFamily: 'monospace' }}>{date} {time} · id: {entry.id}</div>

          {entry.error && (
            <div style={{ padding: '6px 8px', borderRadius: '4px', background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.2)' }}>
              <div style={{ fontSize: '0.6rem', color: '#ef4444', fontFamily: 'monospace', whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>{entry.error}</div>
            </div>
          )}

          {entry.system_prompt && (
            <Section label="System prompt" mono dim>{entry.system_prompt}</Section>
          )}

          {entry.prompt && (
            <Section label="Prompt (context injected)" mono scrollable>{entry.prompt}</Section>
          )}

          {entry.response && (
            <Section label="Response" scrollable>{entry.response}</Section>
          )}
        </div>
      )}
    </div>
  );
}

// small helper for the expand sections
function Section({ label, children, mono, dim, scrollable }) {
  return (
    <div>
      <div style={{ fontSize: '0.55rem', color: '#555', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: '3px' }}>{label}</div>
      <div style={{
        fontSize: mono ? '0.6rem' : '0.65rem',
        color: dim ? '#666' : 'var(--text-secondary)',
        fontFamily: mono ? 'monospace' : 'inherit',
        lineHeight: 1.55,
        whiteSpace: 'pre-wrap',
        wordBreak: 'break-word',
        maxHeight: scrollable ? '140px' : 'none',
        overflowY: scrollable ? 'auto' : 'visible',
        background: 'rgba(255,255,255,0.02)',
        padding: '4px 6px',
        borderRadius: '4px',
        border: '1px solid rgba(255,255,255,0.04)',
      }}>
        {children}
      </div>
    </div>
  );
}

function hostFromEntry(entry) {
  const text = `${entry.prompt || ''}\n${entry.system_prompt || ''}`;
  const match = text.match(/https?:\/\/([^/\s"'`]+)/);
  return match ? match[1] : (entry.model || 'unknown');
}

function msColor(ms) {
  if (ms == null) return '#555';
  if (ms < 1500) return '#22c55e';
  if (ms < 6000) return '#f59e0b';
  return '#ef4444';
}

// ─── Tab: Router ─────────────────────────────────────────────────────────────

function ModelPicker({ role, label, accentColor, currentModel, models, busy, onSet }) {
  const [showCustom, setShowCustom] = useState(false);
  const [custom, setCustom] = useState('');

  const submit = () => {
    if (!custom.trim()) return;
    onSet(role, custom.trim());
    setCustom('');
  };

  return (
    <div style={{ marginBottom: '0.8rem' }}>
      {/* Header row */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '5px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
          <Brain size={10} color={accentColor} />
          <span style={{ fontSize: '0.6rem', color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            {label} Model
          </span>
        </div>
        <button
          onClick={() => setShowCustom(v => !v)}
          style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: '0.58rem', color: '#555' }}
        >
          {showCustom ? '← list' : 'custom id'}
        </button>
      </div>

      {/* Custom text input */}
      {showCustom ? (
        <div style={{ display: 'flex', gap: '4px' }}>
          <input
            value={custom}
            onChange={e => setCustom(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && submit()}
            placeholder={currentModel || 'model-identifier'}
            style={{
              flex: 1, padding: '5px 8px', borderRadius: '4px', fontSize: '0.65rem',
              fontFamily: 'monospace', background: 'rgba(255,255,255,0.05)',
              border: '1px solid rgba(255,255,255,0.1)', color: 'white',
            }}
          />
          <button
            onClick={submit}
            disabled={!custom.trim() || busy}
            style={{
              padding: '5px 10px', borderRadius: '4px', border: 'none', cursor: 'pointer',
              background: `${accentColor}33`, color: accentColor, fontSize: '0.68rem', fontWeight: 600,
            }}
          >
            {busy ? <Loader2 size={10} className="animate-spin" /> : 'Set'}
          </button>
        </div>

      /* Model list from LM Studio */
      ) : models === null ? (
        <div style={{ fontSize: '0.62rem', color: '#555', fontStyle: 'italic' }}>Loading models…</div>
      ) : models.length === 0 ? (
        <div style={{ fontSize: '0.62rem', color: '#555', fontStyle: 'italic' }}>
          No models returned — use "custom id" to set manually.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
          {models.map(m => {
            const isActive = m === currentModel;
            return (
              <button
                key={m}
                onClick={() => !isActive && onSet(role, m)}
                disabled={busy}
                style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                  padding: '5px 8px', borderRadius: '4px', textAlign: 'left',
                  border: `1px solid ${isActive ? accentColor + '55' : 'rgba(255,255,255,0.06)'}`,
                  background: isActive ? accentColor + '18' : 'rgba(255,255,255,0.02)',
                  cursor: isActive ? 'default' : busy ? 'not-allowed' : 'pointer',
                }}
              >
                <span style={{ fontSize: '0.63rem', fontFamily: 'monospace', color: isActive ? accentColor : 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '85%' }}>
                  {m}
                </span>
                {isActive && <span style={{ fontSize: '0.54rem', color: accentColor, padding: '1px 5px', borderRadius: '3px', border: `1px solid ${accentColor}44`, background: accentColor + '18', flexShrink: 0 }}>active</span>}
                {busy && !isActive && <Loader2 size={9} className="animate-spin" color="#555" style={{ flexShrink: 0 }} />}
              </button>
            );
          })}
        </div>
      )}

      {currentModel && (
        <div style={{ fontSize: '0.57rem', color: '#444', marginTop: '3px', fontFamily: 'monospace' }}>
          current: {currentModel}
        </div>
      )}
    </div>
  );
}

function RouterTab() {
  const [status,      setStatus]      = useState(null);
  const [avail,       setAvail]       = useState(null);  // {story:[], logic:[]}
  const [switching,   setSwitching]   = useState(null);
  const [settingRole, setSettingRole] = useState(null);
  const [testing,     setTesting]     = useState(false);
  const [testResult,  setTestResult]  = useState(null);

  const load = useCallback(async () => {
    try {
      const [s, m] = await Promise.all([
        fetch(`${API}/api/dev/llm`).then(r => r.json()),
        fetch(`${API}/api/dev/models`).then(r => r.json()).catch(() => null),
      ]);
      setStatus(s);
      setAvail(m);
    } catch {}
  }, []);

  useEffect(() => { load(); }, [load]);

  const switchProfile = async (profile) => {
    setSwitching(profile);
    setTestResult(null);
    try {
      const r = await fetch(`${API}/api/dev/llm/switch`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile }),
      });
      const d = await r.json();
      if (!d.error) { setStatus(d); setAvail(null); load(); }
    } catch {}
    setSwitching(null);
  };

  const setModel = async (role, model) => {
    setSettingRole(role);
    try {
      const r = await fetch(`${API}/api/dev/llm/model`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role, model }),
      });
      const d = await r.json();
      if (!d.error) setStatus(d);
    } catch {}
    setSettingRole(null);
  };

  const runTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const r = await fetch(`${API}/api/dev/llm/test`, { method: 'POST' });
      setTestResult(await r.json());
    } catch { setTestResult({ story: { ok: false }, logic: { ok: false } }); }
    setTesting(false);
  };

  const active = status?.active_profile;

  return (
    <div style={{ padding: '0.85rem' }}>
      {/* Active profile summary */}
      {status && (
        <div style={{ marginBottom: '0.8rem', padding: '0.6rem 0.75rem', borderRadius: '6px', background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)' }}>
          <div style={{ fontSize: '0.57rem', color: 'var(--text-secondary)', marginBottom: '3px' }}>ACTIVE</div>
          <div style={{ fontSize: '0.78rem', fontWeight: 700, color: PROFILE_META[active]?.color || 'var(--text-primary)' }}>
            {PROFILE_META[active]?.label || active}
          </div>
          <div style={{ fontSize: '0.62rem', color: 'var(--text-secondary)', marginTop: '5px', lineHeight: 1.7 }}>
            <div>Story → <span style={{ color: 'var(--text-primary)', fontFamily: 'monospace' }}>{status.story_url?.replace('/v1','')}</span></div>
            <div>Logic → <span style={{ color: 'var(--text-primary)', fontFamily: 'monospace' }}>{status.logic_url?.replace('/v1','')}</span></div>
          </div>
        </div>
      )}

      {/* Profile switcher */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '5px', marginBottom: '1rem' }}>
        {Object.entries(PROFILE_META).map(([id, meta]) => {
          const isActive = active === id;
          const isSwitching = switching === id;
          return (
            <button
              key={id}
              onClick={() => !isActive && switchProfile(id)}
              disabled={!!switching}
              style={{
                display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                padding: '7px 10px', borderRadius: '6px',
                border: `1px solid ${isActive ? meta.color + '55' : 'rgba(255,255,255,0.07)'}`,
                background: isActive ? meta.color + '11' : 'rgba(255,255,255,0.02)',
                cursor: isActive ? 'default' : switching ? 'not-allowed' : 'pointer',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                {isSwitching
                  ? <Loader2 size={11} className="animate-spin" color={meta.color} />
                  : <GitBranch size={11} color={isActive ? meta.color : '#444'} />}
                <div>
                  <div style={{ fontSize: '0.7rem', fontWeight: 600, color: isActive ? meta.color : 'var(--text-primary)' }}>{meta.label}</div>
                  <div style={{ fontSize: '0.58rem', color: 'var(--text-secondary)' }}>{meta.desc}</div>
                </div>
              </div>
              {isActive && <span style={{ fontSize: '0.54rem', color: meta.color, padding: '1px 5px', borderRadius: '4px', border: `1px solid ${meta.color}44`, background: meta.color + '11' }}>active</span>}
            </button>
          );
        })}
      </div>

      {/* Model pickers */}
      <ModelPicker
        role="story" label="Story" accentColor="var(--accent-purple)"
        currentModel={status?.story_model}
        models={avail ? (avail.story ?? []) : null}
        busy={settingRole === 'story'}
        onSet={setModel}
      />
      <ModelPicker
        role="logic" label="Logic" accentColor="var(--accent-blue)"
        currentModel={status?.logic_model}
        models={avail ? (avail.logic ?? []) : null}
        busy={settingRole === 'logic'}
        onSet={setModel}
      />

      {/* Connection test */}
      <button
        onClick={runTest} disabled={testing}
        style={{
          width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px',
          padding: '7px', borderRadius: '6px', border: '1px solid rgba(139,92,246,0.3)',
          background: 'rgba(139,92,246,0.08)', color: 'var(--accent-purple)',
          cursor: testing ? 'not-allowed' : 'pointer', fontSize: '0.7rem', fontWeight: 600,
        }}
      >
        {testing ? <Loader2 size={11} className="animate-spin" /> : <Zap size={11} />}
        {testing ? 'Pinging…' : 'Test Connection'}
      </button>

      {testResult && (
        <div style={{ display: 'flex', gap: '6px', marginTop: '6px' }}>
          {Object.entries(testResult).map(([key, r]) => (
            <div key={key} style={{ flex: 1, padding: '5px 8px', borderRadius: '5px', background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.06)', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Dot ok={r.ok} />
              <div>
                <div style={{ fontSize: '0.65rem', fontWeight: 600, color: 'var(--text-primary)', textTransform: 'capitalize' }}>{key}</div>
                <div style={{ fontSize: '0.58rem', color: r.ok ? '#22c55e' : '#ef4444' }}>{r.ok ? `${r.ms}ms` : 'unreachable'}</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ─── Tab: Processes ───────────────────────────────────────────────────────────

function ProcessesTab() {
  const [procs,   setProcs]   = useState(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try { setProcs(await fetch(`${API}/api/dev/processes`).then(r => r.json())); }
    catch { setProcs([]); }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  return (
    <div style={{ padding: '0.85rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
        <span style={{ fontSize: '0.6rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Running Processes</span>
        <button onClick={load} disabled={loading} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#555' }}>
          <RefreshCw size={11} style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }} />
        </button>
      </div>

      {procs === null ? (
        <div style={{ textAlign: 'center', padding: '2rem' }}><Loader2 size={16} className="animate-spin" color="#555" /></div>
      ) : procs.length === 0 ? (
        <div style={{ fontSize: '0.68rem', color: '#555', fontStyle: 'italic' }}>No matching processes found.</div>
      ) : (
        <div style={{ fontFamily: 'monospace' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '2.5fr 0.7fr 1fr 1fr', gap: '4px', padding: '3px 6px 5px', color: '#444', fontSize: '0.58rem', borderBottom: '1px solid rgba(255,255,255,0.05)', marginBottom: '2px' }}>
            <span>Name</span><span style={{ textAlign: 'right' }}>PID</span><span style={{ textAlign: 'right' }}>CPU%</span><span style={{ textAlign: 'right' }}>RAM</span>
          </div>
          {procs.map((p, i) => (
            <div key={i} style={{ display: 'grid', gridTemplateColumns: '2.5fr 0.7fr 1fr 1fr', gap: '4px', padding: '4px 6px', borderRadius: '3px', background: i % 2 ? 'rgba(255,255,255,0.02)' : 'transparent' }}>
              <span style={{ fontSize: '0.63rem', color: p.error ? '#ef4444' : 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {p.name}{p.error ? ` (${p.error})` : ''}
              </span>
              <span style={{ fontSize: '0.6rem', color: '#555', textAlign: 'right' }}>{p.pid ?? '—'}</span>
              <span style={{ fontSize: '0.6rem', textAlign: 'right', color: (p.cpu || 0) > 50 ? '#f59e0b' : 'var(--text-secondary)' }}>
                {p.cpu != null ? `${p.cpu}` : '—'}
              </span>
              <span style={{ fontSize: '0.6rem', color: 'var(--text-secondary)', textAlign: 'right' }}>
                {p.mem_mb != null ? `${p.mem_mb}M` : '—'}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ─── Tab: Services ────────────────────────────────────────────────────────────

function ServicesTab() {
  const [services, setServices] = useState(null);
  const [loading,  setLoading]  = useState(false);

  const load = async () => {
    setLoading(true);
    try { setServices(await fetch(`${API}/api/dev/services`).then(r => r.json())); }
    catch { setServices([]); }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  return (
    <div style={{ padding: '0.85rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.6rem' }}>
        <span style={{ fontSize: '0.6rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>Service Health</span>
        <button onClick={load} disabled={loading} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#555' }}>
          <RefreshCw size={11} style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }} />
        </button>
      </div>

      {services === null ? (
        <div style={{ textAlign: 'center', padding: '2rem' }}><Loader2 size={16} className="animate-spin" color="#555" /></div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          {services.map((s, i) => (
            <div key={i} style={{
              display: 'flex', alignItems: 'center', gap: '10px',
              padding: '8px 10px', borderRadius: '6px',
              background: s.ok ? 'rgba(34,197,94,0.04)' : 'rgba(239,68,68,0.05)',
              border: `1px solid ${s.ok ? 'rgba(34,197,94,0.15)' : 'rgba(239,68,68,0.2)'}`,
            }}>
              <Dot ok={s.ok} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: '0.72rem', fontWeight: 600, color: s.ok ? '#22c55e' : '#ef4444' }}>{s.name}</div>
                {s.url  && <div style={{ fontSize: '0.57rem', color: '#555', fontFamily: 'monospace', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{s.url}</div>}
                {s.error && <div style={{ fontSize: '0.6rem', color: '#ef4444', marginTop: '1px' }}>{s.error}</div>}
                {s.note  && <div style={{ fontSize: '0.57rem', color: '#666'  }}>{s.note}</div>}
              </div>
              {s.ms != null && (
                <span style={{ fontSize: '0.62rem', fontFamily: 'monospace', flexShrink: 0, color: s.ms < 100 ? '#22c55e' : s.ms < 500 ? '#f59e0b' : '#ef4444' }}>
                  {s.ms}ms
                </span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ─── Tab: LLM Call Log (shared by Calls / Story / Logic) ─────────────────────

function CallLogTab({ filter, emptyLabel }) {
  const [logs,    setLogs]    = useState([]);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try { setLogs(await fetch(`${API}/api/dev/logs`).then(r => r.json())); }
    catch { setLogs([]); }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const shown = filter ? logs.filter(e => filter.includes(e.task_type)) : logs;

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0.6rem 0.85rem', borderBottom: '1px solid rgba(255,255,255,0.05)', position: 'sticky', top: 0, background: 'var(--bg-glass, #111)', zIndex: 1 }}>
        <span style={{ fontSize: '0.6rem', color: 'var(--text-secondary)' }}>{shown.length} call{shown.length !== 1 ? 's' : ''}</span>
        <button onClick={load} disabled={loading} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#555' }}>
          <RefreshCw size={11} style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }} />
        </button>
      </div>
      {loading && shown.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '2rem' }}><Loader2 size={16} className="animate-spin" color="#555" /></div>
      ) : shown.length === 0 ? (
        <div style={{ padding: '2rem', textAlign: 'center', fontSize: '0.68rem', color: '#555', fontStyle: 'italic' }}>
          {emptyLabel || 'No calls recorded yet. Start playing to see logs here.'}
        </div>
      ) : (
        shown.map(e => <CallEntry key={e.id + e.ts} entry={e} />)
      )}
    </div>
  );
}

// ─── Tab: Errors ──────────────────────────────────────────────────────────────

function ErrorsTab() {
  const [errors,  setErrors]  = useState([]);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try { setErrors(await fetch(`${API}/api/dev/errors`).then(r => r.json())); }
    catch { setErrors([]); }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0.6rem 0.85rem', borderBottom: '1px solid rgba(255,255,255,0.05)', position: 'sticky', top: 0, background: 'var(--bg-glass, #111)', zIndex: 1 }}>
        <span style={{ fontSize: '0.6rem', color: errors.length > 0 ? '#ef4444' : 'var(--text-secondary)' }}>
          {errors.length} error{errors.length !== 1 ? 's' : ''}
        </span>
        <button onClick={load} disabled={loading} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#555' }}>
          <RefreshCw size={11} style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }} />
        </button>
      </div>
      {loading && errors.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '2rem' }}><Loader2 size={16} className="animate-spin" color="#555" /></div>
      ) : errors.length === 0 ? (
        <div style={{ padding: '2rem', textAlign: 'center', fontSize: '0.68rem', color: '#22c55e' }}>
          ✓ No errors.
        </div>
      ) : (
        errors.map(e => <CallEntry key={e.id + e.ts} entry={e} />)
      )}
    </div>
  );
}

// ─── Main DevPanel ────────────────────────────────────────────────────────────

function TelemetryTab() {
  const [logs, setLogs] = useState([]);
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [logData, statusData] = await Promise.all([
        fetch(`${API}/api/dev/logs`).then(r => r.json()).catch(() => []),
        fetch(`${API}/api/dev/llm`).then(r => r.json()).catch(() => null),
      ]);
      setLogs(logData);
      setStatus(statusData);
    } catch {
      setLogs([]);
      setStatus(null);
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  const completed = logs.filter(e => e.duration_ms != null);
  const maxMs = Math.max(1, ...completed.map(e => e.duration_ms || 0));
  const byHost = completed.reduce((acc, entry) => {
    const host = hostFromEntry(entry);
    acc[host] = (acc[host] || 0) + 1;
    return acc;
  }, {});
  const maxHostCount = Math.max(1, ...Object.values(byHost));
  const failed = logs.filter(e => !e.ok).slice(0, 5);

  return (
    <div style={{ padding: '0.85rem', display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <span style={{ fontSize: '0.6rem', color: 'var(--text-secondary)', textTransform: 'uppercase' }}>LLM Telemetry</span>
        <button onClick={load} disabled={loading} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#555' }}>
          <RefreshCw size={11} style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }} />
        </button>
      </div>

      {status && (
        <div style={{ padding: '0.65rem 0.75rem', borderRadius: '6px', background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)' }}>
          <div style={{ fontSize: '0.57rem', color: '#555', marginBottom: '4px' }}>CURRENT ROUTE</div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-primary)', fontWeight: 700 }}>{status.label || status.active_profile}</div>
          <div style={{ marginTop: '5px', fontSize: '0.6rem', color: 'var(--text-secondary)', lineHeight: 1.7, fontFamily: 'monospace' }}>
            <div>story: {status.story_url}</div>
            <div>logic: {status.logic_url}</div>
          </div>
        </div>
      )}

      <div style={{ padding: '0.65rem 0.75rem', borderRadius: '6px', background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.06)' }}>
        <div style={{ fontSize: '0.57rem', color: '#555', marginBottom: '8px' }}>LATENCY</div>
        {completed.length === 0 ? (
          <div style={{ fontSize: '0.65rem', color: '#555', fontStyle: 'italic' }}>No completed calls yet.</div>
        ) : (
          <div style={{ display: 'flex', gap: '3px', height: '86px', alignItems: 'flex-end' }}>
            {completed.slice(0, 32).reverse().map(entry => (
              <div
                key={`${entry.id}-${entry.ts}`}
                title={`${entry.task_type}: ${entry.duration_ms}ms`}
                style={{
                  flex: 1,
                  minWidth: '5px',
                  height: `${Math.max(5, ((entry.duration_ms || 0) / maxMs) * 82)}px`,
                  background: msColor(entry.duration_ms),
                  borderRadius: '3px 3px 0 0',
                  opacity: entry.ok ? 0.85 : 0.45,
                }}
              />
            ))}
          </div>
        )}
      </div>

      <div style={{ padding: '0.65rem 0.75rem', borderRadius: '6px', background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.06)' }}>
        <div style={{ fontSize: '0.57rem', color: '#555', marginBottom: '8px' }}>CALLS BY ENDPOINT / MODEL</div>
        {Object.keys(byHost).length === 0 ? (
          <div style={{ fontSize: '0.65rem', color: '#555', fontStyle: 'italic' }}>No calls grouped yet.</div>
        ) : (
          Object.entries(byHost).map(([host, count]) => (
            <div key={host} style={{ display: 'grid', gridTemplateColumns: '1fr 44px', gap: '8px', alignItems: 'center', marginBottom: '6px' }}>
              <div>
                <div style={{ fontSize: '0.62rem', color: 'var(--text-secondary)', fontFamily: 'monospace', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{host}</div>
                <div style={{ height: '5px', borderRadius: '3px', background: 'rgba(255,255,255,0.06)', marginTop: '3px' }}>
                  <div style={{ width: `${(count / maxHostCount) * 100}%`, height: '100%', borderRadius: '3px', background: 'var(--accent-purple)' }} />
                </div>
              </div>
              <div style={{ fontSize: '0.65rem', color: 'var(--text-primary)', textAlign: 'right', fontFamily: 'monospace' }}>{count}</div>
            </div>
          ))
        )}
      </div>

      {failed.length > 0 && (
        <div style={{ padding: '0.65rem 0.75rem', borderRadius: '6px', background: 'rgba(239,68,68,0.05)', border: '1px solid rgba(239,68,68,0.18)' }}>
          <div style={{ fontSize: '0.57rem', color: '#ef4444', marginBottom: '8px' }}>RECENT FAILURES</div>
          {failed.map(entry => (
            <div key={`${entry.id}-${entry.ts}`} style={{ fontSize: '0.6rem', color: 'var(--text-secondary)', marginBottom: '5px' }}>
              <span style={{ color: '#ef4444', fontFamily: 'monospace' }}>{entry.task_type}</span> {entry.error || 'failed'}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const TABS = [
  { id: 'router',   Icon: GitBranch,     label: 'Router'    },
  { id: 'telemetry', Icon: BarChart3,     label: 'Telemetry' },
  { id: 'procs',    Icon: Terminal,      label: 'Processes' },
  { id: 'services', Icon: Activity,      label: 'Services'  },
  { id: 'calls',    Icon: ScrollText,    label: 'All Calls' },
  { id: 'story',    Icon: BookOpen,      label: 'Story'     },
  { id: 'logic',    Icon: Brain,         label: 'Logic'     },
  { id: 'errors',   Icon: AlertTriangle, label: 'Errors'    },
];

export default function DevPanel({ onClose }) {
  const [tab, setTab] = useState('router');

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 500,
      background: 'rgba(0,0,0,0.65)', display: 'flex', alignItems: 'center', justifyContent: 'center',
      padding: '1rem',
    }}>
      <div className="glass-panel" style={{
        width: '100%', maxWidth: '820px', maxHeight: '88vh',
        display: 'flex', flexDirection: 'column', overflow: 'hidden',
      }}>

        {/* ── Header ── */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0.85rem 1rem 0', flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Cpu size={14} color="var(--accent-purple)" />
            <span style={{ fontSize: '0.82rem', fontWeight: 700, color: 'var(--text-primary)' }}>Dev Console</span>
            <span style={{ fontSize: '0.56rem', padding: '1px 6px', borderRadius: '8px', background: 'rgba(139,92,246,0.15)', color: 'var(--accent-purple)', border: '1px solid rgba(139,92,246,0.3)' }}>DEV</span>
          </div>
          <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#555', padding: '2px' }}>
            <X size={14} />
          </button>
        </div>

        {/* ── Tab bar ── */}
        <div style={{ display: 'flex', gap: '1px', padding: '0.55rem 0.75rem 0', borderBottom: '1px solid rgba(255,255,255,0.07)', flexShrink: 0, overflowX: 'auto' }}>
          {TABS.map(({ id, Icon, label }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                onClick={() => setTab(id)}
                style={{
                  display: 'flex', alignItems: 'center', gap: '5px',
                  padding: '5px 11px 7px', border: 'none', cursor: 'pointer',
                  background: active ? 'rgba(139,92,246,0.12)' : 'transparent',
                  color: active ? 'var(--accent-purple)' : 'var(--text-secondary)',
                  fontSize: '0.68rem', fontWeight: active ? 700 : 400,
                  whiteSpace: 'nowrap', borderRadius: '4px 4px 0 0',
                  borderBottom: `2px solid ${active ? 'var(--accent-purple)' : 'transparent'}`,
                  transition: 'color 0.15s, background 0.15s',
                }}
              >
                <Icon size={11} />
                {label}
              </button>
            );
          })}
        </div>

        {/* ── Tab content ── */}
        <div style={{ flex: 1, overflowY: 'auto', minHeight: 0 }}>
          {tab === 'router'   && <RouterTab />}
          {tab === 'telemetry' && <TelemetryTab />}
          {tab === 'procs'    && <ProcessesTab />}
          {tab === 'services' && <ServicesTab />}
          {tab === 'calls'    && <CallLogTab filter={null} />}
          {tab === 'story'    && <CallLogTab filter={['story', 'villain']} emptyLabel="No story calls yet — send a message to the DM first." />}
          {tab === 'logic'    && <CallLogTab filter={['logic', 'intent', 'memory']} emptyLabel="No logic calls yet — send a message to the DM first." />}
          {tab === 'errors'   && <ErrorsTab />}
        </div>

        {/* ── Footer ── */}
        <div style={{ padding: '0.35rem 1rem', borderTop: '1px solid rgba(255,255,255,0.05)', fontSize: '0.54rem', color: '#3a3a3a', textAlign: 'center', flexShrink: 0 }}>
          Ctrl+Shift+D to toggle · all changes apply immediately
        </div>
      </div>
    </div>
  );
}
