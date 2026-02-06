const API_BASE = "/api";

async function request(path) {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return res.json();
}

export const getOverview = () => request("/overview");
export const getRuns = (page = 1, pageSize = 50) => request(`/runs?page=${page}&pageSize=${pageSize}`);
export const getSymbols = () => request("/symbols");
export const getSectors = () => request("/sectors");
export const getPredictions = (params) => {
  const query = new URLSearchParams(params);
  return request(`/predictions?${query.toString()}`);
};
export const getNews = (params) => {
  const query = new URLSearchParams(params);
  return request(`/news?${query.toString()}`);
};
export const getPriceVsPrediction = (params) => {
  const query = new URLSearchParams(params);
  return request(`/metrics/price-vs-prediction?${query.toString()}`);
};
export const getNewsMetrics = (params) => {
  const query = new URLSearchParams(params);
  return request(`/metrics/news?${query.toString()}`);
};

export const getPredictionsByRuns = (params) => {
  const query = new URLSearchParams(params);
  return request(`/predictions/by-runs?${query.toString()}`);
};

export const getSectorPredictions = (sectorId, params = {}) => {
  const query = new URLSearchParams(params);
  return request(`/sectors/${sectorId}/predictions?${query.toString()}`);
};

export const exportNewsUrl = (params) => {
  const query = new URLSearchParams(params);
  return `${API_BASE}/news/export?${query.toString()}`;
};

export const exportPredictionsUrl = (params) => {
  const query = new URLSearchParams(params);
  return `${API_BASE}/predictions/export?${query.toString()}`;
};
