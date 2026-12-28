import React, { useEffect, useState } from 'react';
import EcologyInspector from './EcologyInspector';

const statusLabel = s => ({ok:'Observed', skipped:'Skipped', warning:'Warning', failed:'Failed', rejected:'Rejected', running:'Running'}[s] || 'Not observed');
const Status = ({value}) => <span className={`arch-status arch-${value || 'missing'}`}>{statusLabel(value)}</span>;
const details = obj => Object.entries(obj || {}).map(([k,v]) => `${k.replaceAll('_',' ')}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`).join(' · ');

export default function ArchitectureInspector({snapshot, error, token, onRefresh}) {
  const [selected, setSelected] = useState(null);
  const [history, setHistory] = useState(false);
  const [saving, setSaving] = useState(false);
  const [switchError, setSwitchError] = useState("");
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState("");
  const scope = snapshot?.scope;
  useEffect(() => { setSelected(null); setHistory(false); setSwitchError(""); setRetryError(""); }, [scope?.campaign_id, scope?.world_id, scope?.branch_generation]);
  if (error) return <div className="diag-card"><h3>Execution inspector unavailable</h3><p>{error}</p></div>;
  if (!snapshot) return <div className="diag-empty">Loading execution evidence…</div>;
  const current = snapshot.traces.filter(t => t.metadata.branch_generation === scope.branch_generation);
  const traces = history ? snapshot.traces : current;
  const trace = traces.find(t=>t.trace_id===selected) || traces[0];
  const policy = snapshot.authority;
  const comparison = trace?.anchors.find(a=>a.anchor === 'arch:policy_comparison')?.detail;
  const updateOwner = async (role, value) => {
    setSaving(true); setSwitchError("");
    try {
      const res = await fetch('/api/v2/governance/switches', {method:'POST', headers:{'Content-Type':'application/json', ...(token ? {'X-DND-Token':token}: {})}, body:JSON.stringify({
        expected_hash:policy.config_hash, expected_campaign_id:scope.campaign_id, expected_world_id:scope.world_id, [role+'_authority']:value
      })});
      if (!res.ok) { const body=await res.json().catch(()=>({})); throw new Error(body.detail || 'HTTP '+res.status); }
      await onRefresh();
    } catch (e) { setSwitchError(String(e.message || e)); } finally { setSaving(false); }
  };
  const queue = snapshot.postcommit;
  const retryJobs = async () => {
    setRetrying(true); setRetryError("");
    try {
      const res = await fetch('/api/v2/diagnostics/postcommit/retry', {method:'POST', headers:{'Content-Type':'application/json', ...(token ? {'X-DND-Token':token}: {})}, body:JSON.stringify({
        campaign_id:scope.campaign_id, world_id:scope.world_id, branch:scope.branch_generation
      })});
      if (!res.ok) { const body = await res.json().catch(()=>({})); throw new Error(body.detail || 'HTTP '+res.status); }
      await onRefresh();
    } catch(e) { setRetryError(String(e.message || e)); } finally { setRetrying(false); }
  };
  const stages = Object.fromEntries(snapshot.stages.map(s=>[s.id,s]));
  const seen = new Set((trace?.anchors || []).map(a=>a.anchor.replace('arch:','')));
  const resolution = trace?.anchors.find(a=>a.anchor === "arch:action_resolution")?.detail?.route;
  const path = resolution === "matched" ? "freeform_mechanical" : resolution === "clarify" ? "freeform_clarification" : trace?.metadata.path;
  const missing = (snapshot.paths[path] || []).filter(s=>!seen.has(s));
  return <div className="arch-inspector">
    <section className="diag-card">
      <h3>Architecture execution inspector</h3>
      <p className="intel-note">Observed checkpoints, not just configured modules. {snapshot.coverage_note}</p>
      <div className="arch-scope"><span>{scope.campaign_id} / {scope.world_id}</span><span>Branch {scope.branch_generation}</span><span>Revision {scope.revision}</span><span>World time {scope.world_time}m</span><span>{current.length} retained runs</span></div>
    </section>
    {queue && <section className="diag-card">
      <div className="arch-stage-head"><h3>Postcommit execution queue</h3>
        <button className="diag-btn" disabled={retrying || !queue.jobs.some(j=>j.branch===scope.branch_generation && ['pending','running','failed'].includes(j.status))} onClick={retryJobs}>{retrying?'Recovering…':'Retry unfinished jobs'}</button>
      </div>
      <p className="intel-note">Persisted with the original action. Recovery does not replay the action or advance the clock. Failed governance blocks new gameplay until recovered; earlier branches are never executed.</p>
      <div className="arch-scope">{['pending','running','failed','blocked','completed','skipped'].map(k=><span key={k}>{k}: {queue.counts[k] || 0}</span>)}</div>
      {retryError && <p role="alert" className="arch-failed">{retryError}</p>}
      <div className="arch-evidence">{queue.jobs.filter(j=>history || j.branch===scope.branch_generation).map(j=><div key={j.job_id}>
        <div className="arch-stage-head"><strong>{j.kind.replaceAll('_',' ')}</strong><span className={'arch-status arch-'+(j.status==='completed'?'ok':j.status==='failed'||j.status==='blocked'?'failed':'warning')}>{j.status}</span></div>
        <small>{j.event_id} · rev {j.revision} · branch {j.branch} · {j.world_time}m · {j.attempts} attempt(s)</small>
        {!!j.depends_on.length && <p className="intel-note">Depends on {j.depends_on.map(id=>queue.jobs.find(x=>x.job_id===id)?.kind || id).join(', ')}</p>}
        {j.outcome && Object.keys(j.outcome).length > 0 && <p className="intel-note">{details(j.outcome)}</p>}
        {j.error && <p className="arch-failed">{j.error}</p>}
      </div>)}</div>
    </section>}
    {snapshot.causal_events && <section className="diag-card">
      <h3>Causal event distribution</h3>
      <p className="intel-note">Resolved world facts and activity pulses are distinct. Recipients reflect local visibility, faction membership or explicit targeting; generated consequences are delivered without selecting another action batch.</p>
      <div className="arch-scope">{['pending','delivered','shadow','suppressed'].map(k=><span key={k}>{k}: {snapshot.causal_events.counts[k] || 0}</span>)}</div>
      <div className="arch-evidence">{snapshot.causal_events.events.filter(e=>history || e.branch===scope.branch_generation).map(e=><div key={e.branch+':'+e.event_id}>
        <div className="arch-stage-head"><strong>{e.title}</strong><span className={'arch-status arch-'+(e.status==='delivered'?'ok':e.status==='pending'?'warning':'skipped')}>{e.status}</span></div>
        <small>{e.event_id} · {e.source} · {e.world_time}m · rev {e.revision} · depth {e.depth} · {e.pulse?'pulse':e.discoverable?'discoverable':'private'}</small>
        {!!e.parents.length && <p className="intel-note">Caused by: {e.parents.join(', ')}</p>}
        {Object.entries(e.recipients).filter(([k,v])=>v.length).map(([k,v])=><p key={k} className="intel-note">{k}: {v.join(', ')}</p>)}
        {e.reason && <p className="intel-note">{e.reason}</p>}
      </div>)}</div>
    </section>}
    {policy && <section className="diag-card">
      <h3>Autonomous decision authority</h3>
      <p className="intel-note">Exactly one policy can mutate each domain. Baseline is the deterministic control; governed uses cognition, scheduler and gateway. Disabled or shadow governance leaves the baseline in control.</p>
      <div className="arch-evidence">{['actor','faction'].map(role=><div key={role}>
        <div className="arch-stage-head"><strong>{role === 'actor' ? 'NPCs & individual creatures' : 'Faction operations'}</strong><span className="arch-status arch-ok">{policy[role].effective} next tick</span></div>
        {policy.epoch?.world_time === scope.world_time && <p className="intel-note">Current elapsed tick: {policy.epoch[role+"_owner"]}</p>}
        <label className="arch-filter">Configured policy
          <select className="diag-btn" disabled={saving} value={policy[role].configured} onChange={e=>updateOwner(role,e.target.value)}>
            <option value="governed">Governed</option><option value="baseline">Baseline</option>
          </select>
        </label>
      </div>)}</div>
      <p className="intel-note">Changes apply to subsequent actions in this world. Governance mode: {policy.mode}.</p>
      {switchError && <p role="alert" className="arch-failed">{switchError}</p>}
    </section>}
    <EcologyInspector ecology={snapshot.ecology}/>
    <div className="arch-columns">
      <section className="diag-card">
        <h3>Execution history</h3>
        <label className="arch-filter"><input type="checkbox" checked={history} onChange={e=>setHistory(e.target.checked)}/> Include earlier branches</label>
        {!traces.length && <p className="diag-empty">No recorded runs for this branch. Play a turn, interact, travel, wait, or rest.</p>}
        {traces.map(t=><button type="button" key={t.trace_id} className={`arch-run ${trace?.trace_id===t.trace_id?'active':''}`} onClick={()=>setSelected(t.trace_id)}>
          <span>{t.label} <Status value={t.status}/></span>
          <small>{new Date(t.started_at*1000).toLocaleString()} · branch {t.metadata.branch_generation} · rev {t.metadata.revision_before} → {t.metadata.revision_after ?? '…'}</small>
        </button>)}
      </section>
      <section className="diag-card">
        <h3>{trace?.label || 'Execution path'}</h3>
        {trace && <><p className="intel-note">World time {trace.metadata.world_time_before} → {trace.metadata.world_time_after ?? '…'}m · {trace.duration_ms != null ? `${trace.duration_ms} ms` : 'in progress'} · <Status value={trace.status}/></p>
          {comparison && <div className="arch-comparison">
            <h4>Policy comparison</h4>
            <p className="intel-note">{comparison.compared} selected decisions compared; {comparison.matches} matched. Baseline predictions are read-only, not additional actions.</p>
            {comparison.decisions?.length > 0 && <div className="arch-comparison-scroll"><table className="diag-table"><thead><tr><th>Entity</th><th>Baseline prediction</th><th>Governed choice</th><th>Gateway outcome</th></tr></thead><tbody>
              {comparison.decisions.map((d,i)=><tr key={i}><td>{d.entity}</td><td>{d.baseline}</td><td className={d.match?'arch-ok':'arch-warning'}>{d.governed}</td><td>{d.outcome || 'Not observed'}{d.reason && <small>{d.reason}</small>}</td></tr>)}
            </tbody></table></div>}
          </div>}
          <ol className="arch-timeline">{trace.anchors.map((a,i)=>{
            const stage=stages[a.anchor.replace('arch:','')]; return <li key={i}><div className="arch-stage-head"><strong>{stage?.label || a.anchor}</strong><Status value={a.status}/><small>+{Math.max(0,Math.round((a.ts-trace.started_at)*1000))}ms</small></div><small>{stage?.source}</small><div className="arch-details">{details(a.detail)}</div></li>;
          })}</ol>
          {missing.length>0 && <div><h4>Expected checkpoints not observed</h4><div className="arch-missing">{missing.map(s=><span key={s}>{stages[s]?.label || s}</span>)}</div><p className="intel-note">May be intentionally bypassed, blocked, or not reached. Not evidence of a completed stage.</p></div>}
        </>}
        {!trace && <p className="diag-empty">Select a recorded execution to see its ordered checkpoints and evidence.</p>}
      </section>
    </div>
    <section className="diag-card">
      <h3>Current branch subsystem evidence</h3>
      <div className="arch-evidence">{snapshot.stages.map(s=><div key={s.id}><div className="arch-stage-head"><strong>{s.label}</strong><Status value={s.latest_observation?.status}/></div><small>{s.source}</small>{s.latest_observation && <button className="diag-btn arch-ref" onClick={()=>setSelected(s.latest_observation.trace_id)}>View {s.latest_observation.path} run</button>}</div>)}</div>
    </section>
    <section className="diag-card">
      <h3>Integration audit findings</h3>
      <p className="intel-note">Source-reviewed findings, separate from execution evidence.</p>
      <div className="arch-evidence">{snapshot.audit_gaps.map(g=><div key={g.id}><div className="arch-stage-head"><strong>{g.title}</strong><span className={`arch-status arch-${g.status==='remediated'?'ok':'warning'}`}>{g.status==='remediated'?'Remediated':'Open'}</span></div><p>{g.evidence}</p></div>)}</div>
    </section>
  </div>;
}
