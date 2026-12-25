import React, { useState } from 'react';
import { Dices, Swords } from 'lucide-react';
import { apiHeaders } from '../apiHeaders';

const API = '';

const SKILLS = [
  '', 'athletics', 'acrobatics', 'stealth', 'perception', 'persuasion',
  'deception', 'arcana', 'history', 'survival', 'medicine', 'intimidation', 'insight',
];

export default function DiceRoller() {
  const [result, setResult] = useState(null);
  const [rolling, setRolling] = useState(false);
  const [modifier, setModifier] = useState(0);
  const [skill, setSkill] = useState('');
  const [dc, setDc] = useState(12);
  const [skillResult, setSkillResult] = useState(null);
  const [combatStatus, setCombatStatus] = useState(null);

  const rollDice = async (sides) => {
    setRolling(true);
    setSkillResult(null);
    try {
      const res = await fetch(`${API}/api/roll`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sides, modifier: parseInt(modifier) || 0 }),
      });
      const data = await res.json();
      setTimeout(() => { setResult(data); setRolling(false); }, 400);
      setCombatStatus(null);
    } catch { setRolling(false); }
  };

  const doSkillCheck = async () => {
    setRolling(true);
    setSkillResult(null);
    try {
      const res = await fetch(`${API}/api/v2/roll`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({
          label: skill ? `${skill} check` : 'Skill check',
          modifier: parseInt(modifier) || 0,
          dc: parseInt(dc) || null,
        }),
      });
      const data = await res.json();
      const passed = data.outcome === 'critical_success' || data.outcome === 'success' || data.outcome === 'partial';
      const normalized = {
        passed,
        outcome: data.outcome,
        base_roll: data.rolls?.join('+') || '0',
        modifier: data.modifier,
        total: data.total,
        difficulty: data.target ?? dc,
        summary: data.summary,
      };
      setTimeout(() => { setSkillResult(normalized); setRolling(false); }, 300);
      setCombatStatus(null);
    } catch { setRolling(false); }
  };

  const startCombat = async () => {
    try {
      const res = await fetch(`${API}/api/combat/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ difficulty: 'Medium' }),
      });
      const data = await res.json();
      if (data.error) {
        setCombatStatus({ error: data.error });
      } else {
        const firstEnemy = Object.values(data.participants || {}).find(p => !p.is_player);
        setCombatStatus({ ok: true, enemy: firstEnemy?.name || 'enemy', combatId: data.combat_id });
      }
    } catch (err) { console.error(err); }
  };

  const inputSm = {
    padding: '4px 6px', borderRadius: '4px', width: '56px', textAlign: 'center',
    background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)', fontSize: '0.75rem', outline: 'none',
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem', marginTop: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '8px' }}>
        <Dices size={16} color="var(--accent-purple)" />
        <span style={{ fontSize: '0.875rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>Dice Roller</span>
      </div>

      {/* Modifier row */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '8px', fontSize: '0.7rem', color: 'var(--text-secondary)' }}>
        <span>Bonus:</span>
        <input
          type="number"
          value={modifier}
          onChange={e => setModifier(e.target.value)}
          style={inputSm}
        />
      </div>

      {/* Dice buttons */}
      <div className="dice-controller">
        {[20, 12, 8, 6, 4].map(s => (
          <button key={s} className="dice-btn" onClick={() => rollDice(s)}>d{s}</button>
        ))}
        <div className={`dice-result ${rolling ? 'rolling' : ''} ${result?.is_critical_success ? 'crit-success' : ''} ${result?.is_critical_failure ? 'crit-fail' : ''}`}>
          {result ? result.total : '-'}
        </div>
      </div>
      {result && (
        <div style={{ textAlign: 'center', fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '4px' }}>
          Rolled: {result.base} | Bonus: {result.modifier}
          {result.is_critical_success && <span style={{ color: 'var(--accent-green)', marginLeft: '4px' }}>(Crit!)</span>}
          {result.is_critical_failure && <span style={{ color: 'var(--accent-red)', marginLeft: '4px' }}>(Fumble!)</span>}
        </div>
      )}

      {/* Skill check row */}
      <div style={{ marginTop: '10px', borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '10px' }}>
        <div style={{ display: 'flex', gap: '6px', alignItems: 'center', flexWrap: 'wrap' }}>
          <select
            value={skill}
            onChange={e => setSkill(e.target.value)}
            style={{ ...inputSm, width: 'auto', fontSize: '0.68rem' }}
          >
            {SKILLS.map(s => <option key={s} value={s}>{s || 'No skill'}</option>)}
          </select>
          <span style={{ fontSize: '0.65rem', color: '#555' }}>DC</span>
          <input type="number" value={dc} onChange={e => setDc(e.target.value)} style={{ ...inputSm, width: '44px' }} />
          <button
            onClick={doSkillCheck}
            disabled={rolling}
            style={{ padding: '4px 8px', borderRadius: '4px', border: 'none', cursor: 'pointer', background: 'rgba(59,130,246,0.2)', color: 'var(--accent-blue)', fontSize: '0.7rem' }}
          >
            Check
          </button>
        </div>
        {skillResult && (
          <div style={{ marginTop: '6px', fontSize: '0.7rem', padding: '4px 8px', borderRadius: '4px', background: skillResult.passed ? 'rgba(34,197,94,0.08)' : 'rgba(239,68,68,0.08)' }}>
            <span style={{ fontWeight: 600, color: skillResult.passed ? '#22c55e' : '#ef4444' }}>
              {skillResult.passed ? '✓ Success' : '✗ Fail'}
            </span>
            {' '}— rolled {skillResult.base_roll} + {skillResult.modifier} = {skillResult.total} vs DC {skillResult.difficulty}
            {skillResult.skill_improved && <span style={{ color: 'var(--accent-purple)', marginLeft: '6px' }}>Skill improved!</span>}
          </div>
        )}
      </div>

      {/* Manual combat trigger */}
      <div style={{ marginTop: '10px', borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '10px' }}>
        <button
          onClick={startCombat}
          style={{
            width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px',
            padding: '6px', borderRadius: '4px', border: 'none', cursor: 'pointer',
            background: 'rgba(239,68,68,0.12)', color: 'var(--accent-red)', fontSize: '0.72rem', fontWeight: 600,
          }}
        >
          <Swords size={12} />
          Start a Fight
        </button>
        {combatStatus && (
          <div style={{
            marginTop: '6px', fontSize: '0.68rem', padding: '5px 7px', borderRadius: '4px',
            background: combatStatus.error ? 'rgba(239,68,68,0.08)' : 'rgba(34,197,94,0.08)',
            color: combatStatus.error ? 'var(--accent-red)' : 'var(--accent-green)',
          }}>
            {combatStatus.error ? combatStatus.error : `Combat started: ${combatStatus.enemy}`}
          </div>
        )}
      </div>
    </div>
  );
}
