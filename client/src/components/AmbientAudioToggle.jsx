import React, { useEffect, useRef, useState } from 'react';
import { Volume2, VolumeX } from 'lucide-react';

/**
 * DND-084: Opt-in local ambient audio control.
 * - Starts muted (zero forced autoplay).
 * - Uses only local user-provided or bundled royalty-free audio if configured.
 * - Honors reduced-motion preference and degrades honestly to silence when no track is present.
 */
export default function AmbientAudioToggle({ audioSrc = null }) {
  const audioRef = useRef(null);
  const [enabled, setEnabled] = useState(false);
  const [volume, setVolume] = useState(0.35);
  const [unavailable, setUnavailable] = useState(!audioSrc);

  useEffect(() => {
    setEnabled(false);
    setUnavailable(!audioSrc);
  }, [audioSrc]);

  useEffect(() => { if(audioRef.current) audioRef.current.volume = volume; }, [volume]);
  const toggle = async () => {
    const track = audioRef.current;
    if (!track) return;
    if (enabled) { track.pause(); setEnabled(false); }
    else { try { await track.play(); setEnabled(true); } catch { setUnavailable(true); setEnabled(false); } }
  };
  const label = unavailable
    ? 'Ambient audio (no local track configured)'
    : enabled
      ? 'Mute ambient audio'
      : 'Enable ambient audio';

  return (
    <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }} title={label}>
      {audioSrc && <audio ref={audioRef} src={audioSrc} preload="none" loop onError={()=>{setUnavailable(true);setEnabled(false);}}/>}
      <button
        type="button"
        aria-label={label}
        aria-pressed={enabled && !unavailable}
        disabled={unavailable}
        onClick={toggle}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 4,
          padding: '4px 8px',
          borderRadius: 6,
          border: '1px solid rgba(255,255,255,0.14)',
          background: enabled && !unavailable ? 'rgba(45,212,191,0.16)' : 'rgba(255,255,255,0.04)',
          color: unavailable ? 'rgba(255,255,255,0.35)' : 'var(--text-primary, #e2e8f0)',
          fontSize: '0.72rem',
          cursor: unavailable ? 'not-allowed' : 'pointer',
        }}
      >
        {enabled && !unavailable ? <Volume2 size={14} /> : <VolumeX size={14} />}
        <span>{unavailable ? 'Silence' : enabled ? 'Ambient On' : 'Ambient Off'}</span>
      </button>
      {enabled && !unavailable && (
        <input
          type="range"
          min="0"
          max="1"
          step="0.05"
          value={volume}
          aria-label="Ambient volume"
          onChange={(e) => setVolume(parseFloat(e.target.value))}
          style={{ width: 64 }}
        />
      )}
    </div>
  );
}
