import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { useAuth } from './AuthContext';

const WebSocketContext = createContext({ connected: false, lastEvent: null, subscribe: () => () => {} });

export function WebSocketProvider({ children }) {
  const { token } = useAuth();
  const [connected, setConnected] = useState(false);
  const [lastEvent, setLastEvent] = useState(null);
  const listenersRef = useRef(new Set());
  const wsRef = useRef(null);

  useEffect(() => {
    if (!token) {
      setConnected(false);
      return undefined;
    }

    let isCancelled = false;
    let reconnectTimer = null;

    const connect = () => {
      const configuredWs = import.meta.env.VITE_WS_URL;
      const configuredApi = import.meta.env.VITE_API_URL;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const derivedFromApi = configuredApi ? configuredApi.replace(/^http/, 'ws').replace(/\/$/, '') : '';
      const base = configuredWs || derivedFromApi || `${proto}//${window.location.host}`;
      const ws = new WebSocket(`${base}/ws/updates?token=${encodeURIComponent(token)}`);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!isCancelled) setConnected(true);
      };

      ws.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data);
          setLastEvent({ ...parsed, receivedAt: Date.now() });
          listenersRef.current.forEach((fn) => {
            try {
              fn(parsed);
            } catch {
              // ignore listener errors
            }
          });
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (!isCancelled) {
          setConnected(false);
          reconnectTimer = setTimeout(connect, 3000);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();

    return () => {
      isCancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
  }, [token]);

  const subscribe = (listener) => {
    listenersRef.current.add(listener);
    return () => listenersRef.current.delete(listener);
  };

  return (
    <WebSocketContext.Provider value={{ connected, lastEvent, subscribe }}>
      {children}
    </WebSocketContext.Provider>
  );
}

export function useWebSocket() {
  return useContext(WebSocketContext);
}
