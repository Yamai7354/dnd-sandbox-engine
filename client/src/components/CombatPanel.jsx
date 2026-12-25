import React, { useState, useEffect, useRef } from 'react';
import { Sword, Shield, Zap, Sparkles, Package, CheckCircle2, Loader2, LogOut } from 'lucide-react';

const API = '';
const POLL_ACTIVE_MS = 2500;  // fast poll during combat
const POLL_IDLE_MS   = 7000;  // slow poll when waiting for combat to start

const ACTION_TABS = [
  { id: 'attack',  icon: <Sword size={10} />,    label: 'Attack' },
  { id: 'spell',   icon: <Sparkles size={10} />,  label: 'Spell' },
  { id: 'item',    icon: <Package size={10} />,   label: 'Item' },
  { id: 'dodge',   icon: <Shield size={10} />,    label: 'Dodge' },
];

function HPBar({ hp, maxHp }) {
  const pct = maxHp > 0 ? Math.max(0, (hp / maxHp) * 100) : 0;
  const color = pct > 50 ? '#22c55e' : pct > 25 ? '#f59e0b' : 'var(--accent-red)';
  return (
    <div style={{ background: 'rgba(255,255,255,0.06)', borderRadius: '3px', height: '6px', width: '100%' }}>
      <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: '3px', transition: 'width 0.3s' }} />
    </div>
  );
}

function Participant({ data, isCurrentTurn }) {
  const dead = data.hp <= 0;
  const isDodging = data.status_effects?.includes('dodging');
  return (
    <div style={{
      padding: '0.5rem', borderRadius: '6px',
      background: isCurrentTurn ? 'rgba(139,92,246,0.12)' : 'rgba(255,255,255,0.03)',
      border: isCurrentTurn ? '1px solid rgba(139,92,246,0.4)' : '1px solid rgba(255,255,255,0.06)',
      opacity: dead ? 0.4 : 1, transition: 'all 0.2s',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          {isCurrentTurn && <Zap size={10} color="var(--accent-purple)" />}
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: data.is_player ? 'var(--accent-blue)' : 'var(--text-primary)' }}>
            {data.name}
          </span>
          {dead && <span style={{ fontSize: '0.6rem', color: 'var(--accent-red)' }}>Defeated</span>}
          {isDodging && <span style={{ fontSize: '0.6rem', color: 'var(--accent-blue)', border: '1px solid rgba(59,130,246,0.4)', borderRadius: '3px', padding: '0 4px' }}>DODGING</span>}
        </div>
        <span style={{ fontSize: '0.65rem', color: 'var(--text-secondary)' }}>
          {data.hp}/{data.max_hp} HP · AC {data.ac}
        </span>
      </div>
      <HPBar hp={data.hp} maxHp={data.max_hp} />
    </div>
  );
}

function ActionTab({ tab, active, onClick }) {
  return (
    <button
      onClick={onClick}
      style={{
        flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '3px',
        padding: '5px 4px', borderRadius: '4px', border: 'none', cursor: 'pointer',
        fontSize: '0.65rem', fontWeight: active ? 700 : 400,
        background: active ? 'rgba(139,92,246,0.2)' : 'rgba(255,255,255,0.04)',
        color: active ? 'var(--accent-purple)' : 'var(--text-secondary)',
        transition: 'all 0.15s',
      }}
    >
      {tab.icon} {tab.label}
    </button>
  );
}

export default function CombatPanel() {
  const [combat, setCombat] = useState(null);
  const [busy, setBusy] = useState(false);
  const [actionMode, setActionMode] = useState('attack');
  const [spellInput, setSpellInput] = useState('');
  const [consumables, setConsumables] = useState([]);
  const logRef = useRef(null);

  const fetchState = async () => {
    try {
      const res = await fetch(`${API}/api/combat/state`);
      const data = await res.json();
      setCombat(data.status === 'none' ? null : data);
    } catch { /* offline — keep existing */ }
  };

  const fetchConsumables = async () => {
    try {
      const res = await fetch(`${API}/api/inventory`);
      const data = await res.json();
      const items = data.items || [];
      setConsumables(items.filter(i => i.item_category === 'utility' || i.item_category === 'consumable'));
    } catch {}
  };

  // Adaptive polling: fast while in combat, slow while idle
  useEffect(() => {
    fetchState();
    fetchConsumables();
    const delay = combat ? POLL_ACTIVE_MS : POLL_IDLE_MS;
    const interval = setInterval(fetchState, delay);
    return () => clearInterval(interval);
  }, [!!combat]); // re-create interval when combat presence changes

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [combat?.log?.length]);

  if (!combat) return null;

  const participants = Object.values(combat.participants || {});
  const enemies = participants.filter(p => !p.is_player && p.hp > 0);
  const isPlayerTurn = combat.current_turn === 'player';
  const spellInfo = combat.spell_info || {};

  const handleResponse = (data) => {
    if (data.state) setCombat(data.state);
    else if (data.status) setCombat(null);
    else fetchState();
  };

  const doAttack = async (targetId) => {
    if (busy || !isPlayerTurn) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/combat/attack`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_id: targetId }),
      });
      handleResponse(await res.json());
    } catch { fetchState(); }
    finally { setBusy(false); }
  };

  const doCastSpell = async (targetId) => {
    if (busy || !isPlayerTurn || !spellInput.trim()) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/combat/spell`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ spell_name: spellInput.trim(), target_id: targetId }),
      });
      const data = await res.json();
      if (data.error) { fetchState(); }
      else { handleResponse(data); setSpellInput(''); }
    } catch { fetchState(); }
    finally { setBusy(false); }
  };

  const doUseItem = async (itemId, itemName) => {
    if (busy || !isPlayerTurn) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/combat/item`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_id: itemId, item_name: itemName }),
      });
      handleResponse(await res.json());
      fetchConsumables();
    } catch { fetchState(); }
    finally { setBusy(false); }
  };

  const doDodge = async () => {
    if (busy || !isPlayerTurn) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/combat/dodge`, { method: 'POST' });
      handleResponse(await res.json());
    } catch { fetchState(); }
    finally { setBusy(false); }
  };

  const doFlee = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const res = await fetch(`${API}/api/combat/flee`, { method: 'POST' });
      const data = await res.json();
      if (data.fled) setCombat(null);
      else handleResponse(data);
    } catch { fetchState(); }
    finally { setBusy(false); }
  };

  const btnBase = (color, bg) => ({
    display: 'flex', alignItems: 'center', gap: '4px',
    padding: '6px 10px', borderRadius: '4px', border: 'none',
    cursor: busy ? 'not-allowed' : 'pointer',
    fontSize: '0.72rem', fontWeight: 600,
    background: bg, color,
  });

  return (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)', zIndex: 200, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
      <div className="glass-panel" style={{ width: '100%', maxWidth: '520px', padding: '1.25rem', display: 'flex', flexDirection: 'column', gap: '0.75rem', maxHeight: '90vh', overflow: 'hidden' }}>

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
            <Participant key={p.id} data={p} isCurrentTurn={combat.current_turn === p.id} />
          ))}
        </div>

        {/* Action area */}
        {isPlayerTurn && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {/* Mode tabs */}
            <div style={{ display: 'flex', gap: '4px' }}>
              {ACTION_TABS.map(tab => (
                <ActionTab key={tab.id} tab={tab} active={actionMode === tab.id} onClick={() => setActionMode(tab.id)} />
              ))}
            </div>

            {/* Attack sub-panel */}
            {actionMode === 'attack' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Choose target:</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                  {enemies.map(e => (
                    <button key={e.id} onClick={() => doAttack(e.id)} disabled={busy} style={btnBase('var(--accent-red)', 'rgba(239,68,68,0.15)')}>
                      {busy ? <Loader2 size={10} className="animate-spin" /> : <Sword size={10} />}
                      {e.name}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Spell sub-panel */}
            {actionMode === 'spell' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {spellInfo.is_caster === false ? (
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>This character cannot cast spells.</div>
                ) : (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Spell name:</div>
                      {spellInfo.spell_slots_max > 0 && (
                        <div style={{ fontSize: '0.65rem', color: spellInfo.can_cast ? 'var(--accent-purple)' : 'var(--accent-red)' }}>
                          Slots: {spellInfo.spell_slots_remaining}/{spellInfo.spell_slots_max}
                        </div>
                      )}
                    </div>
                    <input
                      value={spellInput}
                      onChange={e => setSpellInput(e.target.value)}
                      onKeyDown={e => { if (e.key === 'Enter' && enemies.length > 0 && enemies[0]) doCastSpell(enemies[0].id); }}
                      placeholder="e.g. Fireball, Cure Wounds, Hold Person…"
                      style={{
                        background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.12)',
                        borderRadius: '4px', padding: '6px 8px', color: 'var(--text-primary)',
                        fontSize: '0.72rem', outline: 'none', width: '100%', boxSizing: 'border-box',
                      }}
                    />
                    {spellInput.trim() && (
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                        {enemies.map(e => (
                          <button key={e.id} onClick={() => doCastSpell(e.id)} disabled={busy || !spellInfo.can_cast} style={btnBase('var(--accent-purple)', 'rgba(139,92,246,0.15)')}>
                            {busy ? <Loader2 size={10} className="animate-spin" /> : <Sparkles size={10} />}
                            Cast at {e.name}
                          </button>
                        ))}
                        <button onClick={() => doCastSpell('player')} disabled={busy || !spellInfo.can_cast} style={btnBase('#22c55e', 'rgba(34,197,94,0.12)')}>
                          {busy ? <Loader2 size={10} className="animate-spin" /> : <CheckCircle2 size={10} />}
                          Self
                        </button>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            {/* Item sub-panel */}
            {actionMode === 'item' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <div style={{ fontSize: '0.65rem', color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Use item:</div>
                {consumables.length === 0 ? (
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>No usable items in inventory.</div>
                ) : (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                    {consumables.map(item => (
                      <button key={item.id} onClick={() => doUseItem(item.id, item.name)} disabled={busy} style={btnBase('#f59e0b', 'rgba(245,158,11,0.12)')}>
                        {busy ? <Loader2 size={10} className="animate-spin" /> : <Package size={10} />}
                        {item.name}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Dodge sub-panel */}
            {actionMode === 'dodge' && (
              <div>
                <button onClick={doDodge} disabled={busy} style={{ ...btnBase('var(--accent-blue)', 'rgba(59,130,246,0.12)'), width: '100%', justifyContent: 'center', padding: '8px' }}>
                  {busy ? <Loader2 size={10} className="animate-spin" /> : <Shield size={10} />}
                  Dodge — enemies attack at disadvantage this round
                </button>
              </div>
            )}

            {/* Flee — always visible */}
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '6px' }}>
              <button onClick={doFlee} disabled={busy} style={{ ...btnBase('var(--text-secondary)', 'rgba(255,255,255,0.05)'), fontWeight: 400 }}>
                <LogOut size={10} /> Flee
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
        <div ref={logRef} style={{ background: 'rgba(0,0,0,0.3)', borderRadius: '4px', padding: '0.5rem', maxHeight: '160px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '2px' }}>
          {(combat.log || []).map((entry, i) => (
            <div key={i} style={{ fontSize: '0.65rem', color: '#888', lineHeight: 1.4 }}>{entry}</div>
          ))}
        </div>
      </div>
    </div>
  );
}
