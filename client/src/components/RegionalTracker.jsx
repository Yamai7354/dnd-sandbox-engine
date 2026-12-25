import React, { useState, useEffect, useCallback } from 'react';
import {
  MapPin, Swords, ScrollText, Activity, Lock,
  ChevronDown, ChevronRight, RefreshCw, AlertTriangle,
} from 'lucide-react';

const API = '';

const DANGER_COLOR  = ['', '#22c55e', '#84cc16', '#f59e0b', '#ef4444', '#7c3aed'];
const DANGER_LABEL  = ['', 'Safe', 'Low', 'Dangerous', 'Deadly', 'Catastrophic'];
const KIND_COLOR    = { settlement: '#60a5fa', dungeon: '#f87171', wilderness: '#4ade80', ruin: '#9ca3af', cave: '#c084fc', landmark: '#fbbf24' };
const THREAT_ICON   = { patrol: '👁', ambush: '⚠️', lair: '🐉', boss: '💀', siege: '⚔️' };
const EVENT_ICON    = { travel: '🗺', combat: '⚔️', quest: '📜', rest: '🌙', reputation: '⚖️', event: '📌', item_acquired: '💰' };

// ── tiny sub-components ───────────────────────────────────────────────────────

function Section({ title, icon, count, children, defaultOpen = true }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div style={{ borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
      <button
        onClick={() => setOpen(v => !v)}
        style={{
          width: '100%', display: 'flex', alignItems: 'center', gap: 6,
          padding: '7px 14px', background: 'none', border: 'none', cursor: 'pointer',
        }}
      >
        <span style={{ color: '#666', display: 'flex' }}>{icon}</span>
        <span style={{ fontSize: '0.7rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--text-secondary)', flex: 1, textAlign: 'left' }}>
          {title}
        </span>
        {count != null && (
          <span style={{ fontSize: '0.6rem', padding: '1px 5px', borderRadius: 8, background: 'rgba(255,255,255,0.06)', color: '#555' }}>
            {count}
          </span>
        )}
        {open
          ? <ChevronDown size={11} color="#444" />
          : <ChevronRight size={11} color="#444" />}
      </button>
      {open && <div style={{ padding: '0 14px 10px' }}>{children}</div>}
    </div>
  );
}

function Empty({ text }) {
  return <div style={{ fontSize: '0.68rem', color: '#444', padding: '4px 0' }}>{text}</div>;
}

// ── Current location card ─────────────────────────────────────────────────────

function CurrentLocation({ loc }) {
  if (!loc) return <Empty text="Location unknown" />;
  const danger = loc.danger || loc.danger_level || 1;
  const dCol   = DANGER_COLOR[Math.min(danger, 5)];
  const kCol   = KIND_COLOR[loc.kind] || '#9ca3af';

  return (
    <div style={{
      padding: '8px 10px', borderRadius: 8,
      background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
        <span style={{ fontSize: '0.85rem', fontWeight: 700, color: kCol }}>{loc.name}</span>
        <span style={{ fontSize: '0.6rem', color: kCol, background: `${kCol}18`, padding: '1px 5px', borderRadius: 4, textTransform: 'capitalize' }}>
          {loc.kind || 'unknown'}
        </span>
        <span style={{ fontSize: '0.6rem', color: dCol, marginLeft: 'auto' }}>
          ⚠ {danger}/5 {DANGER_LABEL[Math.min(danger, 5)]}
        </span>
      </div>
      {loc.region && (
        <div style={{ fontSize: '0.62rem', color: '#555' }}>Region: {loc.region}</div>
      )}
      {loc.atmosphere && (
        <p style={{ fontSize: '0.68rem', color: '#666', fontStyle: 'italic', lineHeight: 1.35, margin: '5px 0 0' }}>
          {loc.atmosphere}
        </p>
      )}
      {loc.x != null && (
        <div style={{ fontSize: '0.58rem', color: '#444', marginTop: 3 }}>({loc.x}, {loc.y})</div>
      )}
    </div>
  );
}

// ── Destination row ───────────────────────────────────────────────────────────

function DestRow({ dest }) {
  const dCol = DANGER_COLOR[Math.min(dest.danger || 1, 5)];
  const kCol = KIND_COLOR[dest.kind] || '#9ca3af';
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 6,
      padding: '5px 8px', borderRadius: 6, marginBottom: 3,
      background: dest.locked ? 'rgba(255,255,255,0.01)' : 'rgba(255,255,255,0.02)',
      border: '1px solid rgba(255,255,255,0.05)',
      opacity: dest.locked ? 0.55 : 1,
    }}>
      {dest.locked
        ? <Lock size={10} color="#666" style={{ flexShrink: 0 }} />
        : <MapPin size={10} color={kCol} style={{ flexShrink: 0 }} />}
      <span style={{ fontSize: '0.72rem', fontWeight: 600, color: dest.locked ? '#555' : 'var(--text-primary)', flex: 1 }}>
        {dest.name}
      </span>
      <span style={{ fontSize: '0.6rem', color: '#555', whiteSpace: 'nowrap' }}>
        {dest.travel_hours != null ? `${dest.travel_hours}h` : dest.distance != null ? `${dest.distance}d` : '?'}
      </span>
      <span style={{ fontSize: '0.58rem', color: dCol }}>⚠{dest.danger}</span>
    </div>
  );
}

// ── Locked destination row ────────────────────────────────────────────────────

function LockedDestRow({ dest }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'flex-start', gap: 6,
      padding: '5px 8px', borderRadius: 6, marginBottom: 3,
      background: 'rgba(239,68,68,0.03)', border: '1px solid rgba(239,68,68,0.08)',
    }}>
      <Lock size={10} color="#ef4444" style={{ flexShrink: 0, marginTop: 2 }} />
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: '0.72rem', fontWeight: 600, color: '#666' }}>{dest.name}</div>
        {dest.lock_reason && (
          <div style={{ fontSize: '0.6rem', color: '#ef444466', lineHeight: 1.3, marginTop: 1 }}>
            {dest.lock_reason}
          </div>
        )}
      </div>
      <span style={{ fontSize: '0.58rem', color: DANGER_COLOR[Math.min(dest.danger || 1, 5)] }}>
        ⚠{dest.danger}
      </span>
    </div>
  );
}

// ── Threat row ────────────────────────────────────────────────────────────────

function ThreatRow({ threat }) {
  const strength = threat.strength || 1;
  const bars = Array.from({ length: 5 }, (_, i) => (
    <span key={i} style={{
      display: 'inline-block', width: 6, height: 6, borderRadius: 1,
      background: i < strength ? '#ef4444' : 'rgba(255,255,255,0.08)',
      marginRight: 1,
    }} />
  ));
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 6,
      padding: '5px 8px', borderRadius: 6, marginBottom: 3,
      background: 'rgba(239,68,68,0.04)', border: '1px solid rgba(239,68,68,0.1)',
    }}>
      <span style={{ fontSize: 12, flexShrink: 0 }}>{THREAT_ICON[threat.kind] || '⚔️'}</span>
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: '0.72rem', fontWeight: 600, color: '#f87171' }}>{threat.name}</div>
        {threat.location_name && threat.location_name !== threat.name && (
          <div style={{ fontSize: '0.6rem', color: '#666' }}>@ {threat.location_name}</div>
        )}
      </div>
      <div style={{ flexShrink: 0 }}>{bars}</div>
    </div>
  );
}

// ── Quest hook row ────────────────────────────────────────────────────────────

function QuestRow({ quest }) {
  const priority = quest.priority || 1;
  const pColor   = ['', 'var(--text-secondary)', '#f59e0b', '#ef4444'][Math.min(priority, 3)];
  const who = Array.isArray(quest.who_involved)
    ? quest.who_involved.join(', ')
    : quest.who_involved || '';
  return (
    <div style={{
      padding: '5px 8px', borderRadius: 6, marginBottom: 3,
      background: 'rgba(139,92,246,0.04)', border: '1px solid rgba(139,92,246,0.08)',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
        <span style={{ fontSize: '0.72rem', fontWeight: 600, color: pColor, flex: 1 }}>
          {quest.name}
        </span>
        {quest.location_name && (
          <span style={{ fontSize: '0.58rem', color: '#555' }}>{quest.location_name}</span>
        )}
      </div>
      {who && (
        <div style={{ fontSize: '0.6rem', color: 'var(--accent-purple)', opacity: 0.75, marginTop: 1 }}>{who}</div>
      )}
      {quest.what_needed && (
        <div style={{ fontSize: '0.62rem', color: '#666', lineHeight: 1.3, marginTop: 2 }}>
          {quest.what_needed.length > 80 ? quest.what_needed.slice(0, 80) + '…' : quest.what_needed}
        </div>
      )}
    </div>
  );
}

// ── Event row ─────────────────────────────────────────────────────────────────

function EventRow({ event }) {
  const tag     = (event.tags || [])[0] || 'event';
  const icon    = EVENT_ICON[tag] || '📌';
  const ts      = event.timestamp ? new Date(event.timestamp) : null;
  const timeStr = ts ? ts.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6, padding: '4px 0', borderBottom: '1px solid rgba(255,255,255,0.03)' }}>
      <span style={{ fontSize: 11, flexShrink: 0, marginTop: 1 }}>{icon}</span>
      <div style={{ flex: 1 }}>
        <span style={{ fontSize: '0.68rem', color: 'var(--text-secondary)' }}>{event.title}</span>
        {event.content && (
          <span style={{ fontSize: '0.6rem', color: '#555', marginLeft: 4 }}>
            {event.content.length > 60 ? event.content.slice(0, 60) + '…' : event.content}
          </span>
        )}
      </div>
      {timeStr && (
        <span style={{ fontSize: '0.58rem', color: '#444', flexShrink: 0 }}>{timeStr}</span>
      )}
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

export default function RegionalTracker() {
  const [currentLoc,   setCurrentLoc]   = useState(null);
  const [destinations, setDestinations] = useState([]);
  const [threats,      setThreats]      = useState([]);
  const [quests,       setQuests]       = useState([]);
  const [events,       setEvents]       = useState([]);
  const [loading,      setLoading]      = useState(true);

  const load = useCallback(async () => {
    try {
      const [locRes, destRes, threatRes, questRes, eventRes] = await Promise.all([
        fetch(`${API}/api/location`),
        fetch(`${API}/api/travel/destinations`),
        fetch(`${API}/api/map/threats`),
        fetch(`${API}/api/quests`),
        fetch(`${API}/api/journal?category=event&limit=8`),
      ]);

      // Current location — enrich with map data
      if (locRes.ok) {
        const ld = await locRes.json();
        if (ld.map_location_id) {
          const detail = await fetch(`${API}/api/map/location/${ld.map_location_id}`);
          if (detail.ok) {
            setCurrentLoc(await detail.json());
          } else {
            setCurrentLoc({ name: ld.current_location, kind: 'unknown' });
          }
        } else {
          setCurrentLoc({ name: ld.current_location || 'Unknown', kind: 'unknown' });
        }
      }

      if (destRes.ok)   setDestinations(await destRes.json());
      if (threatRes.ok) { const d = await threatRes.json(); setThreats(d.threats || []); }
      if (questRes.ok)  setQuests(await questRes.json());
      if (eventRes.ok)  setEvents(await eventRes.json());
    } catch (e) {
      console.error('RegionalTracker load error', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const iv = setInterval(load, 20000);
    return () => clearInterval(iv);
  }, [load]);

  const accessible = destinations.filter(d => !d.locked);
  const locked     = destinations.filter(d => d.locked);

  return (
    <div className="glass-panel" style={{ padding: 0, overflow: 'hidden' }}>
      {/* Header */}
      <div style={{
        display: 'flex', alignItems: 'center', gap: 8,
        padding: '10px 14px', borderBottom: '1px solid rgba(255,255,255,0.05)',
      }}>
        <Activity size={14} color="var(--accent-blue)" />
        <span style={{ fontSize: '0.8rem', fontWeight: 600, textTransform: 'uppercase', color: 'var(--text-secondary)', flex: 1 }}>
          Regional Tracker
        </span>
        {threats.length > 0 && (
          <span style={{
            display: 'flex', alignItems: 'center', gap: 3,
            fontSize: '0.6rem', color: '#ef4444',
            background: 'rgba(239,68,68,0.1)', padding: '1px 6px', borderRadius: 8,
          }}>
            <AlertTriangle size={9} /> {threats.length} threat{threats.length !== 1 ? 's' : ''}
          </span>
        )}
        <button
          onClick={load}
          title="Refresh"
          style={{ background: 'none', border: 'none', color: '#444', cursor: 'pointer', padding: 0 }}
        >
          <RefreshCw size={11} />
        </button>
      </div>

      {loading ? (
        <div style={{ padding: '20px', textAlign: 'center', color: '#444', fontSize: '0.72rem' }}>
          Loading region…
        </div>
      ) : (
        <>
          {/* Current Location */}
          <Section title="Current Location" icon={<MapPin size={11} />} defaultOpen>
            <CurrentLocation loc={currentLoc} />
          </Section>

          {/* Destinations */}
          <Section title="Destinations" icon={<MapPin size={11} />} count={accessible.length} defaultOpen>
            {accessible.length === 0
              ? <Empty text="No accessible destinations — explore to discover new areas" />
              : accessible.map(d => <DestRow key={d.id} dest={d} />)
            }
          </Section>

          {/* Locked Destinations */}
          {locked.length > 0 && (
            <Section title="Locked Areas" icon={<Lock size={11} />} count={locked.length} defaultOpen={false}>
              {locked.map(d => <LockedDestRow key={d.id} dest={d} />)}
            </Section>
          )}

          {/* Active Threats */}
          <Section title="Active Threats" icon={<Swords size={11} />} count={threats.length} defaultOpen={threats.length > 0}>
            {threats.length === 0
              ? <Empty text="No active threats detected in the region" />
              : threats.map(t => <ThreatRow key={t.id} threat={t} />)
            }
          </Section>

          {/* Quest Hooks */}
          <Section title="Quest Hooks" icon={<ScrollText size={11} />} count={quests.length} defaultOpen={quests.length > 0}>
            {quests.length === 0
              ? <Empty text="No active quests" />
              : quests.map(q => <QuestRow key={q.id} quest={q} />)
            }
          </Section>

          {/* Recent Events */}
          <Section title="Recent Events" icon={<Activity size={11} />} defaultOpen={false}>
            {events.length === 0
              ? <Empty text="No recent events" />
              : events.map(e => <EventRow key={e.id || e.timestamp} event={e} />)
            }
          </Section>
        </>
      )}
    </div>
  );
}
