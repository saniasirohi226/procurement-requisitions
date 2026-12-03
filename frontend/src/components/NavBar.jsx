import React, { useEffect, useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { useAlerts } from '../context/AlertsContext';
import './NavBar.css';

export function NavBar() {
  const { user, logout } = useAuth();
  const { alertCount } = useAlerts();
  const navigate = useNavigate();
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const badgeText = alertCount > 99 ? '99+' : String(alertCount);

  useEffect(() => {
    if (!user) {
      setShowLogoutConfirm(false);
    }
  }, [user]);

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

  const handleConfirmLogout = () => {
    setShowLogoutConfirm(false);
    logout();
    navigate('/login', { replace: true, state: null });
  };

  return (
    <>
      <header className="navbar">
      <div className="navbar-container">
        <NavLink to="/" className="navbar-brand">
          <span className="navbar-logo-icon">📦</span>
          <span className="navbar-title">Procurement Portal</span>
        </NavLink>

        <nav className="navbar-links" aria-label="Main Navigation">
          <NavLink
            to="/requisitions"
            className={({ isActive }) =>
              isActive ? 'nav-link active' : 'nav-link'
            }
          >
            Requisitions
          </NavLink>
          {user && (
            <NavLink
              to="/alerts"
              className={({ isActive }) =>
                isActive ? 'nav-link active' : 'nav-link'
              }
            >
              <span>Alerts</span>
              {alertCount > 0 && (
                <span
                  className="nav-alert-badge"
                  aria-label={`${alertCount} overdue alerts`}
                >
                  {badgeText}
                </span>
              )}
            </NavLink>
          )}
        </nav>

        <div className="navbar-user-section">
          {user && (
            <>
              <div className="user-badge">
                <span className="user-email">{user.email}</span>
                <span className={`role-tag role-${user.role}`}>
                  {user.role}
                </span>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setShowLogoutConfirm(true)}
                title="Sign out of your account"
              >
                Sign out
              </button>
            </>
          )}
        </div>
      </div>
    </header>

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
              Log out?
            </h2>
            <p className="modal-body">
              Are you sure you want to log out of your account?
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
                Log out
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
