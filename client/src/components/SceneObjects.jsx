import React, {useEffect, useState} from 'react';
import {ArrowRight, BookOpen, Coins, Compass, Clock, Heart, ScrollText, Shield, ShoppingBag, Swords, UserRound, ChevronDown, ChevronUp} from 'lucide-react';
import {apiHeaders} from '../apiHeaders';
import EntityArtwork from './EntityArtwork';
import './scene-objects.css';

const ICONS={npc:UserRound,clue:ScrollText,creature:Swords,merchant:ShoppingBag,rest:Heart};
const clockLabel=minutes=>{const hours=(18+Math.floor(minutes/60))%24;return String(hours).padStart(2,'0')+':'+String(minutes%60).padStart(2,'0');};

export default function SceneObjects({revision, refreshKey, disabled, onInteract, onTravel}) {
  const [scene,setScene]=useState(null);
  const [error,setError]=useState('');
  const [open,setOpen]=useState(true);
  const [selected,setSelected]=useState(null);
  useEffect(()=>{
    const controller=new AbortController();
    fetch('/api/v2/scene/objects',{headers:apiHeaders(),signal:controller.signal})
      .then(async r=>{if(!r.ok)throw new Error('Could not load nearby objects.');return r.json();})
      .then(d=>{if(!controller.signal.aborted){setScene(d.scene);setError('');}})
      .catch(e=>{if(e.name!=='AbortError')setError(e.message);});
    return ()=>controller.abort();
  },[revision,refreshKey]);
  const entity=scene?.entities.find(e=>e.id===selected);
  const stale=scene?.revision!==revision;
  if(!scene)return error?<p className="scene-error">{error}</p>:null;
  const locked=disabled||stale;
  return <section className="nearby-world" aria-label="Nearby objects">
    <div className="nearby-heading">
      <button type="button" className="nearby-toggle" onClick={()=>setOpen(v=>!v)} aria-expanded={open}><Compass size={19}/> Nearby <span>{scene.entities.length}</span>{open?<ChevronUp size={16}/>:<ChevronDown size={16}/>}</button>
      <div className="nearby-vitals"><span title="World time"><Clock size={14}/>{clockLabel(scene.world_time)}</span><span><Coins size={14}/>{scene.gold}g</span></div>
    </div>
    {error&&<p className="scene-error">{error}</p>}
    {open&&<>
      {scene.quest?.status==='resolved'&&<div className="nearby-completed"><BookOpen size={16}/> The Missing Ships · resolved</div>}
      <div className="nearby-grid">
        {scene.entities.map(e=>{const Icon=ICONS[e.kind]||Shield;return <button key={e.id} type="button" disabled={locked} className={'nearby-object'+(selected===e.id?' selected':'')+(e.kind==='creature'?' creature':'')} onClick={()=>setSelected(v=>v===e.id?null:e.id)} aria-expanded={selected===e.id}>
          <EntityArtwork className={'nearby-object-icon'+(e.art_digest?' illustrated':'')} digest={e.art_digest} name={e.title}><Icon size={24} strokeWidth={1.5}/></EntityArtwork>
          <span className="nearby-object-title">{e.title}</span>
          <span className="nearby-object-meta">{e.kind==='npc'?e.description:e.kind==='creature'?'Creature':e.discovered?'Examined':e.kind==='merchant'?'Merchant':e.kind==='rest'?'Shelter':e.kind==='workbench'?'Workbench':'Something to inspect'}</span>
          {e.hp!=null&&<span className="nearby-health"><span style={{width:100*e.hp/e.max_hp+'%'}}/></span>}
        </button>;})}
      </div>
      {entity&&<div className="object-detail" aria-label={entity.title}>
        <div><h3>{entity.title}</h3><p>{entity.description}</p></div>
        {entity.kind==='creature'&&<span className="object-stat">HP {entity.hp}/{entity.max_hp}</span>}
        {entity.kind==='merchant'?<div className="merchant-list">{entity.listings.map(item=><div className="merchant-row" key={item.id}><div><strong>{item.name}</strong><small>{item.stock} in stock{item.category==='weapon'?' · '+item.damage_dice:''}{Object.entries(item.stat_modifiers||{}).map(([k,v])=>' · '+k+' '+(v>=0?'+':'')+v).join('')}</small></div><button className="object-action" type="button" disabled={locked||!item.stock||scene.gold<item.price} onClick={()=>onInteract(scene,entity,'buy:'+item.id)}><Coins size={14}/>{item.price}g · Buy</button></div>)}</div>:<div className="object-actions">{entity.actions.map(a=><button key={a.id} className={'object-action'+(a.id==='attack'?' danger':'')} type="button" disabled={locked} onClick={()=>onInteract(scene,entity,a.id)}>{a.label}<ArrowRight size={14}/></button>)}</div>}
        {!entity.actions.length&&entity.kind!=='merchant'&&<p className="object-stat">{entity.discovered?'Recorded in your journal.':'No available interactions.'}</p>}
      </div>}
      {scene.destinations.length>0&&<div className="nearby-paths"><span>Paths</span>{scene.destinations.map(destination=><button type="button" key={destination} disabled={locked} onClick={()=>{setSelected(null);onTravel(scene,destination);}}><Compass size={15}/>{destination}<ArrowRight size={14}/></button>)}</div>}
    </>}
  </section>;
}
