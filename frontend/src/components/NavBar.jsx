import React from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import './NavBar.css';

export function NavBar() {
  const { user, logout } = useAuth();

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
          {/* Future items: Dashboard, Approvals, Alerts */}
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
