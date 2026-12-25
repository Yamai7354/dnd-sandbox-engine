import React from 'react';
import { X, MessageSquare, Globe, Backpack, Swords, Scroll } from 'lucide-react';

const STEPS = [
  { Icon: MessageSquare, color: 'var(--accent-purple)', title: 'Chat with the DM', body: 'Type anything in the Chat tab. Describe your actions, ask questions, or just say what your character does — the AI DM responds in real time.' },
  { Icon: Globe, color: 'var(--accent-blue)', title: 'Explore the World', body: 'The World tab shows your map, active story arcs, faction standings, and quest board. Use the Travel panel to move between locations.' },
  { Icon: Swords, color: '#ef4444', title: 'Fight & Survive', body: 'Encounters start automatically when you travel. Choose Attack, Spell, Item, or Dodge. Defeat enemies to earn XP and loot.' },
  { Icon: Backpack, color: '#f59e0b', title: 'Manage Your Gear', body: 'Bag tab holds your inventory. Buy and sell at settlements. Consumables (potions, bombs) appear as options during combat.' },
  { Icon: Scroll, color: '#22c55e', title: 'Rest & Grow', body: 'Take a Short Rest to recover some HP, or a Long Rest to fully heal and refill spell slots. Skill checks, exploration, and victories all award XP.' },
];

export default function OnboardingModal({ onClose }) {
  const [step, setStep] = React.useState(0);
  const isLast = step === STEPS.length - 1;
  const { Icon, color, title, body } = STEPS[step];

  const finish = () => {
    localStorage.setItem('dnd_onboarded', '1');
    onClose();
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 300,
      background: 'rgba(0,0,0,0.75)', display: 'flex', alignItems: 'center', justifyContent: 'center',
      padding: '1rem',
    }}>
      <div className="glass-panel" style={{ width: '100%', maxWidth: '380px', padding: '1.5rem', position: 'relative' }}>
        <button
          onClick={finish}
          title="Skip tutorial"
          style={{ position: 'absolute', top: '10px', right: '10px', background: 'none', border: 'none', cursor: 'pointer', color: '#555' }}
        >
          <X size={14} />
        </button>

        <div style={{ textAlign: 'center', marginBottom: '1.25rem' }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', width: '48px', height: '48px', borderRadius: '50%', background: `${color}22`, border: `1px solid ${color}44`, marginBottom: '0.75rem' }}>
            <Icon size={22} color={color} />
          </div>
          <h2 style={{ margin: 0, fontSize: '1rem', fontWeight: 700, color: 'var(--text-primary)' }}>{title}</h2>
          <p style={{ margin: '0.5rem 0 0', fontSize: '0.78rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>{body}</p>
        </div>

        {/* Step dots */}
        <div style={{ display: 'flex', justifyContent: 'center', gap: '6px', marginBottom: '1rem' }}>
          {STEPS.map((_, i) => (
            <div key={i} style={{ width: '6px', height: '6px', borderRadius: '50%', background: i === step ? 'var(--accent-purple)' : 'rgba(255,255,255,0.15)', transition: 'background 0.2s' }} />
          ))}
        </div>

        <div style={{ display: 'flex', gap: '8px' }}>
          {step > 0 && (
            <button
              onClick={() => setStep(s => s - 1)}
              style={{ flex: 1, padding: '8px', borderRadius: '6px', border: '1px solid rgba(255,255,255,0.1)', background: 'rgba(255,255,255,0.05)', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '0.75rem' }}
            >
              Back
            </button>
          )}
          <button
            onClick={isLast ? finish : () => setStep(s => s + 1)}
            style={{ flex: 2, padding: '8px', borderRadius: '6px', border: 'none', background: 'var(--accent-purple)', color: '#fff', cursor: 'pointer', fontSize: '0.75rem', fontWeight: 600 }}
          >
            {isLast ? 'Start Adventure' : 'Next →'}
          </button>
        </div>
      </div>
    </div>
  );
}
