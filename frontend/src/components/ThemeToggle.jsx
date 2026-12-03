import React from 'react';
import { useTheme } from '../theme/ThemeContext';
import './ThemeToggle.css';

export function ThemeToggle({ compactLabelOnMobile = true }) {
  const { theme, setTheme } = useTheme();
  const isLight = theme === 'light';

  return (
    <div
      className="theme-toggle"
      role="group"
      aria-label="Theme mode"
    >
      <button
        type="button"
        className={`theme-toggle-btn ${isLight ? 'is-active' : ''}`}
        aria-pressed={isLight}
        onClick={() => setTheme('light')}
      >
        <span className="material-symbols-outlined theme-toggle-icon" aria-hidden="true">
          light_mode
        </span>
        <span className={compactLabelOnMobile ? 'theme-toggle-label-responsive' : ''}>
          Evening
        </span>
      </button>
      <button
        type="button"
        className={`theme-toggle-btn ${!isLight ? 'is-active' : ''}`}
        aria-pressed={!isLight}
        onClick={() => setTheme('dark')}
      >
        <span className="material-symbols-outlined theme-toggle-icon" aria-hidden="true">
          dark_mode
        </span>
        <span className={compactLabelOnMobile ? 'theme-toggle-label-responsive' : ''}>
          Night
        </span>
      </button>
    </div>
  );
}
