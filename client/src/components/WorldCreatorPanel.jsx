import React, {useState} from 'react';
import {apiHeaders} from '../apiHeaders';

const genres = ['heroic','dark','gothic','war','intrigue','exploration'];
export default function WorldCreatorPanel({onWorldCreated, onBusyChange}) {
  const [genre,setGenre]=useState('heroic'), [customGenre,setCustomGenre]=useState(''), [mode,setMode]=useState('standard');
  const [concept,setConcept]=useState(''), [seed,setSeed]=useState('2026'), [draft,setDraft]=useState(null);
  const [resume,setResume]=useState(''), [answers,setAnswers]=useState({}), [lore,setLore]=useState('');
  const [options,setOptions]=useState(null), [name,setName]=useState(''), [race,setRace]=useState(''), [profession,setProfession]=useState('');
  const [busy,setBusy]=useState(false), [error,setError]=useState('');
  const call=async(path,method='GET',body)=>{const r=await fetch('/api/v2/creation/drafts'+path,{method,headers:apiHeaders(),...(body?{body:JSON.stringify(body)}:{})}); const data=await r.json(); if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail)); return data;};
  const run=async(fn)=>{setBusy(true);onBusyChange?.(true);setError('');try{await fn();}catch(e){setError(e.message);}finally{setBusy(false);onBusyChange?.(false);}};
  const adopt=d=>{setDraft(d);setAnswers({});setOptions(null);};
  const patch=body=>run(async()=>adopt(await call('/'+draft.draft_id,'PATCH',{expected_hash:draft.draft_hash,...body})));
  return <section className="glass-panel" style={{padding:'1rem',display:'grid',gap:'0.8rem'}} aria-busy={busy}>
    {error&&<p role="alert">{error}</p>}
    {!draft?<>
      <label>Fantasy genre <select value={genre} onChange={e=>setGenre(e.target.value)}>{genres.map(g=><option key={g}>{g}</option>)}<option value="other">Other fantasy</option></select></label>
      {genre==='other'&&<label>Genre <input value={customGenre} onChange={e=>setCustomGenre(e.target.value)}/></label>}
      <label>Creation method <select value={mode} onChange={e=>setMode(e.target.value)}><option value="standard">Use genre defaults</option><option value="custom">Customize together</option><option value="random">Random inspiration</option></select></label>
      <label>World concept <textarea rows={3} value={concept} onChange={e=>setConcept(e.target.value)}/></label>
      <label>Seed <input type="number" value={seed} onChange={e=>setSeed(e.target.value)}/></label>
      <button className="primary-action" disabled={busy||(!concept.trim()&&mode!=='random')} onClick={()=>run(async()=>adopt(await call('','POST',{genre:genre==='other'?customGenre:genre,branch_mode:mode,concept,seed:Number(seed)})))}>Prepare draft</button>
      <label>Resume draft ID <input value={resume} onChange={e=>setResume(e.target.value)}/></label><button disabled={busy||!resume.trim()} onClick={()=>run(async()=>adopt(await call('/'+encodeURIComponent(resume.trim()))))}>Resume draft</button>
    </>:<>
      <h2>{options?'Create your hero':'Review world draft'}</h2><small>Draft {draft.draft_id} · revision {draft.revision}</small>
      {!options?<>
        <p>{draft.concept}</p><p>{draft.constraints.genre_label} · {draft.constraints.magic_level} magic</p>
        {Object.entries(draft.decisions).map(([key,d])=><div key={key} style={{display:'grid',gap:4}}><label>{key.replaceAll('_',' ')} ({d.status})<input value={answers[key]?.value??d.value??''} onChange={e=>setAnswers(a=>({...a,[key]:{status:'defined',value:e.target.value}}))}/></label>
          {draft.questions.find(q=>q.key===key)?.examples?.length>0&&<small>Examples: {draft.questions.find(q=>q.key===key).examples.join(', ')}</small>}
          <select aria-label={'Decision for '+key} value={answers[key]?.status??d.status} onChange={e=>setAnswers(a=>({...a,[key]:{status:e.target.value,value:a[key]?.value??d.value}}))}><option value="unresolved" disabled>Unresolved</option><option value="defined">Define</option><option value="inherited">Use default</option><option value="delegated">Delegate</option>{key==='magic_tradition'&&<option value="excluded">Exclude</option>}</select></div>)}
        <button disabled={busy||!Object.keys(answers).length} onClick={()=>patch({decisions:answers})}>Save decisions</button>
        <label>Lore (Markdown or plain text)<textarea rows={4} value={lore} onChange={e=>setLore(e.target.value)}/></label>
        <input type="file" aria-label="Import lore file" accept=".md,.txt,text/plain,text/markdown" onChange={async e=>{const f=e.target.files?.[0]; if(f){if(f.size>64000){setError('Lore exceeds 64 KB.');return;}setLore(await f.text());}}}/>
        <button disabled={busy} onClick={()=>patch({lore})}>Save lore</button>
        <label>Exclude content <input placeholder="monsters, weapons" defaultValue={draft.constraints.excluded_categories.join(', ')} onBlur={e=>{const v=e.target.value.split(',').map(x=>x.trim()).filter(Boolean); if(JSON.stringify(v)!==JSON.stringify(draft.constraints.excluded_categories))patch({constraints:{excluded_categories:v}});}}/></label>
        {[...(draft.validation?.errors||[]),...(draft.lore_conflicts||[]).map(f=>f.conflict)].map((e,i)=><p key={i} role="alert">{e}</p>)}
        <button className="primary-action" disabled={busy||!draft.can_compile||Object.keys(answers).length>0} onClick={()=>run(async()=>{const r=await call('/'+draft.draft_id+'/hero-options','POST',{expected_hash:draft.draft_hash});setOptions(r.options);setRace('');setProfession('');})}>Approve world and choose hero</button>
      </>:<>
        <label>Hero name <input value={name} onChange={e=>setName(e.target.value)} maxLength={80}/></label>
        <label>Species <select value={race} onChange={e=>setRace(e.target.value)}><option value="">Random</option>{options.allowed_species.map(x=><option key={x}>{x}</option>)}</select></label>
        <label>Profession <select value={profession} onChange={e=>setProfession(e.target.value)}><option value="">Random</option>{options.allowed_classes.map(x=><option key={x}>{x}</option>)}</select></label>
        <p>Starting gear: {options.starter_gear.slice(0,2).map(g=>g.name).join(', ')||'None'}.</p>
        <button disabled={busy} onClick={()=>setOptions(null)}>Back to review</button>
        <button className="primary-action" disabled={busy||!name.trim()} onClick={()=>run(async()=>onWorldCreated?.(await call('/'+draft.draft_id+'/launch','POST',{expected_hash:draft.draft_hash,name,race,character_class:profession})))}>Enter world</button>
      </>}
      <button disabled={busy} onClick={()=>{setDraft(null);setOptions(null);}}>Leave draft (saved for resume)</button>
    </>}
  </section>;
}
