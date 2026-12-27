import React, { useEffect, useState, useRef, useCallback } from 'react';
import { Image as ImageIcon, Upload, Copy, RefreshCw } from 'lucide-react';
import { apiHeaders } from '../apiHeaders';
import './asset-workshop.css';

const KINDS = ['location', 'npc', 'item', 'creature', 'hero', 'faction'];
const label = value => value === 'npc' ? 'NPC' : value[0].toUpperCase() + value.slice(1);

async function request(path, options = {}) {
  const headers = apiHeaders();
  if (options.body instanceof FormData) delete headers['Content-Type'];
  const response = await fetch(`/api/v2/assets/${path}`, { ...options, headers });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(typeof payload.detail === 'string' ? payload.detail : `HTTP ${response.status}`);
  }
  return response.json();
}

function ArtworkPreview({ digest, name, scope }) {
  const [url, setUrl] = useState('');
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl;
    setUrl(''); setFailed(false);
    if (digest) fetch(`/api/v2/assets/image/${encodeURIComponent(digest)}`, { headers: apiHeaders(), signal: controller.signal })
      .then(res => { if (!res.ok) throw new Error('Unable to load artwork'); return res.blob(); })
      .then(blob => { if (!controller.signal.aborted) { objectUrl = URL.createObjectURL(blob); setUrl(objectUrl); } })
      .catch(err => { if (err.name !== 'AbortError') setFailed(true); });
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [digest, scope]);
  return url ? <img className="asset-preview" src={url} alt={name} /> :
    <div className="asset-preview asset-placeholder"><ImageIcon size={24}/><span>{failed ? 'Preview unavailable' : digest ? 'Loading art…' : 'No artwork yet'}</span></div>;
}

export default function AssetWorkshopPanel({ refreshKey, onArtworkChanged }) {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState('all');
  const [tab, setTab] = useState('queue');
  const [error, setError] = useState('');
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const [libraryName, setLibraryName] = useState('');
  const [libraryKind, setLibraryKind] = useState('item');
  const [libraryFile, setLibraryFile] = useState(null);
  const fileRef = useRef(null);
  const requestId = useRef(0);
  const scopeParams = d => new URLSearchParams({ campaign_id: d.campaign_id, world_id: d.world_id });

  const refresh = useCallback(async () => {
    const id = ++requestId.current;
    setError(''); setBusy(true);
    try {
      const current = await request('workshop');
      const result = await request(`sync?${scopeParams(current)}`, { method: 'POST' });
      if (id === requestId.current) setData(result);
    } catch (err) { if (id === requestId.current) setError(err.message); }
    finally { if (id === requestId.current) setBusy(false); }
  }, []);
  useEffect(() => { refresh(); return () => { requestId.current++; }; }, [refresh, refreshKey]);

  const perform = async (action, message) => {
    setBusy(true); setError(''); setStatus('');
    try { await action(); setStatus(message); onArtworkChanged?.(); await refresh(); }
    catch (err) { setError(err.message); setBusy(false); }
  };
  const upload = (entity, file) => {
    if (!file || !data) return;
    const params = scopeParams(data); params.set('entity_key', entity.key);
    const body = new FormData(); body.append('file', file);
    perform(() => request(`import?${params}`, { method: 'POST', body }), 'Artwork saved.');
  };
  const assign = (entity, libraryId) => {
    if (!libraryId || !data) return;
    const params = scopeParams(data); params.set('entity_key', entity.key); params.set('library_id', libraryId);
    perform(() => request(`assign?${params}`, { method: 'POST' }), 'Library artwork assigned.');
  };
  const importLibrary = async e => {
    e.preventDefault();
    if (!libraryFile || !libraryName.trim() || !data) return;
    const params = scopeParams(data); params.set('name', libraryName.trim()); params.set('kind', libraryKind);
    const body = new FormData(); body.append('file', libraryFile);
    await perform(async () => {
      await request(`library/import?${params}`, { method: 'POST', body });
      setLibraryName(''); setLibraryFile(null); if (fileRef.current) fileRef.current.value = '';
    }, 'Reusable artwork added.');
  };
  const copyPrompt = async prompt => {
    setStatus('');
    try { await navigator.clipboard.writeText(prompt); setStatus('Prompt copied.'); }
    catch { setStatus('Select and copy the prompt text below.'); }
  };

  const entities = data?.entities || [];
  const library = data?.library || [];
  const pending = entities.filter(e => e.status === 'pending').length;
  const scope = data ? `${data.campaign_id}/${data.world_id}` : '';
  return <section className="asset-workshop">
    <div className="asset-workshop-intro"><div><h3>Asset Workshop</h3><p>Local artwork · no generation API</p></div><button type="button" className="asset-icon-button" onClick={refresh} disabled={busy} title="Refresh discovered entities" aria-label="Refresh"><RefreshCw size={17}/></button></div>
    {error && <p role="alert" className="asset-error">{error}</p>}
    {status && <p role="status" className="asset-status">{status}</p>}
    {!data && !error && <p>Loading artwork…</p>}
    {data && <>
      <div className="asset-summary"><span>{pending} pending</span><span>{entities.length - pending} ready</span><span>{library.length} reusable</span></div>
      <div className="asset-tabs"><button className={tab==='queue'?'active':''} onClick={()=>setTab('queue')}>World artwork</button><button className={tab==='library'?'active':''} onClick={()=>setTab('library')}>Library</button></div>
      {tab === 'queue' ? <>
        <label className="asset-filter">Filter <select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All known entities</option><option value="pending">Pending artwork</option><option value="ready">Ready artwork</option>{KINDS.map(k=><option key={k} value={k}>{label(k)}</option>)}</select></label>
        {entities.length === 0 && <p>Explore your world or create a character to discover entities eligible for artwork.</p>}
        {entities.filter(e=>filter==='all'||e.status===filter||e.kind===filter).map(entity => <article className="asset-card" key={entity.key}>
          <div className="asset-card-header"><ArtworkPreview digest={entity.digest} name={entity.name} scope={scope}/><div><span className="asset-kind">{label(entity.kind)} · {entity.aspect_ratio}</span><h4>{entity.name}</h4><span className={`asset-${entity.status}`}>{entity.bundled ? 'Bundled artwork' : entity.status === 'ready' ? `Ready · v${entity.versions.length}` : 'Awaiting artwork'}</span></div></div>
          <details><summary>Generation prompt</summary><textarea readOnly value={entity.prompt} rows={5} aria-label={`Prompt for ${entity.name}`}/><button type="button" onClick={()=>copyPrompt(entity.prompt)}><Copy size={14}/> Copy prompt</button></details>
          <label className={`asset-upload${busy?' disabled':''}`}><Upload size={15}/> {entity.digest ? 'Import new version' : 'Import generated art'}<input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy} onChange={e=>{upload(entity,e.target.files?.[0]);e.target.value='';}}/></label>
          {library.some(a=>a.kind===entity.kind) && <label className="asset-filter">Reuse artwork<select value="" disabled={busy} onChange={e=>assign(entity,e.target.value)}><option value="">Select library asset</option>{library.filter(a=>a.kind===entity.kind).map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label>}
        </article>)}
      </> : <>
        <form className="asset-card" onSubmit={importLibrary}><h4>Add reusable artwork</h4><p>Explicit library imports are shared across worlds in this campaign.</p><label>Name<input value={libraryName} onChange={e=>setLibraryName(e.target.value)} maxLength={120} required/></label><label>Type<select value={libraryKind} onChange={e=>setLibraryKind(e.target.value)}>{KINDS.map(k=><option key={k} value={k}>{label(k)}</option>)}</select></label><input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" required onChange={e=>setLibraryFile(e.target.files?.[0]||null)}/><button type="submit" disabled={busy||!libraryFile||!libraryName.trim()}><Upload size={15}/> Add to library</button></form>
        {library.map(a=><article key={a.id} className="asset-card asset-card-header"><ArtworkPreview digest={a.digest} name={a.name} scope={scope}/><div><span className="asset-kind">{label(a.kind)}</span><h4>{a.name}</h4></div></article>)}
      </>}
    </>}
  </section>;
}
