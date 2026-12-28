import React, { useState, useRef, useEffect } from 'react';
import { ArrowRight, BookOpen, Compass, Dices, Heart, Lightbulb, ChevronDown, ChevronUp, RotateCcw, RefreshCw } from 'lucide-react';
import AmbientAudioToggle from "./AmbientAudioToggle";
import { VoiceMicButton, SpeakButton } from './VoiceControls';
import { apiHeaders } from '../apiHeaders';
import SceneArtwork from './SceneArtwork';
import SceneObjects from './SceneObjects';

function renderInlineMarkdown(text) {
  const cleaned = (text || '').replace(/\[\s*cue\s*:\s*[^\]]+\]\s*/gi, '').trim();
  return cleaned.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) return <strong key={idx}>{part.slice(2,-2)}</strong>;
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) return <em key={idx}>{part.slice(1,-1)}</em>;
    return part;
  });
}

export default function ChatPanel({ onStateChanged, onBusyChange, refreshKey = 0, artworkRefreshKey = 0, genre, starterId, onCreateWorld, onReturnToMenu } = {}) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const [error, setError] = useState('');
  const [currentLocation, setCurrentLocation] = useState('');
  const [hp, setHp] = useState(20);
  const [maxHp, setMaxHp] = useState(20);
  const [playerDead, setPlayerDead] = useState(false);
  const [revision, setRevision] = useState(0);
  const [pendingRoll, setPendingRoll] = useState(null);
  const [autoRoll, setAutoRoll] = useState(() => localStorage.getItem('dnd_auto_roll') === 'true');
  const [suggestions, setSuggestions] = useState([]);
  const [showIdeas, setShowIdeas] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [speech, setSpeech] = useState(false);
  const scrollRef = useRef(null);
  const inputRef = useRef(null);
  const busyRef = useRef(false);
  const localActionIds = useRef({});

  const applySession = data => {
    setMessages(Array.isArray(data.messages) ? data.messages : []);
    setCurrentLocation(data.location || '');
    if (typeof data.hp === 'number') setHp(data.hp);
    if (typeof data.max_hp === 'number') setMaxHp(data.max_hp);
    if (typeof data.revision === 'number') setRevision(data.revision);
    setPlayerDead(Boolean(data.player_dead));
  };
  async function reloadSession() {
    const res = await fetch('/api/v2/dm/session', {headers:apiHeaders()});
    if (!res.ok) throw new Error('Could not load the current adventure.');
    applySession(await res.json());
  }
  useEffect(() => {
    let cancelled = false;
    setInitializing(true);
    setError('');
    setPendingRoll(null);
    setSuggestions([]);
    setShowIdeas(false);
    setShowHistory(false);
    (async () => {
      try {
        const res = await fetch('/api/v2/dm/session', {headers:apiHeaders()});
        if (!res.ok) throw new Error('Could not load the current adventure.');
        const data = await res.json();
        if (!cancelled) applySession(data);
      } catch (err) {
        if (!cancelled) setError(err.message || 'The game server is unavailable.');
      } finally {
        if (!cancelled) setInitializing(false);
      }
    })();
    return () => { cancelled = true; };
  }, [refreshKey]);
  useEffect(() => {
    let cancelled = false;
    fetch('/api/v2/speech/status', {headers:apiHeaders()}).then(r=>r.ok?r.json():null).then(data=>{
      if (!cancelled && data) setSpeech(Boolean(data.enabled));
    }).catch(()=>{});
    return () => {cancelled = true;};
  }, []);
  useEffect(() => { onBusyChange?.(loading || Boolean(pendingRoll) || initializing); }, [loading,pendingRoll,initializing,onBusyChange]);

  function updateVitals(data) {
    if (typeof data.hp === 'number') setHp(data.hp);
    if (typeof data.max_hp === 'number') setMaxHp(data.max_hp);
    if (typeof data.revision === 'number') setRevision(data.revision);
    if (typeof data.player_dead === 'boolean') setPlayerDead(data.player_dead);
    if (data.location) setCurrentLocation(data.location);
  }
  const handleSend = async (overrideText, opts = {}) => {
    const text = (overrideText ?? input).trim();
    if (!text || (busyRef.current && !opts.force) || playerDead || (pendingRoll && !opts.force) || initializing) return;
    busyRef.current = true;
    const userMsg = text;
    if (!opts.skipUserBubble) setMessages(prev => [...prev, {role:'user', content:userMsg}]);
    setInput('');
    setSuggestions([]);
    setShowIdeas(false);
    setShowHistory(false);
    setPendingRoll(null);
    setError('');
    setLoading(true);
    scrollRef.current?.scrollTo(0,0);
    let terminal = false;
    try {
      const turnId = opts.turnId || ('TRN-'+Date.now().toString(36).toUpperCase()+'-'+Math.random().toString(36).slice(2,6).toUpperCase());
      const payload = {
        message:userMsg, player_id:localStorage.getItem('dnd_player_id') || 'player_1',
        turn_id:turnId, expected_revision:revision, auto_roll:autoRoll,
        ...(opts.checkId ? {check_id:opts.checkId}:{}),
        ...(opts.rollCheck ? {roll_check:true}:{}),
        ...(opts.dc != null ? {dc:opts.dc}:{}),
        ...(opts.advantage ? {advantage:opts.advantage}:{})
      };
      const res = await fetch('/api/v2/dm/turn/stream', {method:'POST',headers:apiHeaders(),body:JSON.stringify(payload)});
      if (!res.ok || !res.body) {
        const details = await res.json().catch(()=>({}));
        throw new Error(details.detail || 'The scene could not be resolved.');
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let dmContent = '', buffer = '', metaRoll = null, started = false;
      outer: while (true) {
        const {done,value} = await reader.read();
        if (done) break;
        buffer += decoder.decode(value,{stream:true});
        const lines = buffer.split('\n');
        buffer = lines.pop();
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          let data; try {data = JSON.parse(line.slice(6));} catch {continue;}
          if (data.type === 'roll_required') {
            terminal = true; setPendingRoll(data); break outer;
          }
          if (data.type === 'meta') {
            if (data.roll) metaRoll = data.roll.summary;
            // Provisional vitals are not authoritative until the turn commits.
            continue;
          }
          if (data.type === 'error' || data.error) throw new Error(data.message || data.error || 'DM request failed.');
          if (data.type === 'done' || data.done) {
            terminal = true;
            updateVitals(data);
            const badges = [];
            if (metaRoll) badges.push(metaRoll);
            if (data.damage_taken > 0) badges.push('-'+data.damage_taken+' HP');
            if (data.player_dead) badges.push('Character defeated');
            const finalText = data.text || dmContent;
            if (finalText) setMessages(prev => started
              ? [...prev.slice(0,-1),{role:'dm',content:finalText,badges}]
              : [...prev,{role:'dm',content:finalText,badges}]);
            setSuggestions(data.player_dead ? [] : (data.suggested_actions || data.suggestions || []));
            if (data.revision != null) onStateChanged?.();
            break outer;
          }
          const tok = data.type === 'token' ? data.text : data.token;
          if (tok) {
            dmContent += tok;
            const entry = {role:'dm',content:dmContent,provisional:true};
            if (!started) {started = true; setMessages(prev=>[...prev,entry]);}
            else setMessages(prev=>[...prev.slice(0,-1),entry]);
          }
        }
      }
      if (!terminal) throw new Error('The scene was interrupted before the server confirmed the turn.');
    } catch(err) {
      setError(err.message || 'The connection was lost.');
      // Recover authoritative state instead of presenting a failed stream as story.
      try { await reloadSession(); } catch {setMessages(prev=>prev.filter(m=>!m.provisional));}
      if (!opts.skipUserBubble) setInput(userMsg);
    } finally {
      busyRef.current = false;
      setLoading(false);
    }
  };
  const handleRollPending = async () => {
    if (!pendingRoll || busyRef.current) return;
    busyRef.current = true; setLoading(true); setError('');
    try {
      if (!pendingRoll.check_id) throw new Error('Missing server check ID.');
      const r = await fetch('/api/v2/checks/'+encodeURIComponent(pendingRoll.check_id)+'/resolve',{method:'POST',headers:apiHeaders(),body:JSON.stringify({auto_roll:false})});
      if (!r.ok) throw new Error('Could not resolve the roll ('+r.status+').');
      await handleSend(pendingRoll.message,{force:true,skipUserBubble:true,turnId:pendingRoll.turn_id,checkId:pendingRoll.check_id,rollCheck:true,dc:pendingRoll.dc,advantage:pendingRoll.advantage});
    } catch(err) { setError(err.message); }
    finally { busyRef.current = false;setLoading(false); }
  };
  const handleStartStory = async () => {
    if (busyRef.current || initializing) return;
    busyRef.current = true; setLoading(true); setError(''); setSuggestions([]); setShowIdeas(false);
    try {
      const res = await fetch('/api/v2/dm/start',{
        method:'POST',headers:apiHeaders(),
        body:JSON.stringify({
          // Existing compiled worlds must not be replaced by a fresh genre blueprint.
          world_idea: currentLocation && !playerDead ? '' : (genre || localStorage.getItem('dnd_genre') || ''),
          player_id:localStorage.getItem('dnd_player_id') || 'player_1',
          new_run:playerDead
        })
      });
      if (!res.ok) {const details=await res.json().catch(()=>({}));throw new Error(details.detail || 'Could not open the scene.');}
      const data = await res.json();
      updateVitals({...data,location:data.starting_location});
      setMessages([{role:'dm',content:data.text}]);
      setSuggestions(data.suggested_actions || []);
      setShowHistory(false);
      onStateChanged?.();
      // Confirm the active revision, without replacing the new scene.
      const session = await fetch('/api/v2/dm/session',{headers:apiHeaders()});
      if (session.ok) updateVitals(await session.json());
    } catch(err) {setError(err.message);}
    finally {busyRef.current=false;setLoading(false);}
  };
  const handleLocalAction = async (scene, entity, action, destination = null) => {
    if (busyRef.current || initializing || pendingRoll || playerDead) return;
    busyRef.current = true; setLoading(true); setError(''); setShowHistory(false); setSuggestions([]); setShowIdeas(false);
    const key = entity ? entity.id + ':' + action : null;
    try {
      if (key && !localActionIds.current[key]) localActionIds.current[key] = globalThis.crypto.randomUUID?.() || Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
      const payload = destination ? {destination,expected_revision:scene.revision} : {campaign_id:scene.campaign_id,world_id:scene.world_id,entity_id:entity.id,action,action_id:localActionIds.current[key],expected_revision:scene.revision};
      const r = await fetch(destination?'/api/v2/travel':'/api/v2/scene/interact',{method:'POST',headers:apiHeaders(),body:JSON.stringify(payload)});
      const data = await r.json().catch(()=>({}));
      if (!r.ok) {
        if(r.status===400||r.status===409) delete localActionIds.current[key];
        throw new Error(data.detail || 'The interaction could not be completed.');
      }
      await reloadSession();
      if (key) delete localActionIds.current[key];
      onStateChanged?.();
      scrollRef.current?.scrollTo(0,0);
    } catch (err) {setError(err.message);try{await reloadSession();}catch{/* keep authoritative last view */}}
    finally {busyRef.current=false;setLoading(false);}
  };
  const lastUserMsg = [...messages].reverse().find(m => m.role === 'user' && m.content?.trim())?.content || '';
  const handleRegenerateTurn = async () => {
    if (!lastUserMsg || loading || pendingRoll || initializing || playerDead || busyRef.current) return;
    busyRef.current = true;
    setLoading(true);
    setError('');
    try {
      const res = await fetch('/api/v2/dm/undo', { method: 'POST', headers: apiHeaders() });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Could not undo turn (HTTP ${res.status}).`);
      await reloadSession();
      onStateChanged?.();
    } catch (err) {
      setError(err.message || 'Could not regenerate turn.');
      busyRef.current = false;
      setLoading(false);
      return;
    }
    busyRef.current = false;
    setLoading(false);
    await handleSend(lastUserMsg);
  };
  const handleResetWorld = async () => {
    if (loading || initializing || busyRef.current) return;
    if (!window.confirm('Reset this world and regenerate its seed skeleton? Current story progress in this slot will be cleared.')) return;
    busyRef.current = true;
    setLoading(true);
    setError('');
    try {
      const res = await fetch('/api/v2/dm/reset', {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ clear_lore: true, clear_character: false, reseed: true }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Reset failed (HTTP ${res.status}).`);
      setMessages([]);
      setSuggestions([]);
      setPendingRoll(null);
      setShowHistory(false);
      await reloadSession();
      onStateChanged?.();
    } catch (err) {
      setError(err.message || 'Could not reset world.');
    } finally {
      busyRef.current = false;
      setLoading(false);
    }
  };
  const last = messages.length-1;
  const sceneStart = last >= 0 && messages[last]?.role==='dm' && messages[last-1]?.role==='user' ? last-1 : Math.max(0,last);
  const visibleMessages = showHistory ? messages : messages.slice(sceneStart);
  const hasEarlier = sceneStart > 0;
  const ready = !loading && !pendingRoll && !initializing && !playerDead;
  const localWorld = (starterId==='open_road'||starterId==='dying_kingdom'||genre==='Custom world') && !showHistory && !initializing && !playerDead;
  const toggleHistory = () => {setShowHistory(v=>!v); scrollRef.current?.scrollTo(0,0);};
  return (
    <section className="scene-reader" aria-label="Adventure scene">
      <header className="scene-header">
        <div className="scene-place"><Compass size={19} strokeWidth={1.5}/><span>{currentLocation || 'Adventure'}</span></div>
        <div className="scene-status">
          {localWorld && <button type="button" className="quiet-button nearby-jump" aria-label="Jump to nearby objects" onClick={()=>scrollRef.current?.querySelector('.nearby-world')?.scrollIntoView({block:'start',behavior:'instant'})}><Compass size={16}/><span>Nearby</span></button>}
          <span className={'health-indicator'+(playerDead?' health-dead':'')} title={'Health '+hp+' of '+maxHp}><Heart size={16}/><span>{hp}<span className="muted"> / {maxHp}</span></span></span>
          <button className="quiet-button dice-toggle" type="button" aria-pressed={autoRoll} disabled={loading || !!pendingRoll} title="Toggle automatic dice" onClick={()=>setAutoRoll(prev=>{localStorage.setItem('dnd_auto_roll',String(!prev));return !prev;})}><Dices size={17}/><span>{autoRoll?'Auto dice':'Manual dice'}</span></button>
          <button className="quiet-button" type="button" disabled={!ready || !lastUserMsg} title="Undo and regenerate the last turn" aria-label="Regenerate turn" onClick={handleRegenerateTurn}><RefreshCw size={15}/><span>Regenerate</span></button>
          <button className="quiet-button" type="button" disabled={loading || initializing} title="Reset world and regenerate seed skeleton" aria-label="Reset world" onClick={handleResetWorld}><RotateCcw size={15}/><span>Reset</span></button>
        </div>
      </header>
      <div className="scene-scroll" ref={scrollRef}>
        <div className={'reading-column'+(localWorld?' stoneglass-reading':'')}>
          <div className="story-column">
          {hasEarlier && <button type="button" className="history-button" onClick={toggleHistory}>{showHistory?<ChevronUp size={15}/>:<ChevronDown size={15}/>} {showHistory?'Return to current scene':'Earlier story'}</button>}
          {!showHistory && <SceneArtwork location={currentLocation} starterId={starterId} refreshKey={`${refreshKey}:${artworkRefreshKey}`}/>}
          {!initializing && !messages.length && !loading && <div className="empty-scene">
            <BookOpen size={38} strokeWidth={1.25}/>
            <h1>{currentLocation ? 'Your adventure awaits' : 'The story begins here'}</h1>
            <p>{currentLocation ? 'Step into the world and see what happens.' : 'Begin an adventure or create a world of your own.'}</p>
            <div className="empty-actions"><button type="button" className="primary-action" onClick={handleStartStory}>Begin adventure <ArrowRight size={17}/></button><button type="button" className="quiet-button" onClick={onCreateWorld}>Create a world</button></div>
          </div>}
          {initializing && <p className="scene-wait" role="status">Opening your adventure...</p>}
          {visibleMessages.map((msg,i)=>{
            const isPlayer=msg.role==='user';
            return <article key={(showHistory?0:sceneStart)+i} className={'story-entry '+(isPlayer?'player-action':'narrator')+(msg.provisional?' provisional':'')}>
              {isPlayer ? <div className="action-text"><span className="action-label">You</span><p>{msg.content}</p></div> : <>
                {msg.badges?.length>0 && <div className="mechanic-line">{msg.badges.map((b,j)=><span key={j}>{b}</span>)}</div>}
                <div className="story-prose">{renderInlineMarkdown(msg.content)}{msg.provisional && <span className="typing-caret" aria-hidden="true"/>}</div>
                {speech && !msg.provisional && msg.content && <div className="story-audio"><SpeakButton text={msg.content}/></div>}
              </>}
            </article>;
          })}
          {loading && !visibleMessages.some(m=>m.provisional) && <p role="status" className="scene-wait">The scene unfolds<span className="loading-dots"/></p>}
          {playerDead && !loading && <div className="defeat-notice"><p>Your character has fallen.</p><button type="button" onClick={onReturnToMenu} className="primary-action">Choose a new adventure <ArrowRight size={17}/></button></div>}
          {error && <div className="scene-error" role="alert">{error}</div>}
          </div>
          {localWorld && <SceneObjects revision={revision} refreshKey={`${refreshKey}:${artworkRefreshKey}`} disabled={!ready} onInteract={(scene,entity,action)=>handleLocalAction(scene,entity,action)} onTravel={(scene,destination)=>handleLocalAction(scene,null,null,destination)}/>}
        </div>
      </div>
      <footer className="action-footer">
        <div className="action-column">
          <AmbientAudioToggle/>
          {pendingRoll && <div className="roll-request"><Dices size={22}/><div><strong>{pendingRoll.label}</strong><small>{pendingRoll.dc != null?'Difficulty '+pendingRoll.dc:'Ability check'}{pendingRoll.advantage?' · '+pendingRoll.advantage:''}</small></div><button type="button" className="primary-action" onClick={handleRollPending} disabled={loading}>Roll dice</button></div>}
          {suggestions.length>0 && ready && <div className="ideas-area">
            <button type="button" className="quiet-button ideas-toggle" onClick={()=>setShowIdeas(v=>!v)} aria-expanded={showIdeas} aria-controls="suggested-actions"><Lightbulb size={16}/> {showIdeas?'Hide suggested actions':'Show suggested actions'}</button>
            <div id="suggested-actions" className="reader-suggestions" hidden={!showIdeas}>{showIdeas && suggestions.map((s,i)=><button key={i} type="button" onClick={()=>handleSend(s)}>{s}<ArrowRight size={13}/></button>)}</div>
          </div>}
          <form className="action-composer" onSubmit={e=>{e.preventDefault();handleSend();}}>
            {speech && <VoiceMicButton disabled={!ready} onTranscript={text=>setInput(prev=>(prev?prev+' ':'')+text)}/>}
            <textarea ref={inputRef} rows={2} aria-label="Your action" placeholder={playerDead?'Your adventure has ended.':pendingRoll?'Roll to continue…':loading?'Resolving your action…':'What do you do?'} value={input} disabled={!ready} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();handleSend();}}}/>
            <button className="primary-action send-action" type="submit" aria-label="Send action" disabled={!ready || !input.trim()}><ArrowRight size={23}/></button>
          </form>
        </div>
      </footer>
    </section>
  );
}
