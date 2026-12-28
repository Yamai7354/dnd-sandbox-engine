import React, {useEffect, useRef, useState} from 'react';
import {ArrowLeft, ArrowRight, Compass} from 'lucide-react';
import {apiHeaders} from '../apiHeaders';
import WorldCreatorPanel from './WorldCreatorPanel';
import harbor from '../../../docs/design/artwork/the-open-road/stoneglass-harbor.png';
import openRoad from '../../../docs/design/artwork/the-open-road/the-open-road.png';
import dying from '../../../docs/design/artwork/the-dying-kingdom.png';
import dark from '../../../docs/design/artwork/the-lurking-dark.png';
import iron from '../../../docs/design/artwork/blood-and-iron.png';
import courts from '../../../docs/design/artwork/courts-and-daggers.png';
import wander from '../../../docs/design/artwork/the-long-wander.png';
import './launch-menu.css';

const art = {'stoneglass-harbor': harbor, 'the-open-road':openRoad,'the-dying-kingdom':dying,'the-lurking-dark':dark,'blood-and-iron':iron,'courts-and-daggers':courts,'the-long-wander':wander};
async function request(path, body, signal) {
  const response = await fetch('/api/v2/adventures/'+path, {headers:apiHeaders(), signal, ...(body ? {method:'POST',body:JSON.stringify(body)} : {})});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Adventure request failed.');
  return data;
}
function newRequestId() {
  if (globalThis.crypto.randomUUID) return globalThis.crypto.randomUUID();
  return Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
}

export default function LaunchMenu({onEnter, initialPage='main'}) {
  const [page,setPage]=useState(initialPage);
  const [menu,setMenu]=useState(null);
  const [selected,setSelected]=useState(null);
  const [name,setName]=useState('Rowan Vale');
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [retry,setRetry]=useState(0);
  const requestId=useRef(null);
  useEffect(()=>{
    const controller=new AbortController();
    setLoading(true);setError('');
    request('menu',null,controller.signal).then(setMenu).catch(e=>{if(e.name!=='AbortError')setError(e.message);}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
    return ()=>controller.abort();
  },[retry]);
  const go=next=>{setError('');setPage(next);};
  async function resume(session) {
    if(!session||busy)return;
    setBusy(true);setError('');
    try {onEnter((await request('resume',{campaign_id:session.campaign_id,world_id:session.world_id})).session);}
    catch(e){setError(e.message);setBusy(false);}
  }
  async function start(e) {
    e.preventDefault();
    if(busy||!selected?.available||!menu)return;
    setBusy(true);setError('');
    try{
      requestId.current ||= newRequestId();
      onEnter((await request('start',{starter_id:selected.id,campaign_id:menu.active_campaign_id,request_id:requestId.current,hero_name:name.trim()})).session);
    }catch(e){setError(e.message);setBusy(false);}
  }
  const continuing=menu?.active||menu?.sessions?.[0];
  const back=<button className="launch-back" disabled={busy} onClick={()=>go(page==='prologue'?'select':'main')}><ArrowLeft size={16}/> Back</button>;
  return <main className={'noesis-launch launch-'+page}>
    {page==='main'?<div className="launch-home">
      <div className="launch-home-art" style={{backgroundImage:'url('+harbor+')'}}/>
      <section className="launch-home-content">
        <div className="launch-brand"><Compass size={34} strokeWidth={1}/><h1>NOESIS</h1><p>A world that thinks for itself.</p></div>
        <div className="launch-buttons">
          <button className="launch-primary" disabled={busy||loading||!continuing} onClick={()=>resume(continuing)}>Continue <ArrowRight size={18}/></button>
          {continuing&&<span className="launch-save-caption">{continuing.name}{continuing.location?' · '+continuing.location:''}</span>}
          <button disabled={busy||loading||!menu} onClick={()=>go('select')}>New adventure <ArrowRight size={18}/></button>
          <button disabled={busy||loading||!menu} onClick={()=>go('worlds')}>My worlds <ArrowRight size={18}/></button>
          <button disabled={busy||loading||!menu} onClick={()=>go('create')}>Create a world <ArrowRight size={18}/></button>
        </div>
        {loading&&<p className="launch-muted" role="status">Loading adventures…</p>}
        {error&&<div className="launch-error" role="alert">{error} <button onClick={()=>setRetry(v=>v+1)}>Retry</button></div>}
      </section>
    </div>:<section className="launch-page">
      {back}
      {error&&<p className="launch-error" role="alert">{error}</p>}
      {page==='select'&&<><header><h1>Choose your beginning</h1><p>Every world has a life of its own.</p></header><div className="launch-cards">
        {menu?.starters.map(s=><button key={s.id} className={'launch-card'+(s.available?'':' unavailable')} disabled={!s.available||busy} onClick={()=>{setSelected(s);requestId.current=null;go('prologue');}}>
          <img src={art[s.artwork]} alt="" loading="lazy"/><div className="launch-card-copy"><span>{s.genre}</span><h2>{s.name}</h2><p>{s.tagline}</p>{!s.available&&<span className="launch-availability">Not yet playable</span>}</div>
        </button>)}
      </div></>}
      {page==='prologue'&&selected&&<article className="launch-prologue"><img src={art[selected.prologue_artwork]} alt={selected.location}/><div className="launch-prologue-copy"><span className="launch-muted">{selected.name}</span><h1>{selected.prologue_title}</h1><p>{selected.prologue}</p><form onSubmit={start}><label htmlFor="starter-name">Your hero's name</label><input id="starter-name" value={name} maxLength={80} required disabled={busy} onChange={e=>setName(e.target.value)}/><button className="launch-primary" disabled={busy||!name.trim()}>{busy?'Preparing your world…':'Enter the world'} <ArrowRight size={18}/></button></form></div></article>}
      {page==='worlds'&&<><header><h1>My worlds</h1><p>Return to a world you have already begun.</p></header><div className="launch-worlds">{menu?.sessions.length?menu.sessions.map(s=><button key={s.campaign_id+'/'+s.world_id} disabled={busy} onClick={()=>resume(s)}><div><h2>{s.name}</h2><p>{s.hero_name||'Unnamed hero'} · {s.location||'Unknown location'}</p><small>{new Date(s.updated_at*1000).toLocaleString()}</small></div><ArrowRight size={19}/></button>):<p>No adventures yet. Choose a starter or create a world.</p>}</div></>}
      {page==='create'&&<><header><h1>Create a world</h1></header><div className="launch-creator"><WorldCreatorPanel onBusyChange={setBusy} onWorldCreated={data=>{if(data.session)onEnter(data.session);else if(data.compiled)onEnter({...data.compiled,genre:data.summary?.genre||'custom'});}}/></div></>}
    </section>}
  </main>;
}
