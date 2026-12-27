import React, { useState, useCallback, useEffect, useRef } from 'react';
import { BookOpen, Compass, Shield, NotebookPen, Sliders, Dices, Home, Image, X } from 'lucide-react';
import LaunchMenu from './components/LaunchMenu';
import ChatPanel from './components/ChatPanel';
import WorldMapPanel from './components/WorldMapPanel';
import CharacterPanel from './components/CharacterPanel';
import JournalPanel from './components/JournalPanel';
import RulesPanel from './components/RulesPanel';
import DiceRoller from './components/DiceRoller';
import AssetWorkshopPanel from './components/AssetWorkshopPanel';
import DiagnosticsPanel from './components/DiagnosticsPanel';

const NAV = [
  { id: 'scene', Icon: BookOpen, label: 'Scene' },
  { id: 'map', Icon: Compass, label: 'Map' },
  { id: 'hero', Icon: Shield, label: 'Hero' },
  { id: 'journal', Icon: NotebookPen, label: 'Journal' },
  { id: 'assets', Icon: Image, label: 'Artwork' },
  { id: 'rules', Icon: Sliders, label: 'Rules' },
  { id: 'dice', Icon: Dices, label: 'Dice' },
  { id: 'menu', Icon: Home, label: 'Main menu' },
];

function App() {
  const [session, setSession] = useState(null);
  const [menuPage, setMenuPage] = useState('main');
  const [panel, setPanel] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [sceneRefreshKey, setSceneRefreshKey] = useState(0);
  const [artworkRefreshKey, setArtworkRefreshKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const closeRef = useRef(null);
  const triggerRef = useRef(null);

  const bumpRefresh = useCallback(() => setRefreshKey(k => k + 1), []);
  const externalChange = useCallback(() => {
    setRefreshKey(k => k + 1);
    setSceneRefreshKey(k => k + 1);
  }, []);
  const closePanel = useCallback(() => {
    setPanel(null);
    triggerRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!panel) return;
    closeRef.current?.focus();
    const escape = e => { if (e.key === 'Escape') closePanel(); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [panel, closePanel]);

  const returnToMenu = (page = 'main') => { setPanel(null); setSession(null); setMenuPage(page); setBusy(false); };
  const isDiagnostics = typeof window !== 'undefined' && (
    window.location.search.includes('diagnostics=1') || window.location.hash === '#diagnostics'
  );
  if (isDiagnostics) {
    return (
      <DiagnosticsPanel
        onExit={() => {
          window.history.replaceState({}, '', window.location.pathname);
          window.location.reload();
        }}
      />
    );
  }
  if (!session) return <LaunchMenu initialPage={menuPage} onEnter={next => {setPanel(null);setBusy(true);setSession(next);setMenuPage('main');}}/>;

  const current = NAV.find(tab => tab.id === panel);
  return (
    <div className="reading-app">
      <nav className="game-rail" aria-label="Game navigation">
        <div className="game-brand" aria-label="Noesis"><Compass size={25} strokeWidth={1.5}/><span>NOESIS</span></div>
        <div className="game-nav-items">
          {NAV.map(({id, Icon, label}) => (
            <button key={id} type="button" className={'game-nav-item' + ((panel || 'scene') === id ? ' selected' : '')}
              aria-current={(panel || 'scene') === id ? 'page' : undefined}
              aria-label={label} title={label} disabled={busy && id !== 'scene'}
              onClick={e => {
                triggerRef.current = e.currentTarget;
                if (id === 'menu') returnToMenu();
                else if (id === 'scene' || panel === id) closePanel();
                else setPanel(id);
              }}>
              {React.createElement(Icon, {size:21, strokeWidth:1.65})}<span>{id === 'menu' ? 'Menu' : label}</span>
            </button>
          ))}
        </div>
      </nav>
      <main className="reading-main">
        <ChatPanel key={session.campaign_id+'/'+session.world_id} onStateChanged={bumpRefresh} refreshKey={sceneRefreshKey} artworkRefreshKey={artworkRefreshKey} onBusyChange={setBusy} genre={session.genre} starterId={session.starter_id} onCreateWorld={() => returnToMenu('create')} onReturnToMenu={() => returnToMenu('select')}/>
      </main>
      {panel && (
        <>
          <button type="button" className="tool-scrim" onClick={closePanel} aria-label="Close tool panel" tabIndex={-1}/>
          <aside className="tool-drawer" aria-label={current?.label}>
            <header className="tool-drawer-header"><h2>{current?.label}</h2><button ref={closeRef} type="button" className="icon-button" onClick={closePanel} aria-label="Close panel"><X size={22}/></button></header>
            <div className="tool-drawer-body">
              {panel === 'map' && <WorldMapPanel refreshKey={refreshKey} starterId={session.starter_id} onTraveled={() => {externalChange();closePanel();}}/>}
              {panel === 'hero' && <CharacterPanel refreshKey={refreshKey} onStateChanged={externalChange} starterId={session.starter_id}/>}
              {panel === 'journal' && <JournalPanel refreshKey={refreshKey}/>}
              {panel === 'assets' && <AssetWorkshopPanel refreshKey={refreshKey} onArtworkChanged={() => setArtworkRefreshKey(k => k + 1)}/>}
              {panel === 'rules' && <RulesPanel/>}
              {panel === 'dice' && <DiceRoller/>}
            </div>
          </aside>
        </>
      )}
    </div>
  );
}
export default App;
