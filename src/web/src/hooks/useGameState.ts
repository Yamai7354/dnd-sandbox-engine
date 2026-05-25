import { useState, useEffect } from 'react';

export interface GameState {
  players: Record<string, any>;
  currentLocation?: string;
  activeEntity?: string;
}

export const useGameState = (url: string = 'ws://localhost:8000/api/ws/state') => {
  const [state, setState] = useState<GameState | null>(null);
  const [isConnected, setIsConnected] = useState(false);

  useEffect(() => {
    let ws: WebSocket;
    let reconnectTimer: NodeJS.Timeout;

    const connect = () => {
      ws = new WebSocket(url);

      ws.onopen = () => {
        setIsConnected(true);
        console.log('Connected to D&D Core State');
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          setState(data);
        } catch (e) {
          console.error("Failed to parse state", e);
        }
      };

      ws.onclose = () => {
        setIsConnected(false);
        // Automatic reconnect
        reconnectTimer = setTimeout(connect, 2000);
      };
    };

    connect();

    return () => {
      if (ws) ws.close();
      clearTimeout(reconnectTimer);
    };
  }, [url]);

  return { state, isConnected };
};
