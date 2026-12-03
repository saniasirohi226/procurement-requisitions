import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { applyTheme, getCurrentTheme, initThemeEngine } from './theme';

const ThemeContext = createContext(null);

export function ThemeProvider({ children }) {
  const [theme, setThemeState] = useState(() => initThemeEngine());

  useEffect(() => {
    setThemeState(getCurrentTheme());

    const handleThemeChange = (event) => {
      const next = event?.detail?.theme || getCurrentTheme();
      setThemeState(next);
    };

    window.addEventListener('themechange', handleThemeChange);
    return () => {
      window.removeEventListener('themechange', handleThemeChange);
    };
  }, []);

  const setTheme = useCallback((mode) => {
    const normalized = applyTheme(mode, { persist: true, dispatch: true });
    setThemeState(normalized);
  }, []);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => {
      const next = prev === 'dark' ? 'light' : 'dark';
      applyTheme(next, { persist: true, dispatch: true });
      return next;
    });
  }, []);

  return (
    <ThemeContext.Provider
      value={{
        theme,
        isDark: theme === 'dark',
        setTheme,
        toggleTheme,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return ctx;
}
