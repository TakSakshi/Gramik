import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || '';

const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('gramik_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('gramik_token');
      localStorage.removeItem('gramik_agent');
      if (window.location.pathname !== '/login') {
        window.dispatchEvent(new Event('gramik:unauthorized'));
      }
    }
    return Promise.reject(error);
  }
);

export default api;
