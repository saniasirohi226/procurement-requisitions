import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api, getToken, setToken, removeToken } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // Restore user session on startup if token is present in localStorage
  const restoreSession = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }

    try {
      const userData = await api.get('/me');
      setUser(userData);
    } catch (err) {
      // If token is invalid or expired, clear it
      removeToken();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    restoreSession();
  }, [restoreSession]);

  /**
   * Log in user using email and password.
   *
   * @param {string} email
   * @param {string} password
   */
  const login = async (email, password) => {
    // skipAuthRedirect prevents 401s from forcing a window reload/redirect loop
    const response = await api.post(
      '/auth/login',
      { email, password },
      { skipAuthRedirect: true }
    );

    const token = response.access_token;
    setToken(token);

    // Fetch user details from /me to guarantee accurate, server-validated state
    const userData = await api.get('/me');
    setUser(userData);
    return userData;
  };

  /**
   * Log out user: remove token and reset state.
   */
  const logout = () => {
    removeToken();
    setUser(null);
  };

  const value = {
    user,
    loading,
    isAuthenticated: !!user,
    login,
    logout,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
