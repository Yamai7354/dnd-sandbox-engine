import React, { useState } from 'react';
import { MessageSquare, Sliders, Dices } from 'lucide-react';
import GenreSelect from './components/GenreSelect';
import ChatPanel from './components/ChatPanel';
import RulesPanel from './components/RulesPanel';
import DiceRoller from './components/DiceRoller';
import OnboardingModal from './components/OnboardingModal';

const NAV_TABS = [
  { id: 'chat',  Icon: MessageSquare, label: 'Play' },
  { id: 'rules', Icon: Sliders,       label: 'Rules' },
  { id: 'dice',  Icon: Dices,         label: 'Dice' },
];

function App() {
  const [showOnboarding, setShowOnboarding] = useState(() => !localStorage.getItem('dnd_onboarded'));
  const [activeTab, setActiveTab] = useState('chat');
  const [genre, setGenre] = useState(() => localStorage.getItem('dnd_genre') || '');

  const handleGenreSelect = (id) => {
    localStorage.setItem('dnd_genre', id);
    setGenre(id);
  };
  const handleChangeWorld = () => {
    localStorage.removeItem('dnd_genre');
    setGenre('');
  };

  if (!genre) {
    return <GenreSelect onSelect={handleGenreSelect} />;
  }

  return (
    <div className="app-container">
      {showOnboarding && <OnboardingModal onClose={() => setShowOnboarding(false)} />}

      {/* ── Left: Streaming DM Chat ── */}
      <div className={`col-chat${activeTab === 'chat' ? ' mob-show' : ''}`}>
        <ChatPanel />
      </div>

      {/* ── Right: Rules, Voice, Lorebook, Clocks & Dice ── */}
      <div className={`col-side${activeTab !== 'chat' ? ' mob-show' : ''}`}>
        <div className={`tab-group${activeTab === 'rules' ? ' tab-visible' : ''}`}>
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: '8px' }}>
            <button
              type="button"
              onClick={handleChangeWorld}
              style={{
                padding: '6px 10px',
                borderRadius: '6px',
                border: '1px solid rgba(255,255,255,0.12)',
                background: 'rgba(255,255,255,0.05)',
                color: 'var(--text-secondary)',
                fontSize: '0.72rem',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Change World
            </button>
          </div>
          <RulesPanel />
        </div>

        <div className={`tab-group${activeTab === 'dice' ? ' tab-visible' : ''}`}>
          <DiceRoller />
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
