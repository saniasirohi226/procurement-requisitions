import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { useLocation } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';

const ALERT_POLL_INTERVAL_MS = 60000;

const AlertsContext = createContext(null);

export function AlertsProvider({ children }) {
  const { isAuthenticated, user } = useAuth();
  const location = useLocation();
  const [alertCount, setAlertCount] = useState(0);

  const isAuthenticatedRef = useRef(isAuthenticated && Boolean(user));
  const requestIdRef = useRef(0);

  isAuthenticatedRef.current = isAuthenticated && Boolean(user);

  const refreshAlertCount = useCallback(async () => {
    if (!isAuthenticatedRef.current) {
      requestIdRef.current += 1;
      setAlertCount(0);
      return;
    }

    const requestId = ++requestIdRef.current;
    try {
      const data = await api.get('/alerts/count');
      if (
        isAuthenticatedRef.current &&
        requestId === requestIdRef.current &&
        typeof data?.count === 'number'
      ) {
        setAlertCount(data.count);
      }
    } catch {
      // Preserve the last count so transient polling failures never break the UI
    }
  }, []);

  // Reset on logout and refresh on first load and every route change
  useEffect(() => {
    if (!isAuthenticated || !user) {
      requestIdRef.current += 1;
      setAlertCount(0);
      return;
    }
    refreshAlertCount();
  }, [isAuthenticated, user, location.pathname, location.search, refreshAlertCount]);

  // Refresh on tab focus and every 60s while visible
  useEffect(() => {
    if (!isAuthenticated || !user) {
      return undefined;
    }

    let intervalId = null;

    const startPolling = () => {
      if (intervalId === null) {
        intervalId = setInterval(() => {
          refreshAlertCount();
        }, ALERT_POLL_INTERVAL_MS);
      }
    };

    const stopPolling = () => {
      if (intervalId !== null) {
        clearInterval(intervalId);
        intervalId = null;
      }
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        refreshAlertCount();
        startPolling();
      } else {
        stopPolling();
      }
    };

    if (document.visibilityState === 'visible') {
      startPolling();
    }
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      stopPolling();
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [isAuthenticated, user, refreshAlertCount]);

  const value = {
    alertCount,
    refreshAlertCount,
  };

  return (
    <AlertsContext.Provider value={value}>{children}</AlertsContext.Provider>
  );
}

export function useAlerts() {
  const context = useContext(AlertsContext);
  if (!context) {
    throw new Error('useAlerts must be used within an AlertsProvider');
  }
  return context;
}
