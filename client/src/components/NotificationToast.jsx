import React, { useEffect, useState, useRef } from 'react';
import { Bell, CheckCircle, AlertTriangle, X } from 'lucide-react';

const WS_URL = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws/state`;
const TOAST_DURATION = 5000;

const ICONS = {
  success: <CheckCircle size={16} color="#22c55e" />,
  warning: <AlertTriangle size={16} color="#f59e0b" />,
  info: <Bell size={16} color="var(--accent-blue)" />,
  dm: <Bell size={16} color="var(--accent-purple)" />,
};

export default function NotificationToast() {
  const [toasts, setToasts] = useState([]);
  const wsRef = useRef(null);
  const idRef = useRef(0);

  const addToast = (title, message, type = 'info') => {
    const id = ++idRef.current;
    setToasts(prev => [...prev.slice(-4), { id, title, message, type }]);
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), TOAST_DURATION);
  };

  const dismiss = (id) => setToasts(prev => prev.filter(t => t.id !== id));

  useEffect(() => {
    let reconnectTimer;

    const connect = () => {
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.notification) {
            const { title, message, type } = data.notification;
            addToast(title, message, type);
          }
        } catch {
          // ignore parse errors
        }
      };

      ws.onclose = () => {
        reconnectTimer = setTimeout(connect, 5000);
      };
    };

    connect();
    return () => {
      clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, []);

  if (toasts.length === 0) return null;

  return (
    <div className="toast-container">
      {toasts.map(t => (
        <div key={t.id} className="toast" style={{ display: 'flex', alignItems: 'flex-start', gap: '8px' }}>
          <div style={{ paddingTop: '2px', flexShrink: 0 }}>{ICONS[t.type] || ICONS.info}</div>
          <div className="toast-content" style={{ flex: 1, minWidth: 0 }}>
            <h4 style={{ margin: 0, fontSize: '0.8rem' }}>{t.title}</h4>
            <p style={{ margin: 0, fontSize: '0.72rem', color: 'var(--text-secondary)', overflow: 'hidden', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' }}>
              {t.message}
            </p>
          </div>
          <button
            onClick={() => dismiss(t.id)}
            style={{ background: 'none', border: 'none', cursor: 'pointer', padding: '2px', flexShrink: 0 }}
          >
            <X size={12} color="#666" />
          </button>
        </div>
      ))}
    </div>
  );
}
