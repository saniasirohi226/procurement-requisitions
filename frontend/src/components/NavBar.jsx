import React, { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { useAlerts } from '../context/AlertsContext';
import notify from '../notifications/notify';
import { BrandMark } from './BrandMark';
import { ThemeToggle } from './ThemeToggle';
import './NavBar.css';

function getUserInitials(email) {
  if (!email || typeof email !== 'string') return 'U';
  const local = email.split('@')[0] || '';
  const parts = local.split(/[._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  const alnum = local.replace(/[^a-zA-Z0-9]/g, '');
  if (alnum.length >= 2) {
    return alnum.slice(0, 2).toUpperCase();
  }
  return (alnum[0] || 'U').toUpperCase();
}

const DASHBOARD_SECTIONS = [
  { id: 'overview', label: 'Overview' },
  { id: 'approvals', label: 'Approvals' },
  { id: 'orders', label: 'Orders' },
  { id: 'activity', label: 'Activity' },
];

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function NavBar() {
  const { user, loading, logout } = useAuth();
  const { alertCount } = useAlerts();
  const navigate = useNavigate();
  const location = useLocation();

  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [visibleSections, setVisibleSections] = useState([]);
  const [activeSectionId, setActiveSectionId] = useState('overview');

  const menuToggleRef = useRef(null);
  const mobileDrawerRef = useRef(null);
  const wasMobileMenuOpenRef = useRef(false);

  const badgeText = alertCount > 99 ? '99+' : String(alertCount);
  const userInitials = getUserInitials(user?.email);

  useEffect(() => {
    if (!user) {
      setShowLogoutConfirm(false);
    }
  }, [user]);

  // Close mobile drawer on route change
  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname, location.search]);

  // Discover mounted dashboard sections and highlight active section on scroll
  const isDashboardView = Boolean(user && location.pathname === '/');
  useEffect(() => {
    if (!isDashboardView) {
      setVisibleSections([]);
      return undefined;
    }

    let io = null;
    const syncSections = () => {
      const present = DASHBOARD_SECTIONS.filter((sec) =>
        Boolean(document.getElementById(sec.id))
      );
      setVisibleSections((prev) => {
        if (
          prev.length === present.length &&
          prev.every((item, i) => item.id === present[i].id)
        ) {
          return prev;
        }
        return present;
      });

      if (io) {
        io.disconnect();
      }
      if (present.length > 0 && typeof IntersectionObserver !== 'undefined') {
        io = new IntersectionObserver(
          (entries) => {
            const visible = entries
              .filter((e) => e.isIntersecting)
              .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
            if (visible.length > 0) {
              setActiveSectionId(visible[0].target.id);
            }
          },
          { rootMargin: '-72px 0px -55% 0px', threshold: 0.05 }
        );
        present.forEach((sec) => {
          const el = document.getElementById(sec.id);
          if (el) io.observe(el);
        });
      }
    };

    syncSections();
    const mo = new MutationObserver(syncSections);
    const rootEl = document.getElementById('dashboard-root') || document.body;
    mo.observe(rootEl, { childList: true, subtree: true });

    const onScrollTop = () => {
      if (window.scrollY < 48 && document.getElementById('overview')) {
        setActiveSectionId('overview');
      }
    };
    window.addEventListener('scroll', onScrollTop, { passive: true });

    return () => {
      mo.disconnect();
      if (io) io.disconnect();
      window.removeEventListener('scroll', onScrollTop);
    };
  }, [isDashboardView]);

  const handleSectionAnchorClick = (e, sectionId) => {
    const target = document.getElementById(sectionId);
    if (!target) return;
    e.preventDefault();
    setActiveSectionId(sectionId);
    setMobileMenuOpen(false);
    const reduced =
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', `#${sectionId}`);
    }
  };

  // Escape key for logout modal
  useEffect(() => {
    if (!showLogoutConfirm) return undefined;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setShowLogoutConfirm(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [showLogoutConfirm]);

  // Accessible mobile drawer focus trap, Escape close, and focus restore
  useEffect(() => {
    if (mobileMenuOpen) {
      wasMobileMenuOpenRef.current = true;
      const drawerEl = mobileDrawerRef.current;
      const focusables = drawerEl
        ? Array.from(drawerEl.querySelectorAll(FOCUSABLE_SELECTOR))
        : [];
      if (focusables.length > 0) {
        requestAnimationFrame(() => focusables[0].focus());
      }

      const handleDrawerKeyDown = (e) => {
        if (e.key === 'Escape') {
          e.preventDefault();
          setMobileMenuOpen(false);
          return;
        }
        if (e.key !== 'Tab' || !drawerEl) return;

        const items = Array.from(drawerEl.querySelectorAll(FOCUSABLE_SELECTOR));
        if (items.length === 0) return;

        const first = items[0];
        const last = items[items.length - 1];

        if (e.shiftKey) {
          if (document.activeElement === first || !drawerEl.contains(document.activeElement)) {
            e.preventDefault();
            last.focus();
          }
        } else if (document.activeElement === last || !drawerEl.contains(document.activeElement)) {
          e.preventDefault();
          first.focus();
        }
      };

      window.addEventListener('keydown', handleDrawerKeyDown);
      return () => {
        window.removeEventListener('keydown', handleDrawerKeyDown);
      };
    } else if (wasMobileMenuOpenRef.current) {
      wasMobileMenuOpenRef.current = false;
      menuToggleRef.current?.focus();
    }
    return undefined;
  }, [mobileMenuOpen]);

  const handleConfirmLogout = () => {
    setShowLogoutConfirm(false);
    setMobileMenuOpen(false);
    logout();
    notify.info('You have been signed out.');
    navigate('/login', { replace: true, state: null });
  };

  return (
    <>
      <header className="navbar">
        <div className="navbar-container">
          <div className="navbar-left">
            <NavLink to="/" className="navbar-brand">
              <BrandMark size={36} />
              <span className="navbar-title">Procurement Portal</span>
            </NavLink>

            {user && (
              <nav className="navbar-links" aria-label="Primary">
                {visibleSections.map((sec) => (
                  <a
                    key={sec.id}
                    href={`#${sec.id}`}
                    className={`nav-link ${activeSectionId === sec.id ? 'active' : ''}`}
                    aria-current={activeSectionId === sec.id ? 'location' : undefined}
                    onClick={(e) => handleSectionAnchorClick(e, sec.id)}
                  >
                    {sec.label}
                  </a>
                ))}
                <NavLink
                  to="/requisitions"
                  className={({ isActive }) =>
                    isActive ? 'nav-link active' : 'nav-link'
                  }
                >
                  Requisitions
                </NavLink>
                <NavLink
                  to="/alerts"
                  className={({ isActive }) =>
                    isActive ? 'nav-link active' : 'nav-link'
                  }
                >
                  <span>Alerts</span>
                  {alertCount > 0 && (
                    <span
                      className="nav-alert-badge tabular-nums"
                      aria-label={`${alertCount} overdue alerts`}
                    >
                      {badgeText}
                    </span>
                  )}
                </NavLink>
              </nav>
            )}
          </div>

          <div className="navbar-right">
            <div className="navbar-desktop-actions">
              <ThemeToggle />

              {loading ? (
                <div className="navbar-auth-skeleton skeleton-block" aria-hidden="true" />
              ) : user ? (
                <div className="navbar-user-section">
                  <div className="user-chip" title={`${user.email} (${user.role})`}>
                    <span className="user-initials" aria-hidden="true">
                      {userInitials}
                    </span>
                    <span className="user-email">{user.email}</span>
                    <span className={`role-tag role-${user.role}`}>{user.role}</span>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setShowLogoutConfirm(true)}
                    title="Sign out of your account"
                  >
                    <span className="material-symbols-outlined" aria-hidden="true">
                      logout
                    </span>
                    <span>Sign out</span>
                  </button>
                </div>
              ) : (
                <Link to="/login" className="btn btn-primary btn-sm">
                  Sign in
                </Link>
              )}
            </div>

            <div className="navbar-mobile-actions">
              <ThemeToggle compactLabelOnMobile />
              <button
                ref={menuToggleRef}
                type="button"
                className="mobile-menu-btn"
                aria-expanded={mobileMenuOpen}
                aria-controls="mobile-nav-drawer"
                aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
                onClick={() => setMobileMenuOpen((open) => !open)}
              >
                <span className="material-symbols-outlined" aria-hidden="true">
                  {mobileMenuOpen ? 'close' : 'menu'}
                </span>
              </button>
            </div>
          </div>
        </div>
      </header>

      {mobileMenuOpen && (
        <div
          className="mobile-drawer-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setMobileMenuOpen(false);
            }
          }}
        >
          <div
            ref={mobileDrawerRef}
            id="mobile-nav-drawer"
            className="mobile-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
          >
            <div className="mobile-drawer-header">
              <span className="mobile-drawer-heading">Menu</span>
              <button
                type="button"
                className="mobile-drawer-close"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
              >
                <span className="material-symbols-outlined" aria-hidden="true">
                  close
                </span>
              </button>
            </div>

            {user && (
              <div className="mobile-user-card">
                <span className="user-initials" aria-hidden="true">
                  {userInitials}
                </span>
                <div className="mobile-user-meta">
                  <span className="mobile-user-email">{user.email}</span>
                  <span className={`role-tag role-${user.role}`}>{user.role}</span>
                </div>
              </div>
            )}

            {user && (
              <nav className="mobile-nav-list" aria-label="Mobile navigation">
                {visibleSections.map((sec) => (
                  <a
                    key={sec.id}
                    href={`#${sec.id}`}
                    className={`mobile-nav-link ${activeSectionId === sec.id ? 'active' : ''}`}
                    aria-current={activeSectionId === sec.id ? 'location' : undefined}
                    onClick={(e) => handleSectionAnchorClick(e, sec.id)}
                  >
                    <span>{sec.label}</span>
                    <span className="material-symbols-outlined" aria-hidden="true">
                      arrow_downward
                    </span>
                  </a>
                ))}
                <NavLink
                  to="/requisitions"
                  className={({ isActive }) =>
                    isActive ? 'mobile-nav-link active' : 'mobile-nav-link'
                  }
                  onClick={() => setMobileMenuOpen(false)}
                >
                  <span>Requisitions</span>
                  <span className="material-symbols-outlined" aria-hidden="true">
                    chevron_right
                  </span>
                </NavLink>
                <NavLink
                  to="/alerts"
                  className={({ isActive }) =>
                    isActive ? 'mobile-nav-link active' : 'mobile-nav-link'
                  }
                  onClick={() => setMobileMenuOpen(false)}
                >
                  <span className="mobile-nav-label-row">
                    <span>Alerts</span>
                    {alertCount > 0 && (
                      <span className="nav-alert-badge tabular-nums">{badgeText}</span>
                    )}
                  </span>
                  <span className="material-symbols-outlined" aria-hidden="true">
                    chevron_right
                  </span>
                </NavLink>
              </nav>
            )}

            <div className="mobile-drawer-section">
              <span className="mobile-section-label">Theme</span>
              <ThemeToggle compactLabelOnMobile={false} />
            </div>

            <div className="mobile-drawer-footer">
              {loading ? (
                <div className="navbar-auth-skeleton skeleton-block" aria-hidden="true" />
              ) : user ? (
                <button
                  type="button"
                  className="btn btn-secondary btn-block"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    setShowLogoutConfirm(true);
                  }}
                >
                  <span className="material-symbols-outlined" aria-hidden="true">
                    logout
                  </span>
                  <span>Sign out</span>
                </button>
              ) : (
                <Link
                  to="/login"
                  className="btn btn-primary btn-block"
                  onClick={() => setMobileMenuOpen(false)}
                >
                  Sign in
                </Link>
              )}
            </div>
          </div>
        </div>
      )}

      {user && showLogoutConfirm && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setShowLogoutConfirm(false);
            }
          }}
        >
          <div
            className="modal-card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="logout-modal-title"
          >
            <h2 id="logout-modal-title" className="modal-title">
              Sign out?
            </h2>
            <p className="modal-body">
              Are you sure you want to sign out of {user.email}?
            </p>
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setShowLogoutConfirm(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={handleConfirmLogout}
              >
                Sign out
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
