import { useEffect, useRef, useCallback } from 'react';
import { WS_URL } from '../lib/config';
import { useAuth } from '../context/AuthContext';

const MAX_RECONNECT_ATTEMPTS = 6;
const BASE_RETRY_DELAY_MS = 3000;
const MAX_RETRY_DELAY_MS = 60000;

/**
 * Custom hook for authenticated WebSocket real-time updates.
 * Connects to the backend WebSocket with the user's JWT and calls onMessage when a notification arrives.
 * Uses exponential backoff with jitter to avoid hammering hibernating/rate-limited servers.
 *
 * @param {function} onMessage - Callback invoked with the parsed JSON data on each message.
 * @returns {React.MutableRefObject} A ref to the current WebSocket instance.
 */
export function useWebSocket(onMessage) {
    const { token } = useAuth();
    const wsRef = useRef(null);
    const reconnectTimer = useRef(null);
    const reconnectAttempts = useRef(0);
    const shouldReconnectRef = useRef(true);
    const connectRef = useRef(null);

    const scheduleReconnect = useCallback(() => {
        if (!shouldReconnectRef.current) return;
        if (reconnectAttempts.current >= MAX_RECONNECT_ATTEMPTS) {
            console.warn('[WS] Max reconnection attempts reached. Stopping reconnect.');
            return;
        }
        reconnectAttempts.current += 1;
        const backoffMs = Math.min(
            BASE_RETRY_DELAY_MS * (2 ** (reconnectAttempts.current - 1)),
            MAX_RETRY_DELAY_MS
        );
        const jitterMs = Math.floor(Math.random() * 1000);
        const delayMs = backoffMs + jitterMs;
        console.log(
            `[WS] Disconnected. Reconnecting in ${(delayMs / 1000).toFixed(1)}s... (attempt ${reconnectAttempts.current}/${MAX_RECONNECT_ATTEMPTS})`
        );
        clearTimeout(reconnectTimer.current);
        reconnectTimer.current = setTimeout(() => connectRef.current?.(), delayMs);
    }, []);

    const connect = useCallback(() => {
        if (!token || !shouldReconnectRef.current) return;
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
                if (event.code === 4001 || event.code === 4003) {
                    console.warn(`[WS] Connection closed by server (code ${event.code}). Not reconnecting.`);
                    return;
                }
                scheduleReconnect();
            };

            ws.onerror = (err) => {
                console.error('[WS] Error:', err);
                ws.close();
            };
        } catch (e) {
            console.error('[WS] Connection failed:', e);
            scheduleReconnect();
        }
    }, [onMessage, token, scheduleReconnect]);

    useEffect(() => {
        shouldReconnectRef.current = true;
        connectRef.current = connect;
        connect();

        // Send periodic pings to keep connection alive
        const pingInterval = setInterval(() => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
                wsRef.current.send('ping');
            }
        }, 30000);

        return () => {
            shouldReconnectRef.current = false;
            clearInterval(pingInterval);
            clearTimeout(reconnectTimer.current);
            if (wsRef.current) {
                wsRef.current.close();
            }
        };
    }, [connect]);

    return wsRef;
}
