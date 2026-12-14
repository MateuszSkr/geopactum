// src/services/api.js
import axios from "axios";

const resolveApiBaseUrl = () => {
  const configured = import.meta.env.VITE_API_URL;
  if (configured !== undefined && configured !== "") {
    return configured.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined") {
    const { protocol, hostname, port, origin } = window.location;
    if (port === "5173") {
      return `${protocol}//${hostname}:8000`;
    }
    if (hostname === "geopactum.pl" || hostname === "www.geopactum.pl") {
      return "https://api.geopactum.pl";
    }
    if (configured === "") {
      return "";
    }
    return origin;
  }
  return "http://localhost:8000";
};

const API_BASE_URL = resolveApiBaseUrl();

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
});

api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("sessionToken");
    if (token) {
      config.headers = config.headers || {};
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

export const checkGameSession = async (roomId, playerId) => {
  try {
    const token = typeof window !== "undefined" ? localStorage.getItem("sessionToken") : null;
    const response = await api.post("/game/check-session", {
      room_id: roomId,
      player_id: playerId,
      ...(token ? { token } : {}),
    });
    return response.data;
  } catch (error) {
    console.warn("Failed to check game session:", error);
    return { valid: false };
  }
};

export const extractMapGeoJsonData = async (mapType) => {
  try {
    const res = await fetch("/data/map.json");
    const data = await res.json();
    return data;
  } catch (error) {
    throw new Error(
      error.response?.data?.message || "Failed to get room status"
    );
  }
};

export const getGameHistory = async (roomId) => {
  const response = await api.get(`/game/${roomId}/history`);
  return response.data;
};

export default api;
