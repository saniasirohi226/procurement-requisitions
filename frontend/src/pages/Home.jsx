import React from 'react';
import { useAuth } from '../auth/AuthContext';
import { Dashboard } from '../components/Dashboard';
import { PortalHero } from '../components/PortalHero';
import './Home.css';

export function Home() {
  const { user, loading, isAuthenticated } = useAuth();

  if (loading) {
    return (
      <main className="home-skeleton-wrap" aria-busy="true" aria-label="Loading workspace">
        <div className="home-skeleton-card">
          <div className="skeleton-block home-skel-pill" />
          <div className="skeleton-block home-skel-title" />
          <div className="skeleton-block home-skel-line" />
          <div className="skeleton-block home-skel-line short" />
          <div className="skeleton-block home-skel-btn" />
        </div>
      </main>
    );
  }

  if (!isAuthenticated || !user) {
    return <PortalHero />;
  }

  return <Dashboard user={user} />;
}
