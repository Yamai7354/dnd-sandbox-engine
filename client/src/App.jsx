import React, { useState, useEffect } from 'react';
import { MessageSquare, User, Backpack, Globe, BookOpen } from 'lucide-react';
import GenreSelect from './components/GenreSelect';
import ChatPanel from './components/ChatPanel';
import RegionalTracker from './components/RegionalTracker';
import DiceRoller from './components/DiceRoller';
import DynamicMap from './components/DynamicMap';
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
import RegionalMap from './components/RegionalMap';
import NPCPanel from './components/NPCPanel';
import QuestPanel from './components/QuestPanel';
import OnboardingModal from './components/OnboardingModal';
import DevPanel from './components/DevPanel';
import RulesPanel from './components/RulesPanel';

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
  const [showForge, setShowForge] = useState(false);
  const [showWorldBuilder, setShowWorldBuilder] = useState(false);
  const [showCampaign, setShowCampaign] = useState(false);
  const [showNPCs, setShowNPCs] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(() => !localStorage.getItem('dnd_onboarded'));
  const [showDev, setShowDev] = useState(false);
  const [showRules, setShowRules] = useState(false);
  const [activeTab, setActiveTab] = useState('chat');

  // Secret developer panel — Ctrl+Shift+D
  useEffect(() => {
    const handler = (e) => {
      if (e.ctrlKey && e.shiftKey && e.key === 'D') {
        e.preventDefault();
        setShowDev(prev => !prev);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);
  const [genre, setGenre] = useState(() => localStorage.getItem('dnd_genre') || '');

  const handleGenreSelect = (id) => { localStorage.setItem('dnd_genre', id); setGenre(id); };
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
      {showNPCs && <NPCPanel onClose={() => setShowNPCs(false)} />}
      {showOnboarding && <OnboardingModal onClose={() => setShowOnboarding(false)} />}
      {showDev && <DevPanel onClose={() => setShowDev(false)} />}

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
              { label: 'Rules',       active: showRules,        toggle: () => setShowRules(v => !v) },
              { label: 'World',       active: showWorldBuilder, toggle: () => setShowWorldBuilder(v => !v) },
              { label: 'Saves',       active: showCampaign,     toggle: () => setShowCampaign(v => !v) },
            ].map(({ label, active, toggle }) => (
              <button key={label} onClick={toggle} style={{ ...toggleBtnStyle(active), whiteSpace: 'nowrap' }}>
                {active ? `Close ${label}` : label}
              </button>
            ))}
            <button onClick={handleChangeWorld} style={toggleBtnStyle(false)}>
              Change World
            </button>
          </div>
          {showForge && <CharacterCreator />}
          {showRules && <RulesPanel />}
          {showWorldBuilder && <WorldBuilder />}
          {showCampaign && <CampaignManager />}
        </div>

        {/* WORLD tab — game world info */}
        <div className={`tab-group${activeTab === 'world' ? ' tab-visible' : ''}`}>
          <RegionalTracker />
          <div style={{ display: 'flex', gap: '8px' }}>
            <button onClick={() => setShowNPCs(true)} style={toggleBtnStyle(false)}>
              Talk to NPC
            </button>
          </div>
          <RegionalMap />
          <TravelPanel />
          <QuestPanel />
          <DiceRoller />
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

    </div>
  );
}

export default App;
