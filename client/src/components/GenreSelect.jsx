import React, { useState } from 'react';

const GENRES = [
  {
    id: 'dying_kingdom',
    symbol: '♔',
    name: 'The Dying Kingdom',
    tagline: 'The throne is contested. Every ally has a price.',
    flavor: 'Courts, corruption, and careful betrayals. Power is the only honest currency in a realm that is unraveling from within.',
    color: '#c0392b',
    glow: 'rgba(192,57,43,0.25)',
  },
  {
    id: 'lurking_dark',
    symbol: '◈',
    name: 'The Lurking Dark',
    tagline: "Something old has woken. The villagers won't say its name.",
    flavor: 'Gothic horror and ancient mystery. The darkness is patient — it has been waiting longer than anyone alive can measure.',
    color: '#7d3c98',
    glow: 'rgba(125,60,152,0.25)',
  },
  {
    id: 'blood_and_iron',
    symbol: '⚔',
    name: 'Blood and Iron',
    tagline: 'There are no heroes here. Only those who survived.',
    flavor: 'Grinding war, mercenaries, and survival arithmetic. The institutions that were supposed to protect people have consumed them.',
    color: '#ca6f1e',
    glow: 'rgba(202,111,30,0.25)',
  },
  {
    id: 'open_road',
    symbol: '✦',
    name: 'The Open Road',
    tagline: 'The map has edges. You are going past them.',
    flavor: 'Classic heroic adventure and genuine wonder. Ancient ruins, unexpected allies, and a world worth saving if you are brave enough.',
    color: '#d4ac0d',
    glow: 'rgba(212,172,13,0.25)',
  },
  {
    id: 'courts_and_daggers',
    symbol: '◆',
    name: 'Courts and Daggers',
    tagline: 'Everyone wears a mask at court. Yours is just newer.',
    flavor: 'Espionage and careful lies. The most dangerous weapon is information — and the most dangerous person already has it.',
    color: '#148f77',
    glow: 'rgba(20,143,119,0.25)',
  },
  {
    id: 'long_wander',
    symbol: '◉',
    name: 'The Long Wander',
    tagline: 'No destination. Only what you find along the way.',
    flavor: 'A quiet, character-driven road through a world full of strangers with stories. Loss, connection, and the slow accumulation of meaning.',
    color: '#5d6d7e',
    glow: 'rgba(93,109,126,0.25)',
  },
];

export default function GenreSelect({ onSelect }) {
  const [selected, setSelected] = useState(null);

  const handleBegin = () => {
    if (!selected) return;
    localStorage.setItem('dnd_genre', selected.id);
    onSelect(selected.id);
  };

  return (
    <div className="genre-overlay">
      <div className="genre-header">
        <p className="genre-eyebrow">Before the first torch is lit</p>
        <h2 className="genre-title">What kind of world is this?</h2>
        <p className="genre-subtitle">
          Choose the shape of your campaign. The world will answer accordingly.
        </p>
      </div>

      <div className="genre-grid">
        {GENRES.map((g) => (
          <button
            key={g.id}
            className={`genre-card${selected?.id === g.id ? ' genre-selected' : ''}`}
            style={{ '--gc': g.color, '--gg': g.glow }}
            onClick={() => setSelected(g)}
          >
            <span className="genre-symbol">{g.symbol}</span>
            <span className="genre-name">{g.name}</span>
            <span className="genre-tagline">{g.tagline}</span>
            <span className="genre-flavor">{g.flavor}</span>
          </button>
        ))}
      </div>

      <div className="genre-footer">
        <button
          className={`genre-begin-btn${selected ? ' genre-begin-ready' : ''}`}
          onClick={handleBegin}
          disabled={!selected}
        >
          {selected ? `Enter ${selected.name}` : 'Choose a world above'}
        </button>
      </div>
    </div>
  );
}
