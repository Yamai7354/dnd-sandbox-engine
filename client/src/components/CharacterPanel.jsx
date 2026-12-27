import React, { useState, useEffect, useCallback } from 'react';
import { Shield, Backpack, Plus, Trash2, Sparkles, UserRound, Swords } from 'lucide-react';
import { apiHeaders } from '../apiHeaders';
import EntityArtwork from './EntityArtwork';

const API = '';

export default function CharacterPanel({ refreshKey = 0, onStateChanged, starterId }) {
  const [character, setCharacter] = useState(null);
  const [inventory, setInventory] = useState(null);
  const [art, setArt] = useState([]);
  const [concept, setConcept] = useState('');
  const [nameHint, setNameHint] = useState('');
  const [newItemName, setNewItemName] = useState('');
  const [newItemCat, setNewItemCat] = useState('utility');
  const [newItemSlot, setNewItemSlot] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const loadAll = useCallback(async () => {
    setError('');
    try {
      const [cRes, iRes] = await Promise.all([
        fetch(`${API}/api/v2/character`, { headers: apiHeaders() }),
        fetch(`${API}/api/v2/inventory`, { headers: apiHeaders() }),
      ]);
      if (cRes.ok) {
        const cData = await cRes.json();
        setCharacter(cData.character || null);
      }
      if (iRes.ok) {
        setInventory(await iRes.json());
      }
      if (starterId) {
        const assets = await fetch('/api/v2/assets/workshop', {headers:apiHeaders()});
        if (assets.ok) setArt((await assets.json()).entities || []);
      }
    } catch (err) {
      setError(`Could not load hero state (${err.message || 'offline'}).`);
    }
  }, [starterId]);

  useEffect(() => {
    loadAll();
  }, [loadAll, refreshKey]);

  const handleGenerateChar = async () => {
    if (!concept.trim() || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/character/generate`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ concept: concept.trim(), name_hint: nameHint.trim(), save: true }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setCharacter(data.character);
      setConcept('');
      setNameHint('');
      if (onStateChanged) onStateChanged();
    } catch (err) {
      setError(`Character generation failed (${err.message}).`);
    } finally {
      setBusy(false);
    }
  };

  const handleAddItem = async () => {
    if (!newItemName.trim() || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/inventory/items`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({
          name: newItemName.trim(),
          item_category: newItemCat,
          slot: newItemSlot || null,
          weight: 1.0,
        }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setInventory(data.inventory);
      setNewItemName('');
      if (onStateChanged) onStateChanged();
    } catch (err) {
      setError(err.message || 'Could not add item.');
    } finally {
      setBusy(false);
    }
  };

  const handleEquip = async (itemId, slot) => {
    if (!slot || busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/inventory/equip`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ item_id: itemId, slot }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setInventory(data.inventory);
      if (onStateChanged) onStateChanged();
    } catch (err) {
      setError(err.message || 'Could not equip item.');
    } finally {
      setBusy(false);
    }
  };

  const handleUnequip = async (itemId) => {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/inventory/unequip`, {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ item_id: itemId }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setInventory(data.inventory);
      if (onStateChanged) onStateChanged();
    } catch (err) {
      setError(err.message || 'Could not unequip item.');
    } finally {
      setBusy(false);
    }
  };

  const handleRemove = async (itemId) => {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const res = await fetch(`${API}/api/v2/inventory/items/${encodeURIComponent(itemId)}`, {
        method: 'DELETE',
        headers: apiHeaders(),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setInventory(data.inventory);
      if (onStateChanged) onStateChanged();
    } catch (err) {
      setError(err.message || 'Could not remove item.');
    } finally {
      setBusy(false);
    }
  };

  const slots = inventory?.available_slots || ['main_hand', 'off_hand', 'chest', 'head', 'legs', 'feet', 'accessory_1', 'accessory_2'];
  const items = inventory?.items || [];

  const inputStyle = {
    padding: '5px 8px',
    borderRadius: '4px',
    background: 'rgba(255,255,255,0.05)',
    border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)',
    fontSize: '0.74rem',
    outline: 'none',
    width: '100%',
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem', display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        <Shield size={16} color="var(--accent-purple)" />
        <span style={{ fontSize: '0.85rem', textTransform: 'uppercase', color: 'var(--text-secondary)', fontWeight: 600 }}>
          Character & Inventory
        </span>
      </div>

      {error && (
        <div style={{ fontSize: '0.72rem', padding: '6px 8px', borderRadius: '6px', background: 'rgba(239,68,68,0.12)', color: '#f87171' }}>
          {error}
        </div>
      )}

      {character ? (
        <div className={starterId?'hero-profile-card':''} style={{ padding: '8px 10px', borderRadius: '6px', background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.08)' }}>
          {starterId && <EntityArtwork className="hero-portrait" digest={art.find(a=>a.kind==='hero')?.digest} name={character.name}><UserRound size={48} strokeWidth={1}/></EntityArtwork>}
          <div>
          <div style={{ fontSize: '0.88rem', fontWeight: 700 }}>{character.name || 'Adventurer'}</div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', marginTop: '2px' }}>
            Lv {character.level || 1} {character.race || ''} {character.character_class || character.class || ''}
          </div>
          <div style={{ display: 'flex', gap: '12px', marginTop: '6px', fontSize: '0.74rem' }}>
            <span style={{ color: character.dead ? '#f87171' : '#34d399' }}>
              HP {character.hp ?? '?'}/{character.max_hp ?? '?'}
            </span>
            <span>AC {character.ac ?? '?'}</span>
            {character.xp != null && <span>XP {character.xp}</span>}
          </div>
          {character.goal && (
            <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '6px' }}>
              <em>Goal (narrative):</em> {character.goal}
            </div>
          )}
          {starterId && <div className="hero-attributes">{Object.entries(character.attributes || {}).map(([key,value])=><div key={key}><small>{key}</small><strong>{value}</strong></div>)}</div>}
          </div>
        </div>
      ) : (
        <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>
          No character saved yet. Generate one below for the active campaign.
        </div>
      )}

      {!starterId && <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px' }}>
        <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
          Generate / Replace Hero
        </div>
        <input
          style={inputStyle}
          placeholder="Name (optional)"
          value={nameHint}
          onChange={(e) => setNameHint(e.target.value)}
        />
        <input
          style={inputStyle}
          placeholder="Concept (e.g. Disgraced lantern-keeper)"
          value={concept}
          onChange={(e) => setConcept(e.target.value)}
        />
        <button
          type="button"
          onClick={handleGenerateChar}
          disabled={busy || !concept.trim()}
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '6px',
            padding: '5px 8px',
            borderRadius: '4px',
            border: '1px solid rgba(139,92,246,0.35)',
            background: 'rgba(139,92,246,0.18)',
            color: 'var(--text-primary)',
            fontSize: '0.72rem',
            fontWeight: 600,
            cursor: 'pointer',
          }}
        >
          <Sparkles size={12} />
          {busy ? 'Working…' : 'Create Hero'}
        </button>
      </div>}

      <div style={{ borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: '8px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
            <Backpack size={12} />
            Inventory ({items.length}/{inventory?.max_slots ?? 30})
          </div>
          {inventory && (
            <span style={{ fontSize: '0.68rem', color: 'var(--text-secondary)' }}>
              {inventory.total_weight}/{inventory.max_weight} wt
            </span>
          )}
        </div>

        {!starterId && <div style={{ display: 'flex', gap: '4px' }}>
          <input
            style={inputStyle}
            placeholder="Item name"
            value={newItemName}
            onChange={(e) => setNewItemName(e.target.value)}
          />
          <select
            style={{ ...inputStyle, width: '92px' }}
            value={newItemSlot}
            onChange={(e) => setNewItemSlot(e.target.value)}
          >
            <option value="">Bag</option>
            {slots.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button
            type="button"
            onClick={handleAddItem}
            disabled={busy || !newItemName.trim()}
            title="Add item"
            style={{
              padding: '4px 8px',
              borderRadius: '4px',
              border: 'none',
              background: 'rgba(16,185,129,0.2)',
              color: '#34d399',
              cursor: 'pointer',
            }}
          >
            <Plus size={14} />
          </button>
        </div>}

        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          {items.length === 0 && (
            <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
              Pack is empty.
            </div>
          )}
          {items.map((item) => (
            <div
              key={item.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '6px',
                padding: '6px 8px',
                borderRadius: '4px',
                background: 'rgba(255,255,255,0.03)',
                border: item.equipped ? '1px solid rgba(52,211,153,0.35)' : '1px solid rgba(255,255,255,0.06)',
                fontSize: '0.74rem',
              }}
            >
              {starterId && <EntityArtwork className="gear-art" digest={art.find(a=>a.kind==='item'&&a.entity_id===item.id)?.digest} name={item.name}>{item.item_category==='weapon'?<Swords size={21}/>:<Shield size={21}/>}</EntityArtwork>}
              <div style={{flex:1,minWidth:0}}>
                <strong>{item.name}</strong>
                {item.equipped && (
                  <span style={{ marginLeft: '6px', fontSize: '0.62rem', color: '#34d399' }}>
                    [{item.slot}]
                  </span>
                )}
                <div style={{color:'var(--text-secondary)',fontSize:'0.69rem',marginTop:4}}>{item.item_category} · {item.weight} wt{item.item_category==='weapon'? ' · '+item.damage_dice:''}{Object.entries(item.stat_modifiers||{}).map(([k,v])=>' · '+k+' '+(v>=0?'+':'')+v).join('')}</div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                {item.equipped ? (
                  <button
                    type="button"
                    onClick={() => handleUnequip(item.id)}
                    disabled={busy}
                    style={{ fontSize: '0.65rem', padding: '2px 6px', borderRadius: '3px', border: '1px solid rgba(255,255,255,0.12)', background: 'transparent', color: 'var(--text-secondary)', cursor: 'pointer' }}
                  >
                    Unequip
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleEquip(item.id, item.slot || 'main_hand')}
                    disabled={busy}
                    style={{ fontSize: '0.65rem', padding: '2px 6px', borderRadius: '3px', border: 'none', background: 'rgba(59,130,246,0.2)', color: '#60a5fa', cursor: 'pointer' }}
                  >
                    Equip
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => handleRemove(item.id)}
                  disabled={busy}
                  title="Remove"
                  style={{ border: 'none', background: 'transparent', color: '#f87171', cursor: 'pointer', padding: '2px' }}
                >
                  <Trash2 size={12} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
