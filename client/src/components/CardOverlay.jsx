import React from 'react';

export default function CardOverlay({ type, data, onClose }) {
  if (!data) return null;

  return (
    <>
      <div style={{
        position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, 
        background: 'rgba(0,0,0,0.6)', zIndex: 99, backdropFilter: 'blur(4px)'
      }} onClick={onClose} />
      
      <div className="card-overlay-container">
        <div className="card-image-wrapper">
           {/* Fallback procedural placeholder */}
           <div style={{ color: '#555', textAlign: 'center' }}>
             Image Generator Hook<br/>(ComfyUI)
           </div>
        </div>
        
        <div className="card-title-bar">
          <span style={{ fontWeight: 'bold' }}>{data.name || 'Unknown Entity'}</span>
          <span style={{ fontSize: '0.8rem', color: '#aaa' }}>{data.rarity || 'Common'} {type}</span>
        </div>
        
        <div className="card-body">
          <div className="card-stats">
            {type === 'Weapon' && (
              <>
                <div><span>DMG:</span> <span style={{ color: 'var(--accent-red)' }}>{data.damage || 'Low'}</span></div>
                <div><span>Type:</span> {data.type || 'Slashing'}</div>
              </>
            )}
            {type === 'Character' && (
              <>
                <div><span>HP:</span> <span style={{ color: 'var(--accent-green)' }}>{data.hp || '10'}</span></div>
                <div><span>AC:</span> <span style={{ color: 'var(--accent-blue)' }}>{data.ac || '12'}</span></div>
              </>
            )}
          </div>
          
          <div style={{ marginTop: '8px', fontSize: '0.85rem', color: '#ccc', lineHeight: 1.4 }}>
            {data.description || "The history of this entity is unwritten."}
          </div>
        </div>
      </div>
    </>
  );
}
