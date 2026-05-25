import React from 'react';

interface GlassCardProps {
  children: React.ReactNode;
  className?: string;
  title?: string;
}

const GlassCard: React.FC<GlassCardProps> = ({ children, className = '', title }) => {
  return (
    <div className={`glass-panel hover-lift ${className}`} style={{ padding: '1.5rem', display: 'flex', flexDirection: 'column' }}>
      {title && (
        <h3 style={{ marginBottom: '1rem', borderBottom: '1px solid var(--glass-border)', paddingBottom: '0.5rem' }}>
          {title}
        </h3>
      )}
      <div style={{ flexGrow: 1 }}>
        {children}
      </div>
    </div>
  );
};

export default GlassCard;
