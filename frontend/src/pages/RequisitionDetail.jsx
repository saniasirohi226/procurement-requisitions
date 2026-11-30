import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import './RequisitionDetail.css';

export function RequisitionDetail() {
  const { id } = useParams();
  const { user } = useAuth();

  const [requisition, setRequisition] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [actionError, setActionError] = useState('');
  const [actionBusy, setActionBusy] = useState(false);

  const loadRequisition = useCallback(async () => {
    setLoadError('');
    try {
      const data = await api.get(`/requisitions/${id}`);
      setRequisition(data);
    } catch (err) {
      setLoadError(err.message || 'Failed to load requisition.');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    setLoading(true);
    loadRequisition();
  }, [loadRequisition]);

  const handleArchiveToggle = async () => {
    if (!requisition) return;
    const isArchived = Boolean(requisition.archived_at);
    const actionLabel = isArchived ? 'restore' : 'archive';

    const confirmed = window.confirm(
      `Are you sure you want to ${actionLabel} requisition #${requisition.id}?`
    );
    if (!confirmed) return;

    setActionError('');
    try {
      setActionBusy(true);
      await api.post(`/requisitions/${requisition.id}/${actionLabel}`);
      await loadRequisition();
    } catch (err) {
      setActionError(err.message || `Failed to ${actionLabel} requisition.`);
    } finally {
      setActionBusy(false);
    }
  };

  if (loading) {
    return (
      <main className="req-detail-container">
        <div className="req-state-card">
          <div className="spinner"></div>
          <p>Loading requisition...</p>
        </div>
      </main>
    );
  }

  if (loadError) {
    return (
      <main className="req-detail-container">
        <Link to="/requisitions" className="back-link">
          ← Back to requisitions
        </Link>
        <div className="alert alert-error" role="alert">
          <span className="alert-icon">⚠️</span>
          <span className="alert-message">{loadError}</span>
        </div>
      </main>
    );
  }

  if (!requisition) return null;

  const showEdit =
    user &&
    requisition.owner_id === user.id &&
    requisition.status === 'draft';
  const isApprover = user?.role === 'approver';
  const isArchived = Boolean(requisition.archived_at);

  return (
    <main className="req-detail-container">
      <div className="req-detail-header">
        <div>
          <Link to="/requisitions" className="back-link">
            ← Back to requisitions
          </Link>
          <div className="title-status-row">
            <h1>{requisition.title}</h1>
            <span className={`status-badge status-${requisition.status}`}>
              {requisition.status}
            </span>
          </div>
          <p className="page-subtitle">Requisition #{requisition.id}</p>
        </div>

        <div className="detail-actions">
          {showEdit && (
            <Link
              to={`/requisitions/${requisition.id}/edit`}
              className="btn btn-primary"
            >
              Edit
            </Link>
          )}
          {isApprover && (
            <button
              type="button"
              className="btn btn-secondary"
              disabled={actionBusy}
              onClick={handleArchiveToggle}
            >
              {actionBusy
                ? isArchived
                  ? 'Restoring...'
                  : 'Archiving...'
                : isArchived
                  ? 'Restore'
                  : 'Archive'}
            </button>
          )}
        </div>
      </div>

      {isArchived && (
        <div className="archived-banner" role="status">
          <strong>Archived:</strong> This requisition was archived on{' '}
          {new Date(requisition.archived_at).toLocaleString()}. It is hidden from
          default list views.
        </div>
      )}

      {actionError && (
        <div className="alert alert-error" role="alert">
          <span className="alert-icon">⚠️</span>
          <span className="alert-message">{actionError}</span>
        </div>
      )}

      <section className="detail-card">
        <div className="detail-card-header">
          <h2>Requisition Details</h2>
          <div className="server-total-box">
            <span className="server-total-label">Total</span>
            <span className="server-total-value">${requisition.total}</span>
          </div>
        </div>

        <div className="detail-grid">
          <div className="detail-field">
            <span className="detail-label">Vendor</span>
            <span className="detail-value">{requisition.vendor_name}</span>
          </div>

          <div className="detail-field">
            <span className="detail-label">Department</span>
            <span className="detail-value">{requisition.department}</span>
          </div>

          <div className="detail-field">
            <span className="detail-label">Needed by</span>
            <span className="detail-value">{requisition.needed_by}</span>
          </div>

          <div className="detail-field">
            <span className="detail-label">Owner</span>
            <span className="detail-value">User #{requisition.owner_id}</span>
          </div>

          <div className="detail-field">
            <span className="detail-label">Version</span>
            <span className="detail-value">v{requisition.version}</span>
          </div>

          <div className="detail-field">
            <span className="detail-label">Created</span>
            <span className="detail-value">
              {new Date(requisition.created_at).toLocaleString()}
            </span>
          </div>

          <div className="detail-field">
            <span className="detail-label">Last updated</span>
            <span className="detail-value">
              {new Date(requisition.updated_at).toLocaleString()}
            </span>
          </div>

          {requisition.received_at && (
            <div className="detail-field">
              <span className="detail-label">Received</span>
              <span className="detail-value">
                {new Date(requisition.received_at).toLocaleString()}
              </span>
            </div>
          )}
        </div>
      </section>

      <section className="detail-card">
        <div className="lines-header">
          <h2>Line Items</h2>
          <span className="lines-total-note">
            Server total: <strong>${requisition.total}</strong>
          </span>
        </div>

        {requisition.line_items.length === 0 ? (
          <p className="lines-empty">No line items on this requisition.</p>
        ) : (
          <div className="lines-table-wrap">
            <table className="req-table">
              <thead>
                <tr>
                  <th>Description</th>
                  <th className="num-col">Ordered qty</th>
                  <th className="num-col">Unit price</th>
                  <th className="num-col">Received qty</th>
                </tr>
              </thead>
              <tbody>
                {requisition.line_items.map((line) => (
                  <tr key={line.id}>
                    <td>{line.description}</td>
                    <td className="num-col">{line.ordered_qty}</td>
                    <td className="num-col money-cell">${line.unit_price}</td>
                    <td className="num-col">{line.received_qty}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
