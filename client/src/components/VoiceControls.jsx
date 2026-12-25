import React, { useState, useRef } from 'react';
import { Mic, MicOff, Volume2 } from 'lucide-react';
import { apiHeaders, getInviteToken } from '../apiHeaders';

export function VoiceMicButton({ onTranscript, disabled = false }) {
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);

  const toggle = async () => {
    if (recording) {
      recorderRef.current?.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' });
        setBusy(true);
        try {
          const form = new FormData();
          form.append('file', blob, 'speech.webm');
          const token = getInviteToken();
          const res = await fetch('/api/v2/speech/stt', {
            method: 'POST',
            headers: token ? { 'X-DND-Token': token } : {},
            body: form,
          });
          if (res.ok) {
            const data = await res.json();
            if (data.text && onTranscript) onTranscript(data.text);
          }
        } finally {
          setBusy(false);
        }
      };
      recorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setRecording(false);
    }
  };

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={disabled || busy}
      title={recording ? 'Stop recording' : 'Push to talk'}
      style={{
        padding: '8px 10px',
        borderRadius: '8px',
        border: '1px solid rgba(255,255,255,0.12)',
        background: recording ? 'rgba(239,68,68,0.28)' : 'rgba(255,255,255,0.06)',
        color: recording ? '#fca5a5' : 'var(--text-primary)',
        cursor: 'pointer',
        display: 'inline-flex',
        alignItems: 'center',
      }}
    >
      {recording ? <MicOff size={16} /> : <Mic size={16} />}
    </button>
  );
}

export function SpeakButton({ text, voiceId, label = 'Listen' }) {
  const [loading, setLoading] = useState(false);

  const speak = async () => {
    if (!text || loading) return;
    setLoading(true);
    try {
      const res = await fetch('/api/v2/speech/tts', {
        method: 'POST',
        headers: apiHeaders(),
        body: JSON.stringify({ text, voice_id: voiceId || undefined }),
      });
      if (!res.ok) return;
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.onended = () => URL.revokeObjectURL(url);
      await audio.play();
    } finally {
      setLoading(false);
    }
  };

  return (
    <button
      type="button"
      onClick={speak}
      disabled={loading || !text}
      style={{
        padding: '6px 10px',
        borderRadius: '6px',
        border: '1px solid rgba(255,255,255,0.12)',
        background: 'rgba(139,92,246,0.18)',
        color: 'var(--text-primary)',
        fontSize: '0.75rem',
        cursor: 'pointer',
        display: 'inline-flex',
        alignItems: 'center',
        gap: '5px',
      }}
    >
      <Volume2 size={14} />
      {loading ? 'Speaking…' : label}
    </button>
  );
}
