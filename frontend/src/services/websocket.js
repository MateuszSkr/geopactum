// src/services/websocket.js
const NON_RETRYABLE_CLOSE_CODES = new Set([1000, 1013, 4000, 4002, 4003, 4004, 4009, 4010, 4029]);

const resolveWsBaseUrl = () => {
  const configured = import.meta.env.VITE_WS_URL;
  if (configured !== undefined && configured !== "") {
    return configured.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined") {
    const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const { hostname, port, host } = window.location;
    if (port === "5173") {
      return `${wsProtocol}//${hostname}:8000`;
    }
    if (hostname === "geopactum.pl" || hostname === "www.geopactum.pl") {
      return "wss://api.geopactum.pl";
    }
    if (configured === "") {
      return `${wsProtocol}//${host}`;
    }
    return `${wsProtocol}//${host}`;
  }
  return "ws://localhost:8000";
};

export const buildWsProtocols = (token) => {
  if (typeof token === "string" && token.trim()) {
    return ["geopactum", `jwt.${token.trim()}`];
  }
  return ["geopactum"];
};

class WebSocketService {
  constructor() {
    this.ws = null;
    this.path = null;
    this.token = null;
    this.listeners = new Map();
    this.reconnectAttempts = 0;
    this.maxReconnectAttempts = 5;
    this.reconnectDelay = 1000;
    this.reconnectTimer = null;
    this.manualDisconnect = false;

    if (typeof window !== "undefined") {
      const handleUnload = () => {
        this.manualDisconnect = true;
        this._clearReconnectTimer();
        if (this.ws) {
          try {
            this.ws.close(1000, "Window unload");
          } catch (e) {}
          this.ws = null;
        }
      };
      window.addEventListener("beforeunload", handleUnload);
      window.addEventListener("pagehide", handleUnload);
    }
  }

  _clearReconnectTimer() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  connect({ path, token = null }) {
    this._clearReconnectTimer();
    this.manualDisconnect = false;

    if (this.ws) {
      if (this.ws.readyState === WebSocket.OPEN && this.path === path && this.token === token) {
        return;
      }
      try {
        this.ws.close(1000, "Reconnecting");
      } catch (e) {}
      this.ws = null;
    }

    this.path = path;
    this.token = token;
    const wsUrl = resolveWsBaseUrl();
    const url = `${wsUrl}/ws/${path}`;
    const protocols = buildWsProtocols(token);

    const socket = new WebSocket(url, protocols);
    this.ws = socket;

    socket.onopen = () => {
      if (this.ws !== socket) return;
      this.reconnectAttempts = 0;
    };

    socket.onmessage = (event) => {
      if (this.ws !== socket) return;
      try {
        const data = JSON.parse(event.data);
        if (data.type === "ping") {
          this.send("pong", {});
          return;
        }
        this.emit(data.type, data);
      } catch (error) {
        console.error("Failed to parse WebSocket message:", error);
      }
    };

    socket.onclose = (event) => {
      if (this.ws !== socket) return;
      this.ws = null;
      this.emit("disconnected", event);

      if (
        !this.manualDisconnect &&
        !NON_RETRYABLE_CLOSE_CODES.has(event?.code) &&
        this.path &&
        this.reconnectAttempts < this.maxReconnectAttempts
      ) {
        const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts);
        this.reconnectAttempts += 1;
        this.reconnectTimer = setTimeout(() => {
          if (!this.manualDisconnect && this.path) {
            this.connect({ path: this.path, token: this.token });
          }
        }, delay);
      } else if (!this.manualDisconnect && !NON_RETRYABLE_CLOSE_CODES.has(event?.code)) {
        this.emit("reconnect_exhausted", event);
      }
    };

    socket.onerror = (error) => {
      if (this.ws !== socket) return;
      console.error("WebSocket error:", error);
      this.emit("error", error);
    };
  }

  disconnect() {
    this.manualDisconnect = true;
    this._clearReconnectTimer();
    this.reconnectAttempts = 0;
    if (this.ws) {
      try {
        this.ws.close(1000, "Client disconnect");
      } catch (e) {}
      this.ws = null;
    }
  }

  send(type, data) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type, data }));
      return true;
    }
    console.warn("WebSocket not connected, cannot send message");
    return false;
  }

  on(event, callback) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, []);
    }
    this.listeners.get(event).push(callback);
  }

  off(event, callback) {
    if (this.listeners.has(event)) {
      const callbacks = this.listeners.get(event);
      const index = callbacks.indexOf(callback);
      if (index > -1) {
        callbacks.splice(index, 1);
      }
    }
  }

  emit(event, ...args) {
    if (this.listeners.has(event)) {
      this.listeners.get(event).forEach((callback) => {
        try {
          callback(...args);
        } catch (error) {
          console.error("Error in WebSocket event callback:", error);
        }
      });
    }
  }

  selectRegion(regionId) {
    this.send("update_region_selection", {
      region_id: regionId,
    });
  }

  endRound(playerId, actions) {
    this.send("end_round", {
      [playerId]: actions,
    });
  }
}

export { NON_RETRYABLE_CLOSE_CODES };
export default new WebSocketService();
