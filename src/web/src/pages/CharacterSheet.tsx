import React from 'react';
import GlassCard from '../components/ui/GlassCard';
import { useGameState } from '../hooks/useGameState';

const CharacterSheet = () => {
  const { state } = useGameState();
  const activeChar = state?.activeEntity || "Select a Character";

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem' }}>
      <div>
        <h1>Character Sheets</h1>
        <p className="text-muted">Viewing: <span className="text-gold">{activeChar}</span></p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(300px, 1fr) 2fr', gap: '1.5rem' }}>
        {/* Left Column: Stats & Portrait */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          <GlassCard title="Portrait">
             <div style={{ height: '200px', backgroundColor: 'rgba(0,0,0,0.5)', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-muted)' }}>
               [Character Image Pending]
             </div>
          </GlassCard>

          <GlassCard title="Core Stats">
             <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', textAlign: 'center' }}>
               <div className="glass-panel" style={{ padding: '1rem' }}>
                 <div className="text-muted" style={{ fontSize: '0.8rem' }}>STR</div>
                 <div className="text-gold" style={{ fontSize: '1.5rem' }}>16</div>
               </div>
               <div className="glass-panel" style={{ padding: '1rem' }}>
                 <div className="text-muted" style={{ fontSize: '0.8rem' }}>DEX</div>
                 <div className="text-gold" style={{ fontSize: '1.5rem' }}>14</div>
               </div>
               <div className="glass-panel" style={{ padding: '1rem' }}>
                 <div className="text-muted" style={{ fontSize: '0.8rem' }}>CON</div>
                 <div className="text-gold" style={{ fontSize: '1.5rem' }}>15</div>
               </div>
               <div className="glass-panel" style={{ padding: '1rem' }}>
                 <div className="text-muted" style={{ fontSize: '0.8rem' }}>INT</div>
                 <div className="text-gold" style={{ fontSize: '1.5rem' }}>10</div>
               </div>
             </div>
          </GlassCard>
        </div>

        {/* Right Column: Vitals & Inventory */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
          <GlassCard title="Vitals">
             <div style={{ marginBottom: '1rem' }}>
               <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
                 <span>Hit Points</span>
                 <span className="text-gold">45 / 50</span>
               </div>
               <div style={{ width: '100%', height: '12px', background: 'rgba(0,0,0,0.5)', borderRadius: '6px', overflow: 'hidden' }}>
                 <div style={{ width: '90%', height: '100%', background: '#ff3b30', transition: 'width 0.3s ease' }}></div>
               </div>
             </div>
             
             <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '1rem', textAlign: 'center' }}>
               <div>
                  <div className="text-muted" style={{ fontSize: '0.8rem' }}>Armor Class</div>
                  <div className="text-blue" style={{ fontSize: '1.25rem' }}>16</div>
               </div>
               <div>
                  <div className="text-muted" style={{ fontSize: '0.8rem' }}>Initiative</div>
                  <div className="text-blue" style={{ fontSize: '1.25rem' }}>+2</div>
               </div>
               <div>
                  <div className="text-muted" style={{ fontSize: '0.8rem' }}>Speed</div>
                  <div className="text-blue" style={{ fontSize: '1.25rem' }}>30ft</div>
               </div>
             </div>
          </GlassCard>

          <GlassCard title="Inventory">
            <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
              <li style={{ padding: '0.5rem 0', borderBottom: '1px solid var(--glass-border)', display: 'flex', justifyContent: 'space-between' }}>
                <span>Longsword</span> <span className="text-muted">1d8 Slashing</span>
              </li>
              <li style={{ padding: '0.5rem 0', borderBottom: '1px solid var(--glass-border)', display: 'flex', justifyContent: 'space-between' }}>
                <span>Health Potion</span> <span className="text-muted">Qty: 3</span>
              </li>
              <li style={{ padding: '0.5rem 0', display: 'flex', justifyContent: 'space-between' }}>
                <span>Gold Pieces</span> <span className="text-gold">145 gp</span>
              </li>
            </ul>
          </GlassCard>
        </div>
      </div>
    </div>
  );
};

export default CharacterSheet;
