// src/hooks/useWebSocket.js
import { useEffect, useRef } from "react";
import WebSocketService from "../services/websocket";

export const useWebSocket = ({ path, token = null, autoConnect = false }) => {
  const wsRef = useRef(WebSocketService);

  const connect = () => {
    wsRef.current.connect({ path, token });
  };

  const disconnect = () => {
    wsRef.current.disconnect();
  };

  useEffect(() => {
    if (autoConnect) {
      connect();
    }
    return () => {
      disconnect();
    };
  }, [path, token, autoConnect]);

  return { ws: wsRef.current, connect, disconnect };
};
