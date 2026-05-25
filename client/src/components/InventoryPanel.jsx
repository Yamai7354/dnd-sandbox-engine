import React, { useState, useEffect } from 'react';
import { Backpack, Sword, Shield, Gem, X, ChevronDown, ChevronUp } from 'lucide-react';

const CATEGORY_SLOTS = {
  weapon: ['main_hand', 'off_hand'],
  armor:  ['head', 'chest', 'legs', 'feet'],
  shield: ['off_hand'],
  accessory: ['accessory_1', 'accessory_2'],
  utility:   ['accessory_1', 'accessory_2'],
};

const SLOT_LABELS = {
  head: '🪖 Head',
  chest: '🛡️ Chest',
  legs: '🦿 Legs',
  feet: '👢 Feet',
  main_hand: '⚔️ Main Hand',
  off_hand: '🛡️ Off Hand',
  accessory_1: '💍 Accessory 1',
  accessory_2: '💍 Accessory 2',
};

export default function InventoryPanel() {
  const [inventory, setInventory] = useState(null);
  const [gold, setGold] = useState(100);
  const [expanded, setExpanded] = useState(true);
  const [equipTarget, setEquipTarget] = useState(null); // item being equipped

  const fetchInventory = async () => {
    try {
      const [invRes, goldRes] = await Promise.all([
        fetch('http://127.0.0.1:8000/api/inventory'),
        fetch('http://127.0.0.1:8000/api/trade/gold'),
      ]);
      if (invRes.ok) setInventory(await invRes.json());
      if (goldRes.ok) {
        const g = await goldRes.json();
        setGold(g.gold);
      }
    } catch (err) {
      console.error('Inventory fetch failed', err);
    }
  };

  useEffect(() => {
    fetchInventory();
    const interval = setInterval(fetchInventory, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleEquip = async (itemId, slot) => {
    setEquipTarget(null);
    try {
      await fetch('http://127.0.0.1:8000/api/inventory/equip', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ item_id: itemId, slot }),
      });
      fetchInventory();
    } catch (err) { console.error(err); }
  };

  const handleUnequip = async (itemId) => {
    try {
      await fetch(`http://127.0.0.1:8000/api/inventory/unequip?item_id=${itemId}`, { method: 'POST' });
      fetchInventory();
    } catch (err) { console.error(err); }
  };

  const rarityColor = (rarity) => {
    switch (rarity) {
      case 'Legendary': return '#f59e0b';
      case 'Rare': return 'var(--accent-purple)';
      case 'Uncommon': return 'var(--accent-green)';
      default: return 'var(--text-secondary)';
    }
  };

  return (
    <div className="glass-panel" style={{ padding: '1rem' }}>
      <div
        style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer' }}
        onClick={() => setExpanded(!expanded)}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Backpack size={16} color="var(--accent-blue)" />
          <span style={{ fontSize: '0.875rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>
            Inventory
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <span style={{ fontSize: '0.8rem', color: '#f59e0b' }}>💰 {gold}g</span>
          <ChevronDown size={14} style={{ transform: expanded ? 'rotate(180deg)' : 'rotate(0)', transition: '0.2s' }} />
        </div>
      </div>

      {expanded && inventory && (
        <div style={{ marginTop: '12px' }}>
          {/* Capacity Bar */}
          <div style={{ marginBottom: '10px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: '4px' }}>
              <span>{inventory.slots_used}/{inventory.max_slots} slots</span>
              <span>{inventory.total_weight.toFixed(1)}/{inventory.max_weight} lbs</span>
            </div>
            <div style={{ height: '4px', background: 'rgba(255,255,255,0.1)', borderRadius: '2px' }}>
              <div style={{
                height: '100%',
                width: `${(inventory.total_weight / inventory.max_weight) * 100}%`,
                background: inventory.total_weight / inventory.max_weight > 0.8 ? 'var(--accent-red)' : 'var(--accent-blue)',
                borderRadius: '2px',
                transition: 'width 0.3s',
              }} />
            </div>
          </div>

          {/* Equipped Slots */}
          <div style={{ marginBottom: '10px' }}>
            <div style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)', marginBottom: '6px' }}>Equipped</div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '4px' }}>
              {Object.entries(SLOT_LABELS).map(([slot, label]) => {
                const equipped = inventory.equipped[slot];
                return (
                  <div key={slot} className="inv-slot" style={{
                    padding: '6px 8px', borderRadius: '6px',
                    background: equipped ? 'rgba(59,130,246,0.15)' : 'rgba(255,255,255,0.03)',
                    border: `1px solid ${equipped ? 'rgba(59,130,246,0.3)' : 'rgba(255,255,255,0.05)'}`,
                    fontSize: '0.75rem', cursor: equipped ? 'pointer' : 'default',
                  }}
                  onClick={() => equipped && handleUnequip(equipped.id)}
                  title={equipped ? `Click to unequip ${equipped.name}` : `${label} — Empty`}
                  >
                    <span style={{ color: 'var(--text-secondary)' }}>{label.split(' ')[0]}</span>{' '}
                    <span style={{ color: equipped ? rarityColor(equipped.rarity) : '#444' }}>
                      {equipped ? equipped.name : 'Empty'}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Bag Items */}
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <span style={{ fontSize: '0.7rem', textTransform: 'uppercase', color: 'var(--text-secondary)' }}>Backpack</span>
              <span style={{ fontSize: '0.6rem', color: '#444' }}>Click an item to equip it</span>
            </div>
            {inventory.items.filter(i => !i.equipped).length === 0 && (
              <div style={{ fontSize: '0.8rem', color: '#444', textAlign: 'center', padding: '12px' }}>Empty</div>
            )}
            {inventory.items.filter(i => !i.equipped).map(item => {
              const isTarget = equipTarget?.id === item.id;
              const validSlots = CATEGORY_SLOTS[item.item_category] || Object.keys(SLOT_LABELS);
              return (
                <div key={item.id}>
                  <div
                    onClick={() => setEquipTarget(isTarget ? null : item)}
                    style={{
                      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                      padding: '6px 4px', borderBottom: '1px solid rgba(255,255,255,0.05)',
                      fontSize: '0.8rem', cursor: 'pointer', borderRadius: '3px',
                      background: isTarget ? 'rgba(59,130,246,0.08)' : 'transparent',
                    }}
                    title="Click to equip"
                  >
                    <span style={{ color: rarityColor(item.rarity) }}>{item.name}</span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span style={{ color: '#555', fontSize: '0.7rem' }}>{item.weight}lb</span>
                      {isTarget ? <ChevronUp size={11} color="var(--accent-blue)" /> : <ChevronDown size={11} color="#444" />}
                    </div>
                  </div>
                  {isTarget && (
                    <div style={{ padding: '6px 4px 8px', display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
                      <span style={{ fontSize: '0.6rem', color: '#555', width: '100%' }}>Equip to slot:</span>
                      {validSlots.map(slot => (
                        <button
                          key={slot}
                          onClick={() => handleEquip(item.id, slot)}
                          style={{
                            padding: '3px 7px', borderRadius: '4px', border: '1px solid rgba(59,130,246,0.3)',
                            background: 'rgba(59,130,246,0.12)', color: 'var(--accent-blue)',
                            fontSize: '0.62rem', cursor: 'pointer',
                          }}
                        >
                          {SLOT_LABELS[slot] || slot}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
