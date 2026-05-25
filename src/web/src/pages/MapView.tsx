import React from 'react';
import GlassCard from '../components/ui/GlassCard';

const MapView = () => {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem', height: '100%' }}>
      <div>
        <h1>Campaign World Map</h1>
        <p className="text-muted">Interactive visual layer from ComfyUI/Generator output.</p>
      </div>

      <GlassCard className="map-container" style={{ flexGrow: 1, padding: 0, overflow: 'hidden', position: 'relative' }}>
          <div style={{ 
            width: '100%', 
            height: '100%', 
            minHeight: '400px',
            backgroundColor: 'currentColor', 
            backgroundImage: 'repeating-linear-gradient(0deg, transparent, transparent 19px, var(--glass-border) 20px), repeating-linear-gradient(90deg, transparent, transparent 19px, var(--glass-border) 20px)',
            opacity: 0.2
          }}>
             {/* Map Image acts as a layer under the grid usually */}
          </div>
          <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%, -50%)', textAlign: 'center' }}>
             <p className="text-muted">Awaiting map render from Desktop Node...</p>
          </div>
      </GlassCard>
    </div>
  );
};

export default MapView;
