import React, { useState, useEffect, useRef } from 'react';
import { Sword, Shield, Zap, AlertTriangle, CheckCircle2, Loader2, LogOut } from 'lucide-react';

const API = 'http://localhost:8000';
const POLL_MS = 2500;

function HPBar({ hp, maxHp, color = 'var(--accent-red)' }) {
  const pct = maxHp > 0 ? Math.max(0, (hp / maxHp) * 100) : 0;
  return (
    <div style={{ background: 'rgba(255,255,255,0.06)', borderRadius: '3px', height: '6px', width: '100%' }}>
      <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: '3px', transition: 'width 0.3s' }} />
    </div>
  );
}

function Participant({ data, isCurrentTurn }) {
  const isPlayer = data.is_player;
  const hpPct = data.max_hp > 0 ? data.hp / data.max_hp : 0;
  const hpColor = hpPct > 0.5 ? '#22c55e' : hpPct > 0.25 ? '#f59e0b' : 'var(--accent-red)';
  const dead = data.hp <= 0;

  return (
    <div style={{
      padding: '0.5rem',
      borderRadius: '6px',
      background: isCurrentTurn ? 'rgba(139,92,246,0.12)' : 'rgba(255,255,255,0.03)',
      border: isCurrentTurn ? '1px solid rgba(139,92,246,0.4)' : '1px solid rgba(255,255,255,0.06)',
      opacity: dead ? 0.4 : 1,
      transition: 'all 0.2s',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          {isCurrentTurn && <Zap size={10} color="var(--accent-purple)" />}
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: isPlayer ? 'var(--accent-blue)' : 'var(--text-primary)' }}>
            {data.name}
          </span>
          {dead && <span style={{ fontSize: '0.6rem', color: 'var(--accent-red)' }}>Defeated</span>}
        </div>
        <span style={{ fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
          {data.hp}/{data.max_hp} HP · AC {data.ac}
        </span>
      </div>
      <HPBar hp={data.hp} maxHp={data.max_hp} color={hpColor} />
    </div>
  );
}

export default function CombatPanel() {
  const [combat, setCombat] = useState(null);
  const [busy, setBusy] = useState(false);
  const logRef = useRef(null);

  const fetchState = async () => {
    try {
      const res = await fetch(`${API}/api/combat/state`);
      const data = await res.json();
      setCombat(data.status === 'none' ? null : data);
    } catch {
      // offline — keep existing
    }
  };

  useEffect(() => {
    fetchState();
    const interval = setInterval(fetchState, POLL_MS);
    return () => clearInterval(interval);
  }, []);

  // Auto-scroll log
  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [combat?.log?.length]);

  if (!combat) return null;

  const participants = Object.values(combat.participants || {});
  const enemies = participants.filter(p => !p.is_player && p.hp > 0);
  const isPlayerTurn = combat.current_turn === 'player';

  const doAttack = async (targetId) => {
    if (busy || !isPlayerTurn) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/combat/attack`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_id: targetId }),
      });
      const data = await res.json();
      if (data.state) setCombat(data.state);
      else if (data.status) setCombat(null); // combat ended
      else fetchState();
    } finally {
      setBusy(false);
    }
  };

  const doFlee = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/combat/flee`, { method: 'POST' });
      const data = await res.json();
      if (data.fled) setCombat(null);
      else if (data.state) setCombat(data.state);
      else fetchState();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)', zIndex: 200,
      display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem',
    }}>
      <div className="glass-panel" style={{
        width: '100%', maxWidth: '520px', padding: '1.25rem',
        display: 'flex', flexDirection: 'column', gap: '0.75rem',
        maxHeight: '90vh', overflow: 'hidden',
      }}>
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Sword size={18} color="var(--accent-red)" />
            <span style={{ fontWeight: 700, fontSize: '0.9rem', color: 'var(--text-primary)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Combat — Round {combat.round}
            </span>
          </div>
          <div style={{ fontSize: '0.65rem', padding: '2px 8px', borderRadius: '10px', background: 'rgba(239,68,68,0.1)', color: 'var(--accent-red)', border: '1px solid rgba(239,68,68,0.3)' }}>
            {isPlayerTurn ? 'YOUR TURN' : `${(combat.participants[combat.current_turn] || {}).name || '...'}'s turn`}
          </div>
        </div>

        {/* Participants */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          {participants.map(p => (
            <Participant
              key={p.id}
              data={p}
              isCurrentTurn={combat.current_turn === p.id}
            />
          ))}
        </div>

        {/* Action buttons */}
        {isPlayerTurn && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Choose target:
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {enemies.map(enemy => (
                <button
                  key={enemy.id}
                  onClick={() => doAttack(enemy.id)}
                  disabled={busy}
                  className="combat-action-btn"
                  style={{
                    display: 'flex', alignItems: 'center', gap: '4px',
                    padding: '6px 10px', borderRadius: '4px', border: 'none', cursor: busy ? 'not-allowed' : 'pointer',
                    background: 'rgba(239,68,68,0.15)', color: 'var(--accent-red)',
                    fontSize: '0.72rem', fontWeight: 600,
                  }}
                >
                  {busy ? <Loader2 size={10} className="animate-spin" /> : <Sword size={10} />}
                  Attack {enemy.name}
                </button>
              ))}
              <button
                onClick={doFlee}
                disabled={busy}
                className="combat-action-btn"
                style={{
                  display: 'flex', alignItems: 'center', gap: '4px',
                  padding: '6px 10px', borderRadius: '4px', border: 'none', cursor: busy ? 'not-allowed' : 'pointer',
                  background: 'rgba(255,255,255,0.05)', color: 'var(--text-secondary)',
                  fontSize: '0.72rem',
                }}
              >
                <LogOut size={10} />
                Flee
              </button>
            </div>
          </div>
        )}

        {!isPlayerTurn && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
            <Loader2 size={12} className="animate-spin" />
            Waiting for enemy turn…
          </div>
        )}

        {/* Combat log */}
        <div
          ref={logRef}
          style={{
            background: 'rgba(0,0,0,0.3)', borderRadius: '4px', padding: '0.5rem',
            maxHeight: '160px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '2px',
          }}
        >
          {(combat.log || []).map((entry, i) => (
            <div key={i} style={{ fontSize: '0.65rem', color: '#888', lineHeight: 1.4 }}>{entry}</div>
          ))}
        </div>
      </div>
    </div>
  );
}
