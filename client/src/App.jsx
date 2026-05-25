import React, { useState } from 'react';
import { MessageSquare, User, Backpack, Globe, BookOpen } from 'lucide-react';
import GenreSelect from './components/GenreSelect';
import ChatPanel from './components/ChatPanel';
import WorldStatus from './components/WorldStatus';
import DiceRoller from './components/DiceRoller';
import DynamicMap from './components/DynamicMap';
import CardOverlay from './components/CardOverlay';
import NotificationToast from './components/NotificationToast';
import InventoryPanel from './components/InventoryPanel';
import JournalPanel from './components/JournalPanel';
import CharacterCreator from './components/CharacterCreator';
import StoryTracker from './components/StoryTracker';
import CombatPanel from './components/CombatPanel';
import ReputationPanel from './components/ReputationPanel';
import WorldBuilder from './components/WorldBuilder';
import CampaignManager from './components/CampaignManager';
import CharacterHUD from './components/CharacterHUD';
import TravelPanel from './components/TravelPanel';

const NAV_TABS = [
  { id: 'chat',  Icon: MessageSquare, label: 'Chat'  },
  { id: 'stats', Icon: User,          label: 'Stats' },
  { id: 'bag',   Icon: Backpack,      label: 'Bag'   },
  { id: 'world', Icon: Globe,         label: 'World' },
  { id: 'log',   Icon: BookOpen,      label: 'Log'   },
];

const toggleBtnStyle = (active) => ({
  flex: 1, padding: '7px', borderRadius: '6px', border: 'none', cursor: 'pointer',
  background: active ? 'rgba(139,92,246,0.2)' : 'rgba(255,255,255,0.05)',
  color: active ? 'var(--accent-purple)' : 'var(--text-secondary)',
  fontSize: '0.72rem', fontWeight: 600, transition: '0.2s',
});

function App() {
  const [activeCard, setActiveCard] = useState(null);
  const [showForge, setShowForge] = useState(false);
  const [showWorldBuilder, setShowWorldBuilder] = useState(false);
  const [showCampaign, setShowCampaign] = useState(false);
  const [activeTab, setActiveTab] = useState('chat');
  const [genre, setGenre] = useState(() => localStorage.getItem('dnd_genre') || '');

  const handleGenreSelect = (id) => setGenre(id);
  const handleChangeWorld = () => {
    localStorage.removeItem('dnd_genre');
    setGenre('');
  };

  if (!genre) {
    return <GenreSelect onSelect={handleGenreSelect} />;
  }

  return (
    <div className="app-container">
      <NotificationToast />
      <CombatPanel />

      {/* ── Left: chat ── */}
      <div className={`col-chat${activeTab === 'chat' ? ' mob-show' : ''}`}>
        <ChatPanel />
      </div>

      {/* ── Right: panels ── */}
      <div className={`col-side${activeTab !== 'chat' ? ' mob-show' : ''}`}>

        {/* STATS tab — character info + setup toggles */}
        <div className={`tab-group${activeTab === 'stats' ? ' tab-visible' : ''}`}>
          <CharacterHUD />
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            {[
              { label: 'Character',   active: showForge,        toggle: () => setShowForge(v => !v) },
              { label: 'World Setup', active: showWorldBuilder,  toggle: () => setShowWorldBuilder(v => !v) },
              { label: 'Save / Load', active: showCampaign,      toggle: () => setShowCampaign(v => !v) },
            ].map(({ label, active, toggle }) => (
              <button key={label} onClick={toggle} style={toggleBtnStyle(active)}>
                {active ? `Close ${label}` : label}
              </button>
            ))}
            <button onClick={handleChangeWorld} style={toggleBtnStyle(false)}>
              Change World
            </button>
          </div>
          {showForge && <CharacterCreator />}
          {showWorldBuilder && <WorldBuilder />}
          {showCampaign && <CampaignManager />}
        </div>

        {/* WORLD tab — game world info */}
        <div className={`tab-group${activeTab === 'world' ? ' tab-visible' : ''}`}>
          <WorldStatus />
          <DiceRoller />
          <TravelPanel />
          <StoryTracker />
        </div>

        {/* BAG tab — inventory + faction standing */}
        <div className={`tab-group${activeTab === 'bag' ? ' tab-visible' : ''}`}>
          <ReputationPanel />
          <InventoryPanel />
        </div>

        {/* LOG tab — journal + map */}
        <div className={`tab-group${activeTab === 'log' ? ' tab-visible' : ''}`}>
          <JournalPanel />
          <DynamicMap />
        </div>

      </div>

      {/* ── Mobile bottom nav ── */}
      <nav className="mobile-nav">
        {NAV_TABS.map(({ id, Icon, label }) => (
          <button
            key={id}
            className={`mobile-tab-btn${activeTab === id ? ' active' : ''}`}
            onClick={() => setActiveTab(id)}
          >
            <Icon size={20} />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      {activeCard && (
        <CardOverlay
          type={activeCard.type}
          data={activeCard.data}
          onClose={() => setActiveCard(null)}
        />
      )}
    </div>
  );
}

export default App;
