export const THEME_STORAGE_KEY = 'procurement-portal-theme';

const THEME_META_COLOR = {
  light: '#FAF8F5',
  dark: '#0E131F',
};

export function normalizeTheme(mode) {
  return mode === 'dark' ? 'dark' : 'light';
}

export function getSavedTheme() {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === 'dark' || saved === 'light') {
      return saved;
    }
  } catch {
    // Ignore storage access errors in restricted environments
  }
  return null;
}

export function getSystemTheme() {
  if (
    typeof window !== 'undefined' &&
    window.matchMedia &&
    window.matchMedia('(prefers-color-scheme: dark)').matches
  ) {
    return 'dark';
  }
  return 'light';
}

export function getCurrentTheme() {
  if (typeof document !== 'undefined') {
    return document.documentElement.classList.contains('dark') ? 'dark' : 'light';
  }
  return getSavedTheme() ?? getSystemTheme();
}

function updateThemeColorMeta(mode) {
  if (typeof document === 'undefined') return;
  let meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) {
    meta = document.createElement('meta');
    meta.setAttribute('name', 'theme-color');
    document.head.appendChild(meta);
  }
  meta.setAttribute('content', THEME_META_COLOR[mode]);
}

export function applyTheme(mode, { persist = true, dispatch = true } = {}) {
  const normalized = normalizeTheme(mode);

  if (typeof document !== 'undefined') {
    const root = document.documentElement;
    root.classList.toggle('dark', normalized === 'dark');
    root.style.colorScheme = normalized;
    updateThemeColorMeta(normalized);
  }

  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, normalized);
    } catch {
      // Ignore storage access errors in restricted environments
    }
  }

  if (typeof window !== 'undefined') {
    if (typeof window.setFooterTheme === 'function') {
      try {
        window.setFooterTheme(normalized);
      } catch {
        // Ignore footer hook errors
      }
    }
    if (dispatch) {
      window.dispatchEvent(
        new CustomEvent('themechange', { detail: { theme: normalized } })
      );
    }
  }

  return normalized;
}

let initialized = false;

export function initThemeEngine() {
  if (typeof window === 'undefined') return getCurrentTheme();

  if (!initialized) {
    initialized = true;
    window.setSiteTheme = (mode) =>
      applyTheme(mode, { persist: true, dispatch: true });

    window.addEventListener('storage', (event) => {
      if (event.key !== null && event.key !== THEME_STORAGE_KEY) return;
      const next =
        event.newValue === 'dark' || event.newValue === 'light'
          ? event.newValue
          : getSavedTheme() ?? getSystemTheme();
      applyTheme(next, { persist: false, dispatch: true });
    });

    if (window.matchMedia) {
      const mql = window.matchMedia('(prefers-color-scheme: dark)');
      const handleSystemChange = (event) => {
        if (getSavedTheme() === null) {
          applyTheme(event.matches ? 'dark' : 'light', {
            persist: false,
            dispatch: true,
          });
        }
      };
      if (typeof mql.addEventListener === 'function') {
        mql.addEventListener('change', handleSystemChange);
      } else if (typeof mql.addListener === 'function') {
        mql.addListener(handleSystemChange);
      }
    }
  }

  const initial = getSavedTheme() ?? getSystemTheme();
  return applyTheme(initial, { persist: false, dispatch: false });
}

if (typeof window !== 'undefined') {
  initThemeEngine();
}
