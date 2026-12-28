import React, { useEffect, useState, useCallback } from 'react';
import './diagnostics.css';
import ArchitectureInspector from './ArchitectureInspector';
import { WorldObserver, CognitionObserver } from './IntelligenceDiagnostics';

const TABS = [
  { id: 'overview', label: 'Overview & Trends' },
  { id: 'world', label: 'World Observatory' },
  { id: 'cognition', label: 'Cognition Lab' },
  { id: 'kg', label: 'Knowledge Graph & DBs' },
  { id: 'agents', label: 'Agents & Governance' },
  { id: 'traces', label: 'Traces & LLM Calls' },
  { id: 'runtime', label: 'Runtime & API' },
  { id: 'map', label: 'System Map' },
  { id: 'architecture', label: 'Execution Inspector' },
];

function LatencyChart({ series }) {
  if (!series || series.length === 0) {
    return <div className="diag-empty">No traces recorded yet. Play a turn, wait, travel, or resolve an encounter.</div>;
  }
  const width = 520;
  const height = 140;
  const pad = 16;
  const maxVal = Math.max(10, ...series.map(d => Number(d.duration_ms) || 0));
  const stepX = series.length > 1 ? (width - pad * 2) / (series.length - 1) : 0;

  const pts = series.map((d, i) => {
    const x = pad + i * stepX;
    const y = height - pad - ((Number(d.duration_ms) || 0) / maxVal) * (height - pad * 2);
    return { x, y, d };
  });
  const line = pts.map(p => `${p.x},${p.y}`).join(' ');
  const area = `${pad},${height - pad} ${line} ${pts[pts.length - 1].x},${height - pad}`;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} role="img" aria-label="Latency sparkline">
      <line x1={pad} y1={height - pad} x2={width - pad} y2={height - pad} stroke="#232838" />
      <line x1={pad} y1={pad} x2={width - pad} y2={pad} stroke="#171b26" strokeDasharray="3 3" />
      <text x={pad} y={12} fill="#8b93a7" fontSize="10">{Math.round(maxVal)} ms max</text>
      <polygon points={area} fill="rgba(255,30,122,0.14)" />
      <polyline fill="none" stroke="#ff1e7a" strokeWidth="2" points={line} />
      {pts.map(p => (
        <circle
          key={p.d.id}
          cx={p.x}
          cy={p.y}
          r={p.d.truncated || p.d.status === 'failed' ? 4 : 2.5}
          fill={p.d.status === 'failed' ? '#f43f5e' : p.d.truncated ? '#fbbf24' : '#2dd4bf'}
        >
          <title>{`${p.d.label} — ${p.d.duration_ms} ms (${p.d.status}${p.d.truncated ? ', truncated' : ''})`}</title>
        </circle>
      ))}
    </svg>
  );
}

function TimeSeriesChart({ series }) {
  if (!series || series.length === 0) {
    return <div className="diag-empty">No time-bucketed history in this window yet.</div>;
  }
  const width = 560;
  const height = 150;
  const pad = 20;
  const maxTraces = Math.max(1, ...series.map(d => d.traces + d.llm_calls));
  const barW = Math.max(6, Math.floor((width - pad * 2) / series.length) - 4);

  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} role="img" aria-label="Statistics over time">
      <line x1={pad} y1={height - pad} x2={width - pad} y2={height - pad} stroke="#232838" />
      <text x={pad} y={12} fill="#8b93a7" fontSize="10">Traces + LLM calls per bucket (max {maxTraces})</text>
      {series.map((d, i) => {
        const total = d.traces + d.llm_calls;
        const h = Math.max(2, (total / maxTraces) * (height - pad * 2));
        const x = pad + i * ((width - pad * 2) / series.length) + 2;
        const y = height - pad - h;
        const color = d.failed > 0 ? '#f43f5e' : d.truncated > 0 ? '#fbbf24' : '#ff1e7a';
        return (
          <g key={d.bucket}>
            <rect x={x} y={y} width={barW} height={h} rx="2" fill={color} opacity="0.88">
              <title>{`${d.bucket} | traces=${d.traces}, llm=${d.llm_calls}, failed=${d.failed}, truncated=${d.truncated}, avg=${d.avg_ms}ms, tokens=${d.prompt_tokens}/${d.completion_tokens}`}</title>
            </rect>
          </g>
        );
      })}
    </svg>
  );
}

function BarBreakdown({ items, colorFn }) {
  if (!items || items.length === 0) return <div className="diag-empty">No data yet.</div>;
  const max = Math.max(1, ...items.map(i => i.value));
  return (
    <div>
      {items.map(item => (
        <div className="diag-bar-row" key={item.label}>
          <span title={item.label}>{item.label}</span>
          <div className="diag-bar-track">
            <div
              className={`diag-bar-fill ${colorFn ? colorFn(item.label) : ''}`}
              style={{ width: `${Math.max(2, Math.round((item.value / max) * 100))}%` }}
            />
          </div>
          <span style={{ textAlign: 'right', color: '#8b949e' }}>{item.display ?? item.value}</span>
        </div>
      ))}
    </div>
  );
}

function DbCard({ title, info, extra }) {
  return (
    <div className="diag-card">
      <h3>
        <span className={`diag-dot ${info?.exists ? 'ok' : 'err'}`} />
        {title}
      </h3>
      <div className="diag-kv">
        <span className="diag-kv-k">Path</span><code>{info?.path || '—'}</code>
        <span className="diag-kv-k">Size</span><span>{info?.size_mb ?? 0} MB</span>
        <span className="diag-kv-k">Journal</span><span>{info?.journal_mode || 'unknown'}</span>
        {Object.entries(info?.tables || {}).map(([tbl, count]) => (
          <React.Fragment key={tbl}>
            <span className="diag-kv-k">{tbl}</span><span>{count ?? '—'} rows</span>
          </React.Fragment>
        ))}
        {extra}
      </div>
      {info?.error && <div className="diag-error-banner" style={{ marginTop: 8 }}>{info.error}</div>}
    </div>
  );
}

export default function DiagnosticsPanel({ onExit }) {
  const [tab, setTab] = useState('overview');
  const [data, setData] = useState(null);
  const [sys, setSys] = useState(null);
  const [architecture, setArchitecture] = useState(null);
  const [architectureError, setArchitectureError] = useState('');
  const [error, setError] = useState('');
  const [pollMs, setPollMs] = useState(5000);
  const [timeWindow, setTimeWindow] = useState('7d');
  const [bucket, setBucket] = useState('hour');
  const [selectedTrace, setSelectedTrace] = useState(null);
  const [token, setToken] = useState(() => {
    try { return window.localStorage.getItem('noesis_diag_token') || ''; } catch { return ''; }
  });
  const updateToken = (val) => {
    setToken(val);
    try {
      if (val) window.localStorage.setItem('noesis_diag_token', val);
      else window.localStorage.removeItem('noesis_diag_token');
    } catch {}
  };
  const [kgScope, setKgScope] = useState('overview');
  const [kgLimit, setKgLimit] = useState(300);
  const [kgQuery, setKgQuery] = useState('');
  const [kgRefresh, setKgRefresh] = useState(0);
  const [routeFilter, setRouteFilter] = useState('');
  const [mapNode, setMapNode] = useState('');

  const fetchAll = useCallback(async () => {
    try {
      const headers = token ? { 'X-DND-Token': token } : {};
      const [aRes, sRes, archRes] = await Promise.all([
        fetch(`/api/v2/diagnostics/analytics?limit=60&window=${timeWindow}&bucket=${bucket}`, { headers }),
        fetch('/api/v2/diagnostics/system', { headers }),
        tab === 'architecture' ? fetch('/api/v2/diagnostics/architecture', { headers }) : Promise.resolve(null),
      ]);
      if (!aRes.ok) {
        const body = await aRes.json().catch(() => ({}));
        setError(`HTTP ${aRes.status}: ${body.detail || aRes.statusText}`);
        return;
      }
      setData(await aRes.json());
      if (sRes.ok) setSys(await sRes.json());
      if (archRes) {
        if (archRes.ok) { setArchitecture(await archRes.json()); setArchitectureError(''); }
        else { setArchitecture(null); setArchitectureError(`HTTP ${archRes.status}: ${archRes.statusText}`); }
      }
      setError('');
    } catch (e) {
      setError(String(e));
    }
  }, [token, timeWindow, bucket, tab]);

  useEffect(() => {
    fetchAll();
    if (pollMs <= 0) return undefined;
    const id = setInterval(() => {
      if (!document.hidden) fetchAll();
    }, pollMs);
    const onVis = () => {
      if (!document.hidden) fetchAll();
    };
    document.addEventListener('visibilitychange', onVis);
    return () => {
      clearInterval(id);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [fetchAll, pollMs]);

  const clearTraces = async () => {
    const headers = token ? { 'X-DND-Token': token } : {};
    await fetch('/api/v2/diagnostics/clear', { method: 'POST', headers });
    setSelectedTrace(null);
    fetchAll();
  };

  const a = data?.analytics;
  const g = data?.governance;
  const cognition = a?.world_intelligence?.cognition;
  const ticks = a?.world_intelligence?.world_ticks;
  const rt = sys?.runtime;
  const dbs = sys?.databases;
  const agents = sys?.agents;
  const mapDetails = {
    ui: { title: 'Player surface', text: 'Player requests and committed gameplay traces.', target: 'traces', values: { Traces: a?.total_traces } },
    api: { title: 'FastAPI', text: 'Mounted endpoints and runtime state.', target: 'runtime', values: { Routes: rt?.route_count, Revision: rt?.revision } },
    model: { title: 'ModelRouter', text: 'Inference usage, latency, errors and finish reasons.', target: 'traces', values: { Calls: a?.total_llm_calls, Failed: a?.failed_calls, Truncated: a?.truncated_calls } },
    scheduler: { title: 'Bounded event dispatcher', text: 'Scheduled jobs, agent activation and backlog.', target: 'agents', values: { Deferred: g?.jobs_deferred, Shadow: g?.jobs_shadow, Selected: cognition?.selected } },
    mar: { title: 'MAR contracts & policy', text: 'Agent capability switches, requests and policy outcomes.', target: 'agents', values: { Mode: agents?.switches?.mode, Rejections: g?.receipts_rejected } },
    gateway: { title: 'Transaction gateway', text: 'Proposal receipts and pending knowledge projections.', target: 'agents', values: { Committed: g?.receipts_committed, Rejected: g?.receipts_rejected, Pending: g?.outbox_pending } },
    canon: { title: 'Canonical world state', text: 'Locations, events, off-screen operations, quests and clocks.', target: 'world', values: { 'World time (min)': rt?.world_time, NPCs: rt?.npc_count, Quests: rt?.quest_count } },
    kgk: { title: 'Knowledge graph', text: 'Inspect the graph, entities, statements and database details.', target: 'kg', values: { Entities: dbs?.kgk_db?.tables?.entities, Statements: dbs?.kgk_db?.tables?.statements } },
    observer: { title: 'Diagnostics observer', text: 'Persisted measurements, trends and call traces.', target: 'overview', values: { Traces: a?.total_traces, 'Database MB': dbs?.diagnostics_db?.size_mb } },
    cognition: { title: 'Actor cognition', text: 'Individual pressure, needs, reasoning and retained record history.', target: 'cognition', values: { 'Pressure samples': cognition?.pressure_samples, 'Mean pressure': cognition?.pressure_avg } },
  };
  const nodeProps = id => ({ role: 'button', tabIndex: 0, 'aria-pressed': mapNode === id, onClick: () => setMapNode(id), onKeyDown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setMapNode(id); } } });

  const finishItems = a ? Object.entries(a.finish_reason_counts || {}).map(([label, value]) => ({ label, value })) : [];
  const govItems = a ? Object.entries(a.governance_totals || {}).map(([label, value]) => ({ label, value })) : [];
  const stageItems = (a?.stage_timings || []).map(s => ({ label: s.anchor, value: s.avg_ms, display: `${s.avg_ms}ms` }));
  const filteredRoutes = (sys?.api_routes || []).filter(r =>
    !routeFilter || r.path.toLowerCase().includes(routeFilter.toLowerCase()) || r.name.toLowerCase().includes(routeFilter.toLowerCase())
  );

  const kgIframeUrl = `/api/v2/kg/view?scope=${encodeURIComponent(kgScope)}&limit=${kgLimit}&q=${encodeURIComponent(kgQuery)}${token ? `&token=${encodeURIComponent(token)}` : ''}&_r=${kgRefresh}`;

  return (
    <div className="diag-shell">
      <header className="diag-topbar">
        <div className="diag-topbar-left">
          <span className="diag-brand-badge">NOESIS</span>
          <span className="diag-mode-tag">DIAGNOSTICS</span>
        </div>

        <nav className="diag-tabs" aria-label="Diagnostics sections">
          {TABS.map(t => (
            <button key={t.id} type="button" className={`diag-tab ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)}>
              {t.label}
            </button>
          ))}
        </nav>

        <div className="diag-topbar-right">
          <input className="diag-select" style={{ width: 120 }} type="password" placeholder="Remote token" value={token} onChange={e => updateToken(e.target.value)} />
          <select className="diag-select" value={timeWindow} onChange={e => setTimeWindow(e.target.value)}>
            <option value="24h">24h</option>
            <option value="7d">7d</option>
            <option value="30d">30d</option>
            <option value="all">All</option>
          </select>
          <select className="diag-select" value={bucket} onChange={e => setBucket(e.target.value)}>
            <option value="hour">Hour</option>
            <option value="day">Day</option>
          </select>
          <select className="diag-select" value={pollMs} onChange={e => setPollMs(Number(e.target.value))}>
            <option value={1500}>1.5s</option>
            <option value={2500}>2.5s</option>
            <option value={5000}>5s</option>
            <option value={0}>Paused</option>
          </select>
          <button type="button" className="diag-btn" onClick={fetchAll}>Refresh</button>
          <button type="button" className="diag-btn danger" onClick={clearTraces}>Clear</button>
          {onExit && <button type="button" className="diag-btn" onClick={onExit}>Exit</button>}
        </div>
      </header>

      <main className="diag-body">
      {error && <div className="diag-error-banner">{error}</div>}

      {tab === 'architecture' && <ArchitectureInspector snapshot={architecture} error={architectureError} token={token} onRefresh={fetchAll}/>}
      {tab === 'overview' && (
        <>
          <section className="diag-kpis">
            <div className="diag-kpi"><div className="diag-kpi-label">Total Traces</div><div className="diag-kpi-val">{a?.total_traces ?? '—'}</div></div>
            <div className="diag-kpi"><div className="diag-kpi-label">LLM Calls</div><div className="diag-kpi-val">{a?.total_llm_calls ?? '—'}</div></div>
            <div className="diag-kpi"><div className="diag-kpi-label">Truncated (length)</div><div className={`diag-kpi-val ${(a?.truncated_calls || 0) > 0 ? 'warn' : 'ok'}`}>{a?.truncated_calls ?? '—'}</div></div>
            <div className="diag-kpi"><div className="diag-kpi-label">Failed Calls</div><div className={`diag-kpi-val ${(a?.failed_calls || 0) > 0 ? 'err' : 'ok'}`}>{a?.failed_calls ?? '—'}</div></div>
            <div className="diag-kpi"><div className="diag-kpi-label">Revision / Branch</div><div className="diag-kpi-val">{g ? `r${g.revision} / b${g.branch_generation}` : '—'}</div></div>
            <div className="diag-kpi"><div className="diag-kpi-label">Outbox Pending / Failed</div><div className={`diag-kpi-val ${(g?.outbox_failed || 0) > 0 ? 'err' : 'ok'}`}>{g ? `${g.outbox_pending} / ${g.outbox_failed}` : '—'}</div></div>
          </section>

          <section className="diag-grid">
            <div className="diag-card"><h3>End-to-End Trace Latency (ms)</h3><LatencyChart series={a?.latency_series} /></div>
            <div className="diag-card"><h3>LLM Finish Reasons</h3><BarBreakdown items={finishItems} colorFn={lbl => (lbl === 'stop' ? 'ok' : lbl === 'length' ? 'warn' : lbl === 'error' ? 'err' : 'purple')} /></div>
            <div className="diag-card"><h3>Governance Proposal &amp; Outbox Totals</h3><BarBreakdown items={govItems} colorFn={lbl => (lbl === 'committed' || lbl === 'projected' ? 'ok' : lbl === 'rejected' ? 'err' : 'warn')} /></div>
            <div className="diag-card"><h3>Stage Timing Averages</h3><BarBreakdown items={stageItems} colorFn={() => 'purple'} /></div>
          </section>

          <section className="diag-grid">
            <div className="diag-card">
              <h3>Cognitive Pressure &amp; Reasoning</h3>
              {cognition?.dispatches ? <>
                <p>Pressure (0–1): avg {cognition.pressure_avg ?? '—'} · min {cognition.pressure_min ?? '—'} · max {cognition.pressure_max ?? '—'} ({cognition.pressure_samples} evaluations)</p>
                <BarBreakdown items={Object.entries(cognition.tiers || {}).map(([label, value]) => ({ label, value }))} colorFn={() => 'purple'} />
                <BarBreakdown items={[
                  { label: 'Deterministic decisions', value: cognition.deterministic_decisions },
                  { label: 'Model decisions', value: cognition.model_decisions },
                  { label: 'New evidence evaluations', value: cognition.new_evidence_samples },
                  { label: 'Actor proposals committed', value: cognition.actor_proposals_committed },
                  { label: 'Domain proposals committed', value: cognition.domain_proposals_committed },
                  { label: 'Jobs enqueued', value: cognition.enqueued },
                  { label: 'Jobs selected', value: cognition.selected },
                ]} colorFn={() => 'ok'} />
              </> : <p>No cognitive dispatch measurements in this window yet.</p>}
            </div>
            <div className="diag-card">
              <h3>World Simulation</h3>
              {ticks?.ticks ? <>
                <p>{ticks.ticks} committed ticks · {ticks.minutes} simulated minutes</p>
                <BarBreakdown items={Object.entries(ticks).filter(([label]) => !['ticks', 'minutes'].includes(label)).map(([label, value]) => ({ label: ({actors_processed:'baseline actors processed', factions_progressed:'baseline factions progressed'}[label] || label.replaceAll('_', ' ')), value }))} colorFn={() => 'ok'} />
              </> : <p>No world ticks recorded in this window yet.</p>}
            </div>
          </section>

          <section className="diag-card">
            <h3>Statistics Over Time ({a?.window || timeWindow}, by {a?.bucket || bucket})</h3>
            <TimeSeriesChart series={a?.time_series} />
            {!!a?.time_series?.length && (
              <table className="diag-table" style={{ marginTop: 10 }}>
                <thead><tr><th>Bucket (UTC)</th><th>Traces</th><th>LLM Calls</th><th>Failed / Trunc</th><th>Avg / Max ms</th><th>Tokens (P/C)</th><th>Gov (C/R/P)</th></tr></thead>
                <tbody>
                  {a.time_series.slice(-12).reverse().map(row => (
                    <tr key={row.bucket}>
                      <td><code>{row.bucket}</code></td><td>{row.traces}</td><td>{row.llm_calls}</td>
                      <td>{row.failed} / {row.truncated}</td><td>{row.avg_ms} / {row.max_ms}</td>
                      <td>{row.prompt_tokens} / {row.completion_tokens}</td>
                      <td>{row.gov_committed} / {row.gov_rejected} / {row.gov_projected}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}

      {tab === 'world' && <WorldObserver world={sys?.world_observer} />}
      {tab === 'cognition' && <CognitionObserver analytics={a} world={sys?.world_observer} actors={agents?.actors} />}

      {tab === 'kg' && (
        <>
          <section className="diag-grid">
            <DbCard title="Storyline DB (dnd_state.db)" info={dbs?.state_db} />
            <DbCard
              title="Knowledge Graph DB (kgk.db)"
              info={dbs?.kgk_db}
              extra={
                <>
                  <span className="diag-kv-k">graph.json</span><span>{dbs?.kgk_db?.graph_json_mb ?? 0} MB</span>
                  <span className="diag-kv-k">Qdrant col</span><code>{dbs?.kgk_db?.collection || '—'}</code>
                </>
              }
            />
            <DbCard title="Diagnostics DB (diagnostics.db)" info={dbs?.diagnostics_db} />
          </section>

          <section className="diag-card">
            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 12 }}>
              <h3 style={{ margin: 0 }}>Interactive Knowledge Graph (D&amp;D KGK / PyVis)</h3>
              <div className="diag-controls">
                <select className="diag-select" value={kgScope} onChange={e => setKgScope(e.target.value)}>
                  <option value="overview">Overview</option>
                  <option value="world">World</option>
                  <option value="campaign">Campaign</option>
                  <option value="catalog">Catalog</option>
                </select>
                <input className="diag-select" placeholder="Search node…" value={kgQuery} onChange={e => setKgQuery(e.target.value)} />
                <select className="diag-select" value={kgLimit} onChange={e => setKgLimit(Number(e.target.value))}>
                  <option value={150}>150 nodes</option>
                  <option value={300}>300 nodes</option>
                  <option value={600}>600 nodes</option>
                </select>
                <button type="button" className="diag-btn" onClick={() => setKgRefresh(r => r + 1)}>Reload Graph</button>
              </div>
            </div>
            <iframe key={kgIframeUrl} title="D&D Knowledge Graph" src={kgIframeUrl} className="diag-kg-frame" />
            {sys?.kg_stats && (
              <pre className="diag-pre" style={{ marginTop: 10 }}>{JSON.stringify(sys.kg_stats, null, 2)}</pre>
            )}
          </section>
        </>
      )}

      {tab === 'agents' && (
        <>
          <section className="diag-card" style={{ marginBottom: 16 }}>
            <h3>Governance Switches &amp; Budgets</h3>
            <pre className="diag-pre">{JSON.stringify(agents?.switches || g?.switches || {}, null, 2)}</pre>
          </section>

          <section className="diag-grid">
            <div className="diag-card">
              <h3>Actor Cognition Profiles ({agents?.actors?.length || 0})</h3>
              {!agents?.actors?.length ? <div className="diag-empty">No actor profiles migrated yet.</div> : (
                <table className="diag-table">
                  <thead><tr><th>Actor</th><th>Kind</th><th>Tier</th><th>Beliefs</th><th>Goals</th></tr></thead>
                  <tbody>
                    {agents.actors.map(ac => (
                      <tr key={ac.actor_id}>
                        <td><code>{ac.actor_id}</code></td><td>{ac.kind}</td>
                        <td><span className="diag-pill ok">{ac.tier}</span></td>
                        <td>{ac.current_beliefs} / {ac.belief_count}</td>
                        <td>{(ac.goals || []).join(', ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div className="diag-card">
              <h3>Scheduled Jobs ({agents?.jobs?.length || 0})</h3>
              {!agents?.jobs?.length ? <div className="diag-empty">No scheduled jobs recorded.</div> : (
                <table className="diag-table">
                  <thead><tr><th>Agent</th><th>Role</th><th>Status</th><th>Age</th><th>Reason</th></tr></thead>
                  <tbody>
                    {agents.jobs.slice(0, 20).map(j => (
                      <tr key={j.job_id}>
                        <td><code>{j.agent_id}</code></td><td>{j.role}</td>
                        <td><span className={`diag-pill ${j.status === 'deferred' || j.status === 'shadow_logged' ? 'warning' : 'ok'}`}>{j.status}</span></td>
                        <td>{j.age_turns}</td><td>{j.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </section>

          <section className="diag-grid">
            <div className="diag-card">
              <h3>Proposal Receipts ({agents?.receipts?.length || 0})</h3>
              {!agents?.receipts?.length ? <div className="diag-empty">No proposal receipts yet.</div> : (
                <table className="diag-table">
                  <thead><tr><th>ID</th><th>Role / Cmd</th><th>Target</th><th>Status</th><th>Reason</th></tr></thead>
                  <tbody>
                    {agents.receipts.slice(0, 25).map(r => (
                      <tr key={r.proposal_id}>
                        <td><code>{r.proposal_id}</code></td><td>{r.role}<br />{r.command}</td>
                        <td><code>{r.target_id}</code></td>
                        <td><span className={`diag-pill ${r.status === 'committed' ? 'ok' : 'failed'}`}>{r.status}</span></td>
                        <td>{r.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div className="diag-card">
              <h3>Durable Projection Outbox ({agents?.outbox?.length || 0})</h3>
              {!agents?.outbox?.length ? <div className="diag-empty">Outbox empty.</div> : (
                <table className="diag-table">
                  <thead><tr><th>Outbox ID</th><th>Namespace</th><th>Predicate</th><th>Status</th><th>Attempts / Error</th></tr></thead>
                  <tbody>
                    {agents.outbox.slice(0, 25).map(o => (
                      <tr key={o.outbox_id}>
                        <td><code>{o.outbox_id}</code></td><td><code>{o.target_namespace}</code></td><td>{o.predicate}</td>
                        <td><span className={`diag-pill ${o.status === 'projected' ? 'ok' : o.status === 'failed' ? 'failed' : 'warning'}`}>{o.status}</span></td>
                        <td>{o.attempts} {o.last_error ? `— ${o.last_error}` : ''}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </section>
        </>
      )}

      {tab === 'traces' && (
        <>
          <section className="diag-card" style={{ marginBottom: 18 }}>
            <h3>End-to-End Traces (click a row to inspect pinned anchors)</h3>
            {!data?.traces?.length ? <div className="diag-empty">No traces yet.</div> : (
              <table className="diag-table">
                <thead><tr><th>Trace</th><th>Label</th><th>Status</th><th>Finish</th><th>Duration</th><th>Anchors</th></tr></thead>
                <tbody>
                  {data.traces.map(t => (
                    <tr key={t.trace_id} className="clickable" onClick={() => setSelectedTrace(selectedTrace?.trace_id === t.trace_id ? null : t)}>
                      <td><code>{t.trace_id}</code></td><td>{t.label}</td>
                      <td><span className={`diag-pill ${t.status}`}>{t.status}{t.truncated ? ' (cut off)' : ''}</span></td>
                      <td>{t.finish_reason || '—'}</td><td>{t.duration_ms != null ? `${t.duration_ms} ms` : '—'}</td>
                      <td>{t.anchors?.length || 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {selectedTrace && (
              <div className="diag-anchor-list">
                <strong>Trace {selectedTrace.trace_id} — Pinned Anchors</strong>
                {selectedTrace.error && <div className="diag-error-banner" style={{ marginTop: 8 }}>{selectedTrace.error}</div>}
                {(selectedTrace.anchors || []).map((anchor,i)=><details className="intel-entry" key={`${anchor.anchor}-${i}`}><summary><strong>{anchor.anchor.replaceAll('_',' ')}</strong> · <span className={`diag-pill ${anchor.status}`}>{anchor.status}</span> · {anchor.duration_ms == null ? '—' : `${anchor.duration_ms}ms`}</summary>{anchor.reason&&<p>{anchor.reason}</p>}<pre className="diag-pre">{JSON.stringify(anchor.detail || {}, null, 2)}</pre></details>)}
              </div>
            )}
          </section>

          <section className="diag-card">
            <h3>Inference breakdown by task &amp; model</h3>
            {a?.model_breakdown?.length ? <table className="diag-table"><thead><tr><th>Task / Model</th><th>Calls</th><th>Errors / Trimmed</th><th>Known tokens P/C</th><th>Unknown usage</th><th>Avg / P95 ms</th></tr></thead><tbody>{a.model_breakdown.map(r=><tr key={`${r.task}:${r.model}`}><td><strong>{r.task}</strong><br/>{r.model}</td><td>{r.calls}</td><td>{r.errors} / {r.truncated}</td><td>{r.prompt_tokens} / {r.completion_tokens}</td><td>{r.unknown_usage}</td><td>{r.avg_ms ?? '—'} / {r.p95_ms ?? '—'}</td></tr>)}</tbody></table> : <p className="intel-note">No inference calls recorded.</p>}
          </section>
          <section className="diag-card">
            <h3>Recent LLM Calls (finish_reason, tokens, TTFT, errors)</h3>
            {!data?.llm_calls?.length ? <div className="diag-empty">No LLM calls recorded yet.</div> : (
              <table className="diag-table">
                <thead><tr><th>Time</th><th>Task / Model</th><th>Finish</th><th>Tokens (P/C)</th><th>Max</th><th>TTFT / Total</th><th>Error</th></tr></thead>
                <tbody>
                  {data.llm_calls.map(c => (
                    <tr key={c.id}>
                      <td>{c.ts}</td>
                      <td><strong>{c.task_type}</strong><br /><span style={{ color: '#8b949e' }}>{c.model}</span></td>
                      <td><span className={`diag-pill ${c.truncated ? 'truncated' : c.ok ? 'ok' : 'failed'}`}>{c.finish_reason || (c.ok ? 'ok' : 'error')}</span></td>
                      <td>{c.prompt_tokens ?? '?'} / {c.completion_tokens ?? '?'}</td><td>{c.max_tokens ?? '—'}</td>
                      <td>{c.ttft_ms != null ? `${c.ttft_ms}ms / ` : ''}{c.duration_ms ?? '?'}ms</td>
                      <td style={{ color: '#ff7b72', maxWidth: 260 }}>{c.error || ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}

      {tab === 'runtime' && (
        <>
          <section className="diag-service-grid">
            {Object.entries(sys?.services || {}).map(([name, s]) => (
              <div className="diag-service" key={name}>
                <div><span className={`diag-dot ${s.ok ? 'ok' : 'err'}`} /><strong>{name}</strong></div>
                <div style={{ color: '#8b949e', marginTop: 4 }}>{s.url}</div>
                <div style={{ marginTop: 4 }}>{s.ok ? `HTTP ${s.status}` : `Offline (${s.error || 'err'})`}</div>
              </div>
            ))}
          </section>

          <section className="diag-grid">
            <div className="diag-card">
              <h3>Runtime State</h3>
              <div className="diag-kv">
                <span className="diag-kv-k">Python</span><span>{rt?.python || '—'}</span>
                <span className="diag-kv-k">Platform</span><span>{rt?.platform || '—'}</span>
                <span className="diag-kv-k">PID</span><span>{rt?.pid || '—'}</span>
                <span className="diag-kv-k">Campaign / World</span><code>{rt ? `${rt.campaign_id} / ${rt.world_id}` : '—'}</code>
                <span className="diag-kv-k">Revision / Branch</span><span>{rt ? `r${rt.revision} / b${rt.branch_generation}` : '—'}</span>
                <span className="diag-kv-k">World Time</span><span>{rt?.world_time ?? '—'} min</span>
                <span className="diag-kv-k">Ruleset</span><span>{rt?.ruleset || '—'}</span>
                <span className="diag-kv-k">NPCs / Factions / Quests</span><span>{rt ? `${rt.npc_count} / ${rt.faction_count} / ${rt.quest_count}` : '—'}</span>
                <span className="diag-kv-k">Clocks / Lore / Routes</span><span>{rt ? `${rt.clocks_count} / ${rt.lore_count} / ${rt.route_count}` : '—'}</span>
              </div>
            </div>
            <div className="diag-card">
              <h3>LLM Router Status</h3>
              <pre className="diag-pre">{JSON.stringify(rt?.llm_status || data?.llm_status || {}, null, 2)}</pre>
            </div>
          </section>

          <section className="diag-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>Mounted API Routes ({filteredRoutes.length})</h3>
              <input className="diag-select" placeholder="Filter routes…" value={routeFilter} onChange={e => setRouteFilter(e.target.value)} />
            </div>
            <table className="diag-table">
              <thead><tr><th>Methods</th><th>Path</th><th>Handler</th></tr></thead>
              <tbody>
                {filteredRoutes.map(r => (
                  <tr key={`${r.methods.join(',')}-${r.path}`}>
                    <td><code>{r.methods.join(', ')}</code></td>
                    <td><code>{r.path}</code></td>
                    <td>{r.name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}

      {tab === 'map' && (
        <section className="diag-card">
          <h3>Live Noesis System Map</h3>
          <button type="button" className="diag-btn" onClick={()=>setTab('architecture')}>Inspect actual executions</button>
          <div className="diag-sysmap">
            <div className="diag-map-row">
              <div className="diag-map-node accent" {...nodeProps('ui')}>
                <strong>Player UI (React / Vite)</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>Scene, Map, Hero, Journal, Artwork, Rules, Dice</div>
              </div>
              <div className="diag-map-node accent" {...nodeProps('api')}>
                <strong>FastAPI v2 Surface</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>{rt?.route_count ?? '—'} routes · rev r{rt?.revision ?? '—'} · branch b{rt?.branch_generation ?? '—'}</div>
              </div>
              <div className="diag-map-node purple" {...nodeProps('model')}>
                <strong>ModelRouter</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>Calls: {a?.total_llm_calls ?? 0} · Trunc: {a?.truncated_calls ?? 0} · Fail: {a?.failed_calls ?? 0}</div>
              </div>
            </div>
            <div className="diag-map-arrow">▼ committed events &amp; player actions ▼</div>
            <div className="diag-map-row">
              <div className="diag-map-node green" {...nodeProps('scheduler')}>
                <strong>BoundedEventDispatcher</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>Mode: {agents?.switches?.mode || '—'} · Deferred: {g?.jobs_deferred ?? 0} · Shadow: {g?.jobs_shadow ?? 0}</div>
              </div>
              <div className="diag-map-node green" {...nodeProps('mar')}>
                <strong>MAR ToolBus &amp; PolicyEngine</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>Host-owned contracts · Read-only Narrator</div>
              </div>
              <div className="diag-map-node green" {...nodeProps('gateway')}>
                <strong>WorldTransactionGateway</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>Committed: {g?.receipts_committed ?? 0} · Rejected: {g?.receipts_rejected ?? 0}</div>
              </div>
            </div>
            <div className="diag-map-arrow">▼ three isolated SQLite databases ▼</div>
            <div className="diag-map-row">
              <div className="diag-map-node accent" {...nodeProps('canon')}>
                <strong>dnd_state.db (Canon)</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>{dbs?.state_db?.size_mb ?? 0} MB · {dbs?.state_db?.journal_mode || '—'} · Outbox pending: {g?.outbox_pending ?? 0}</div>
              </div>
              <div className="diag-map-node purple" {...nodeProps('kgk')}>
                <strong>kgk.db (Projection + Lineage)</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>{dbs?.kgk_db?.size_mb ?? 0} MB · {dbs?.kgk_db?.tables?.entities ?? 0} entities · {dbs?.kgk_db?.tables?.statements ?? 0} statements</div>
              </div>
              <div className="diag-map-node amber" {...nodeProps('observer')}>
                <strong>diagnostics.db (Observer)</strong>
                <div style={{ color: '#8b949e', marginTop: 4 }}>{dbs?.diagnostics_db?.size_mb ?? 0} MB · {a?.total_traces ?? 0} traces · {a?.total_llm_calls ?? 0} LLM calls</div>
              </div>
            </div>
            <div className="diag-map-row"><div className="diag-map-node green" {...nodeProps('cognition')}><strong>Actor cognition</strong><div>Pressure, needs, beliefs and decisions</div></div></div>
          </div>
          {mapDetails[mapNode] ? <div className="intel-map-detail"><h3>{mapDetails[mapNode].title}</h3><p>{mapDetails[mapNode].text}</p><div className="diag-kv">{Object.entries(mapDetails[mapNode].values).map(([key,value])=><React.Fragment key={key}><span className="diag-kv-k">{key}</span><span>{value ?? '—'}</span></React.Fragment>)}</div><button className="diag-btn" onClick={()=>setTab(mapDetails[mapNode].target)}>Open subsystem analytics</button></div> : <p className="intel-note">Select a system node to inspect its live statistics and open its analytics.</p>}
        </section>
      )}
      </main>
      <footer className="diag-statusbar">
        <span>{rt ? `${rt.campaign_id} / ${rt.world_id} · r${rt.revision} · b${rt.branch_generation} · t=${rt.world_time}m` : 'Noesis Diagnostics (observer only)'}</span>
        <span>{pollMs > 0 ? `Polling every ${pollMs / 1000}s` : 'Polling paused'} · {data?.diagnostics_db || 'data/diagnostics.db'}</span>
      </footer>
    </div>
  );
}
