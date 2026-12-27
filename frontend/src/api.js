// frontend/src/api.js
import axios from "axios";

const API_ORIGIN = import.meta.env.PROD ? "" : "http://localhost:8000";
const BASE_URL = `${API_ORIGIN}/api`;

const api = axios.create({ baseURL: BASE_URL });

export const resolveImageUrl = (path) => {
  if (!path) return null;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_ORIGIN}${path}`;
};

export const getPlanograms = async () => {
  const res = await api.get("/planograms");
  return res.data;
};

export const getSamples = async () => {
  const res = await api.get("/samples");
  return res.data;
};

export const analyzeShelf = async (
  file,
  storeName,
  notes = "",
  planogramPreset = "general",
  planogramRules = "",
) => {
  const formData = new FormData();
  formData.append("image", file);
  formData.append("store_name", storeName);
  formData.append("notes", notes);
  formData.append("planogram_preset", planogramPreset);
  formData.append("planogram_rules", planogramRules);
  const res = await api.post("/analyze", formData);
  return res.data;
};

export const analyzeSample = async (
  sampleId,
  { storeName, planogramPreset, planogramRules = "", notes = "", live = false } = {},
) => {
  const res = await api.post(`/demo/analyze/${encodeURIComponent(sampleId)}`, {
    store_name: storeName,
    planogram_preset: planogramPreset,
    planogram_rules: planogramRules,
    notes,
    live,
  });
  return res.data;
};

export const getAuditDetail = async (auditId) => {
  const res = await api.get(`/audits/${encodeURIComponent(auditId)}`);
  return res.data;
};

export const sendChatMessage = async (storeName, message) => {
  const formData = new FormData();
  formData.append("store_name", storeName);
  formData.append("message", message);
  const res = await api.post("/chat", formData);
  return res.data;
};

export const getHistory = async (storeName) => {
  const res = await api.get(`/history/${encodeURIComponent(storeName)}`);
  return res.data;
};

export const getStats = async () => {
  const res = await api.get("/stats");
  return res.data;
};
