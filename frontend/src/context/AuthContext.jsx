import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    setUser(null);
    setToken(null);
    localStorage.removeItem('lexiscreen_token');
    localStorage.removeItem('lexiscreen_user');
    localStorage.removeItem('lexiscreen_active_child_id');
  }, []);

  useEffect(() => {
    let active = true;
    async function initAuth() {
      try {
        const storedToken = localStorage.getItem('lexiscreen_token');
        const storedUser = localStorage.getItem('lexiscreen_user');
        if (storedToken && storedUser) {
          setToken(storedToken);
          setUser(JSON.parse(storedUser));
          // Validate stored token against backend; clear stale/expired sessions automatically
          try {
            const me = await api.getMe();
            if (active && me?.user) {
              setUser(me.user);
              localStorage.setItem('lexiscreen_user', JSON.stringify(me.user));
            }
          } catch (verifyErr) {
            if (active && /token/i.test(verifyErr?.message || '')) {
              logout();
            }
          }
        }
      } catch (err) {
        console.error('[AuthContext] Load error:', err);
      } finally {
        if (active) setLoading(false);
      }
    }
    initAuth();
    return () => { active = false; };
  }, [logout]);

  useEffect(() => {
    const onExpired = () => logout();
    window.addEventListener('lexiscreen:auth-expired', onExpired);
    return () => window.removeEventListener('lexiscreen:auth-expired', onExpired);
  }, [logout]);

  const login = (userData, userToken) => {
    setUser(userData);
    setToken(userToken);
    localStorage.setItem('lexiscreen_token', userToken);
    localStorage.setItem('lexiscreen_user', JSON.stringify(userData));
  };

  return (
    <AuthContext.Provider value={{ user, token, isAuthenticated: Boolean(user && token), loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
}
