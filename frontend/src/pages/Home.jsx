import React from 'react';
import { useAuth } from '../auth/AuthContext';
import './Home.css';

export function Home() {
  const { user } = useAuth();

  if (!user) {
    return null;
  }

  const isApprover = user.role === 'approver';
  const isRequester = user.role === 'requester';

  // Format currency with standard decimal representation
  const formatCurrency = (amount) => {
    if (amount === null || amount === undefined) return 'N/A';
    const num = Number(amount);
    return isNaN(num)
      ? `$${amount}`
      : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(num);
  };

  return (
    <main className="home-container">
      <div className="page-header">
        <h1>Overview</h1>
        <p className="page-subtitle">Welcome back, {user.email}</p>
      </div>

      <div className="profile-card">
        <div className="profile-header">
          <h2>Account Details</h2>
          <span className={`role-tag role-${user.role}`}>
            {user.role}
          </span>
        </div>

        <div className="profile-grid">
          <div className="profile-item">
            <span className="profile-label">Email Address</span>
            <span className="profile-value">{user.email}</span>
          </div>

          <div className="profile-item">
            <span className="profile-label">Role</span>
            <span className="profile-value capitalize">{user.role}</span>
          </div>

          {isApprover && (
            <div className="profile-item highlight">
              <span className="profile-label">Approval Limit</span>
              <span className="profile-value limit-value">
                {formatCurrency(user.approval_limit)}
              </span>
            </div>
          )}
        </div>
      </div>

      {isRequester && (
        <section className="role-section requester-section">
          <h3>Requester Workspace</h3>
          <p>
            Welcome to your procurement space. You can create purchase requisitions,
            specify item details, and track them through the approval and receiving cycle.
          </p>
          <div className="placeholder-info">
            <span className="info-badge">Foundation Active</span>
            <span>Procurement and line-item creation modules will appear here.</span>
          </div>
        </section>
      )}

      {isApprover && (
        <section className="role-section approver-section">
          <h3>Approver Authority</h3>
          <p>
            You are authorized to review and approve submitted purchase requisitions with a
            total value at or below your limit of{' '}
            <strong>{formatCurrency(user.approval_limit)}</strong>.
          </p>
          <div className="placeholder-info">
            <span className="info-badge">Foundation Active</span>
            <span>Approval queues, bulk actions, and order tracking will appear here.</span>
          </div>
        </section>
      )}
    </main>
  );
}
