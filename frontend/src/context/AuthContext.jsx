import { createContext, useContext, useEffect, useState } from 'react';
import api from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem('gramik_token'));
  const [agent, setAgent] = useState(() => {
    try {
      const raw = localStorage.getItem('gramik_agent');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(Boolean(token));

  useEffect(() => {
    const handleUnauth = () => {
      setToken(null);
      setAgent(null);
    };
    window.addEventListener('gramik:unauthorized', handleUnauth);
    return () => window.removeEventListener('gramik:unauthorized', handleUnauth);
  }, []);

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .get('/api/auth/me')
      .then((res) => {
        setAgent(res.data);
        localStorage.setItem('gramik_agent', JSON.stringify(res.data));
      })
      .catch(() => {
        localStorage.removeItem('gramik_token');
        localStorage.removeItem('gramik_agent');
        setToken(null);
        setAgent(null);
      })
      .finally(() => setLoading(false));
  }, [token]);

  const login = async (email, password) => {
    const res = await api.post('/api/auth/login', { email, password });
    const { access_token, agent: user } = res.data;
    localStorage.setItem('gramik_token', access_token);
    localStorage.setItem('gramik_agent', JSON.stringify(user));
    setToken(access_token);
    setAgent(user);
    return user;
  };

  const logout = () => {
    localStorage.removeItem('gramik_token');
    localStorage.removeItem('gramik_agent');
    setToken(null);
    setAgent(null);
  };

  return (
    <AuthContext.Provider value={{ token, agent, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
