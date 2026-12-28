import React, { useState } from 'react';
import EcologyInspector from './EcologyInspector';

const fmt = n => n == null ? '—' : Number(n).toLocaleString(undefined, { maximumFractionDigits: 3 });
const norm = v => String(v || '').trim().toLowerCase();
const match = (loc, value) => [loc.location_id, loc.name].some(v => norm(v) && norm(v) === norm(value));
const active = s => ['active', 'offered', 'discovered', 'triggered', 'scheduled'].includes(s);

function schematicCoordinates(loc) {
  // Stable schematic coordinates, not generated terrain or canonical geography.
  let h = 2166136261;
  for (const c of String(loc.location_id)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return {longitude: ((h >>> 0) % 3600) / 10, latitude: ((h >>> 0) >>> 12) % 1400 / 10 - 70};
}
function project(loc, rotation, tilt) {
  const {longitude, latitude} = schematicCoordinates(loc);
  const lon = (longitude + rotation) * Math.PI / 180;
  const lat = latitude * Math.PI / 180;
  const pitch = tilt * Math.PI / 180;
  const x = Math.cos(lat) * Math.sin(lon), y = Math.sin(lat), z = Math.cos(lat) * Math.cos(lon);
  const py = y * Math.cos(pitch) - z * Math.sin(pitch), pz = y * Math.sin(pitch) + z * Math.cos(pitch);
  return { x: 300 + 238 * x, y: 265 - 238 * py, visible: pz >= 0 };
}

export function WorldObserver({ world }) {
  const [rotation, setRotation] = useState(0);
  const [tilt, setTilt] = useState(0);
  const [selected, setSelected] = useState('');
  const [filter, setFilter] = useState('all');
  const locations = world?.locations || [];
  const location = locations.find(l => l.location_id === selected);
  const focusLocation = id => {
    setSelected(id);
    const loc = locations.find(l => l.location_id === id);
    if (loc) {const {longitude,latitude}=schematicCoordinates(loc);setRotation((540-longitude)%360-180);setTilt(latitude);}
  };
  const events = [...(world?.pending_events || []), ...(world?.resolved_events || [])];
  const operations = (world?.factions || []).flatMap(f => (f.operations || []).map(o => ({ ...o, faction: f.name, faction_id: f.faction_id })));
  const matchesEvent = (loc, e) => match(loc, e.location);
  const localEvents = events.filter(e => !location || matchesEvent(location, e)).filter(e => filter === 'all' || e.status === filter).sort((a, b) => (b.resolved_at ?? b.due_time) - (a.resolved_at ?? a.due_time));
  const localOps = operations.filter(o => !location || match(location, o.target));
  const eventIds = new Set(events.filter(e => location && matchesEvent(location, e)).map(e => e.event_id));
  const localActors = (world?.actors || []).filter(a => !location || match(location, a.location));
  const relatedIds = new Set([location?.location_id, location?.name, ...localActors.map(a => a.actor_id), ...localOps.map(o => o.faction_id)]);
  const quests = (world?.quests || []).filter(q => !location || eventIds.has(q.cause_event_id) || (q.related_entities || []).some(e => relatedIds.has(e)));
  const points = new Map(locations.map(l => [l.location_id, project(l, rotation, tilt)]));
  const unplaced = events.filter(e => !locations.some(l => matchesEvent(l, e))).length;
  return <div className="intel-view">
    <header className="intel-heading"><div><h2>World observatory</h2><p>Committed world state, off-screen activity and unresolved pressures.</p></div><span className="intel-tag">t = {fmt(world?.world_time)} min</span></header>
    <div className="intel-kpis">{[['Locations', locations.length], ['Active operations', operations.filter(o => active(o.status)).length], ['Scheduled events', events.filter(e => e.status === 'scheduled').length], ['Resolved events retained', events.filter(e => e.status === 'resolved').length], ['Quests', world?.quests?.length || 0]].map(([label, n]) => <div key={label}><small>{label}</small><strong>{n}</strong></div>)}</div>
    <div className="intel-split">
      <section className="diag-card intel-globe"><h3>World topology</h3><p className="intel-note">Schematic globe · locations and routes are canonical; positions and sphere are illustrative, not geography.</p>
        <svg viewBox="0 0 600 530" role="img" aria-label="Rotatable schematic globe showing locations and routes">
          <defs><radialGradient id="noesis-globe" cx="35%" cy="28%" r="75%"><stop offset="0" stopColor="#29433e"/><stop offset="1" stopColor="#101a23"/></radialGradient><clipPath id="noesis-disc"><circle cx="300" cy="265" r="238"/></clipPath></defs>
          <circle cx="300" cy="265" r="238" fill="url(#noesis-globe)" stroke="#5e867b" strokeWidth="1.5"/>
          <g clipPath="url(#noesis-disc)" fill="none" stroke="#77938b" opacity=".25">{[-155,-100,-50,0,50,100,155].map(x => <ellipse key={x} cx="300" cy="265" rx={Math.max(15, Math.abs(x))} ry="238" transform={`rotate(${rotation / 8} 300 265)`}/>)}{[-160,-80,0,80,160].map(y => <ellipse key={y} cx="300" cy={265+y} rx={Math.sqrt(238**2-y**2)} ry="22"/>)}</g>
          {(world?.routes || []).map((route,i) => { const a=points.get(route.from_id), b=points.get(route.to_id); return a?.visible && b?.visible ? <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#a9b9a2" strokeDasharray="4 4" opacity=".65"/> : null; })}
          {locations.map(l => { const p=points.get(l.location_id); if (!p.visible) return null; const ongoing=operations.some(o => match(l,o.target) && active(o.status)) || events.some(e => matchesEvent(l,e) && e.status==='scheduled'); const isPlayer=match(l,world?.player_location); const color=isPlayer?'#5eead4':ongoing?'#f7ad6a':'#d3c19a'; return <g key={l.location_id} role="button" tabIndex="0" aria-label={l.name} onClick={()=>setSelected(l.location_id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' ')setSelected(l.location_id);}} style={{cursor:'pointer'}}><title>{l.name}</title>{(ongoing||selected===l.location_id)&&<circle cx={p.x} cy={p.y} r="13" fill="none" stroke={color} opacity=".7"/>}<circle cx={p.x} cy={p.y} r={isPlayer?7:5} fill={color} stroke="#0a1419" strokeWidth="2"/><text x={p.x+10} y={p.y-8} fill="#e9e7df" fontSize="11" paintOrder="stroke" stroke="#101a23" strokeWidth="3">{l.name}</text></g>; })}
        </svg>
        <div className="intel-controls"><label>Rotate <input type="range" min="-180" max="180" value={rotation} onChange={e=>setRotation(+e.target.value)}/></label><label>Tilt <input type="range" min="-70" max="70" value={tilt} onChange={e=>setTilt(+e.target.value)}/></label><button className="diag-btn" onClick={()=>{setRotation(0);setTilt(0);setSelected('')}}>Reset</button></div>
        <p className="intel-note">Teal: player · amber: scheduled event or active operation · beige: other location.</p>
      </section>
      <section className="diag-card"><h3>{location?.name || 'All locations'}</h3><select className="diag-select" value={selected} onChange={e=>focusLocation(e.target.value)}><option value="">All locations (including unplaced)</option>{locations.map(l=><option key={l.location_id} value={l.location_id}>{l.name}</option>)}</select><p>{location?.description || 'Select a location to inspect activity and linked quests.'}</p>
        <h4>Faction operations</h4>{localOps.length ? localOps.map(o=><div className="intel-list" key={o.op_id}><div><strong>{o.label}</strong><small>{o.faction} · {o.target || 'No location'} · {o.status}</small></div><progress value={o.progress} max={Math.max(1,o.required_progress)}/><span>{o.progress}/{o.required_progress}</span></div>) : <p className="intel-note">No matching operations.</p>}
        <h4>Quests and outcomes</h4>{quests.length ? quests.map(q=><div className="intel-entry" key={q.quest_id}><strong>{q.title}</strong><span className="intel-tag">{q.status}</span><p>{q.summary}</p><small>{q.is_player_visible?'Discovered':'Undiscovered'} · {q.deadline_time == null?'No deadline':`Deadline ${q.deadline_time}m`}</small></div>) : <p className="intel-note">No explicitly linked quests. See all locations for unlinked quests.</p>}
        <h4>Actors present</h4><p>{localActors.map(a=>`${a.name} (${a.status})`).join(' · ') || 'None recorded'}</p>
      </section>
    </div>
    <EcologyInspector ecology={world?.ecology}/>
    <div className="intel-split"><section className="diag-card"><h3>Event ledger</h3><select className="diag-select" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All events</option><option value="scheduled">Scheduled</option><option value="resolved">Resolved</option></select><p className="intel-note">Latest retained canonical events, including off-screen outcomes. {unplaced} event(s) have no matched location.</p>{localEvents.length ? localEvents.map(e=><div className="intel-entry" key={e.event_id}><strong>{e.title}</strong><span className="intel-tag">{e.status}</span><p>{e.detail}</p><small>{e.location || 'Unplaced'} · {e.kind.replaceAll('_',' ')} · {e.resolved_at ?? e.due_time}m · {e.discoverable?'discoverable':'private'}</small></div>) : <p>No matching events.</p>}</section>
    <section className="diag-card"><h3>Threat &amp; faction clocks</h3><p className="intel-note">Clocks without explicit coordinates remain global.</p>{(world?.clocks || []).map(c=><div className="intel-entry" key={c.id}><strong>{c.label}</strong><span className="intel-tag">{c.status}</span><progress value={c.filled} max={c.segments}/><small>{c.filled}/{c.segments} · {c.kind}</small><p>{c.consequence}</p></div>)}{!world?.clocks?.length && <p>No clocks recorded.</p>}</section></div>
  </div>;
}

function Timeline({ samples, series, max=1 }) {
  if (!samples.length) return <p className="intel-note">Waiting for measurements.</p>;
  const x = i => 42+i* (600 / Math.max(1,samples.length-1));
  const y = n => 190-160*n/Math.max(max,0.01);
  return <><svg viewBox="0 0 660 220" role="img" aria-label="Measurement history in chronological order">{[0,.25,.5,.75,1].map(n=><g key={n}><line x1="42" x2="642" y1={y(n*max)} y2={y(n*max)} stroke="#34424b"/><text x="2" y={y(n*max)+4} fill="#a8b5be" fontSize="10">{fmt(n*max)}</text></g>)}{series.map(s=><g key={s.label}>{samples.map((p,i)=>{const n=s.value(p), prev=i?s.value(samples[i-1]):null;return n==null?null:<g key={i}>{prev!=null&&samples[i-1].branch_generation===p.branch_generation&&<line x1={x(i-1)} y1={y(prev)} x2={x(i)} y2={y(n)} stroke={s.color} strokeWidth="2"/>}<circle cx={x(i)} cy={y(n)} r="2.5" fill={s.color}><title>{s.label}: {fmt(n)} · t={p.world_time??'unknown'}</title></circle></g>})}</g>)}<text x="42" y="213" fill="#a8b5be" fontSize="11">Oldest</text><text x="602" y="213" fill="#a8b5be" fontSize="11">Latest</text></svg><div className="intel-legend">{series.map(s=><span key={s.label}><i style={{background:s.color}}/>{s.label}</span>)}</div></>;
}

export function CognitionObserver({ analytics, world, actors }) {
  const history = analytics?.world_intelligence?.actor_history || {};
  const [chosen, setChosen] = useState('');
  const ids = [...new Set([...Object.keys(history), ...(actors||[]).map(a=>a.actor_id)])];
  const id = ids.includes(chosen)?chosen:ids[0];
  const samples = history[id] || [];
  const profile = actors?.find(a=>a.actor_id===id);
  const latest = samples.at(-1);
  const palette=['#eabf88','#5eead4','#b9a3ef','#ee8f85','#87b9ee'];
  const needs = [...new Set(samples.flatMap(s=>Object.keys(s.needs||{})))];
  const stores=[['Beliefs','belief_count'],['Experience references','experience_count'],['Learned routines','routine_count']];
  const maxCount=Math.max(1,...samples.flatMap(s=>stores.map(([,k])=>s[k]||0)));
  const name = a => world?.actors?.find(x=>x.actor_id===a)?.name || a;
  return <div className="intel-view"><header className="intel-heading"><div><h2>Cognition lab</h2><p>Per-actor pressure, needs and retained cognitive records as sampled during dispatch.</p></div><select className="diag-select" value={id||''} onChange={e=>setChosen(e.target.value)}>{ids.length?ids.map(a=><option key={a} value={a}>{name(a)}</option>):<option value="">No actors measured</option>}</select></header>
    <div className="intel-kpis">{[['Pressure',fmt(latest?.pressure)],['Cognition tier',latest?.tier||profile?.tier||'—'],['Samples',samples.length],['New evidence',latest?latest.new_evidence?'Yes':'No':'—'],['Sim time',latest?.world_time==null?'—':`${latest.world_time}m`]].map(([l,v])=><div key={l}><small>{l}</small><strong>{v}</strong></div>)}</div>
    <div className="intel-split"><section className="diag-card"><h3>Pressure versus needs (0–1)</h3><Timeline samples={samples} series={[{label:'Pressure',color:'#fff1ce',value:p=>p.pressure},...needs.map((n,i)=>({label:n,color:palette[i%palette.length],value:p=>p.needs?.[n]}))]}/><p className="intel-note">Each point is an observed dispatch evaluation, not a continuous-time model. Branch changes break lines.</p></section><section className="diag-card"><h3>Mechanical stats &amp; current needs</h3>{Object.entries(latest?.mechanical_ability||{}).map(([k,v])=><div key={k} className="intel-list"><span>{k.toUpperCase()}</span><strong>{v}</strong></div>)}{Object.entries(latest?.needs||profile?.needs||{}).map(([k,v])=><div key={k} className="intel-list"><span>{k}</span><progress max="1" value={v}/><strong>{fmt(v)}</strong></div>)}{!latest&&!profile&&<p>No recorded profile.</p>}</section></div>
    <section className="diag-card"><h3>Retained cognitive records</h3><p className="intel-note">Actual record counts, not memory capacity. Noesis does not yet implement the three elastic MCR stores (working, cache and long-term); those cannot honestly be animated here.</p><div className="intel-stores">{stores.map(([label,k],i)=><div key={k}><div className="intel-meter"><div style={{height:`${100*(latest?.[k]||0)/maxCount}%`,background:palette[i]}}/></div><strong>{fmt(latest?.[k])}</strong><small>{label}</small></div>)}</div><Timeline samples={samples} max={maxCount} series={stores.map(([label,k],i)=>({label,color:palette[i],value:p=>p[k]}))}/></section>
  </div>;
}
