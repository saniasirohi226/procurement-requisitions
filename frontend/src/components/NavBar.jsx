import React from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { useAlerts } from '../context/AlertsContext';
import './NavBar.css';

export function NavBar() {
  const { user, logout } = useAuth();
  const { alertCount } = useAlerts();
  const badgeText = alertCount > 99 ? '99+' : String(alertCount);

  return (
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
                onClick={logout}
                title="Sign out of your account"
              >
                Sign out
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
