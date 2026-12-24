import { useEffect, useRef, useCallback } from 'react';
import { WS_URL } from '../lib/config';
import { useAuth } from '../context/AuthContext';

/**
 * Custom hook for authenticated WebSocket real-time updates.
 * Connects to the backend WebSocket with the user's JWT and calls onMessage when a notification arrives.
 * Automatically reconnects on disconnect, up to a maximum of 10 attempts.
 *
 * @param {function} onMessage - Callback invoked with the parsed JSON data on each message.
 * @returns {React.MutableRefObject} A ref to the current WebSocket instance.
 */
export function useWebSocket(onMessage) {
    const { token } = useAuth();
    const wsRef = useRef(null);
    const reconnectTimer = useRef(null);
    const reconnectAttempts = useRef(0);
    const connectRef = useRef(null);
    const MAX_RECONNECT_ATTEMPTS = 10;

    const connect = useCallback(() => {
        if (!token) return;
        try {
            const separator = WS_URL.includes('?') ? '&' : '?';
            const ws = new WebSocket(`${WS_URL}${separator}token=${encodeURIComponent(token)}`);
            wsRef.current = ws;

            ws.onopen = () => {
                reconnectAttempts.current = 0; // Reset counter on successful connection
                console.log('[WS] Connected to server');
            };

            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    console.log('[WS] Received:', data);
                    if (onMessage) onMessage(data);
                } catch (e) {
                    console.error('[WS] Parse error:', e);
                }
            };

            ws.onclose = (event) => {
                if (event.code === 4001) {
                    console.warn('[WS] Unauthorized connection closed.');
                    return;
                }
                if (reconnectAttempts.current >= MAX_RECONNECT_ATTEMPTS) {
                    console.warn('[WS] Max reconnection attempts reached. Stopping reconnect.');
                    return;
                }
                reconnectAttempts.current += 1;
                console.log(`[WS] Disconnected. Reconnecting in 3s... (attempt ${reconnectAttempts.current}/${MAX_RECONNECT_ATTEMPTS})`);
                reconnectTimer.current = setTimeout(() => connectRef.current?.(), 3000);
            };

            ws.onerror = (err) => {
                console.error('[WS] Error:', err);
                ws.close();
            };
        } catch (e) {
            console.error('[WS] Connection failed:', e);
            reconnectTimer.current = setTimeout(() => connectRef.current?.(), 3000);
        }
    }, [onMessage, token]);

    useEffect(() => {
        connectRef.current = connect;
        connect();

        // Send periodic pings to keep connection alive
        const pingInterval = setInterval(() => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
                wsRef.current.send('ping');
            }
        }, 30000);

        return () => {
            clearInterval(pingInterval);
            clearTimeout(reconnectTimer.current);
            if (wsRef.current) {
                wsRef.current.close();
            }
        };
    }, [connect]);

    return wsRef;
}
