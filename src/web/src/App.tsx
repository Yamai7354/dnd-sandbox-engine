import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import Sidebar from './components/layout/Sidebar';
import Dashboard from './pages/Dashboard';
import CharacterSheet from './pages/CharacterSheet';
import MapView from './pages/MapView';
import { useGameState } from './hooks/useGameState';

function App() {
  const { isConnected } = useGameState(); // Bind global state

  return (
    <Router>
      <div className="app-layout">
        <Sidebar />
        <main className="content-area">
          {!isConnected && (
            <div style={{ padding: '1rem', background: 'rgba(255,50,50,0.1)', color: '#ff6b6b', borderRadius: '8px', marginBottom: '1rem' }}>
              Warning: Disconnected from D&D Engine. State will not sync.
            </div>
          )}
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/characters" element={<CharacterSheet />} />
            <Route path="/map" element={<MapView />} />
          </Routes>
        </main>
      </div>
    </Router>
  );
}

export default App;
