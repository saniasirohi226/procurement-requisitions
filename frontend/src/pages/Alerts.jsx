import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAlerts } from '../context/AlertsContext';
import notify from '../notifications/notify';
import './RequisitionsList.css';

export function Alerts() {
  const { refreshAlertCount } = useAlerts();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [dismissingIds, setDismissingIds] = useState([]);
  const dismissingRef = useRef(new Set());

  useEffect(() => {
    let cancelled = false;

    async function loadAlerts() {
      setLoading(true);
      setLoadError('');
      try {
        const data = await api.get('/alerts');
        if (!cancelled) {
          setItems(Array.isArray(data?.items) ? data.items : []);
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err.message || 'Failed to load alerts.');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    loadAlerts();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleDismiss = async (requisitionId) => {
    if (dismissingRef.current.has(requisitionId)) {
      return;
    }

    dismissingRef.current.add(requisitionId);
    setDismissingIds((prev) => [...prev, requisitionId]);
    try {
      await api.post(`/alerts/${requisitionId}/dismiss`);
      setItems((prev) =>
        prev.filter((item) => item.requisition_id !== requisitionId)
      );
      refreshAlertCount();
      notify.success('Alert dismissed.');
    } catch (err) {
      notify.error(err.message || 'Failed to dismiss alert.');
    } finally {
      dismissingRef.current.delete(requisitionId);
      setDismissingIds((prev) => prev.filter((id) => id !== requisitionId));
    }
  };

  return (
    <main className="req-list-container">
      <div className="req-list-header">
        <div>
          <h1>Overdue Alerts</h1>
          <p className="page-subtitle">
            Ordered requisitions past their needed-by date with open quantities
          </p>
        </div>

        {!loading && !loadError && (
          <span className="req-total-count">
            {items.length} {items.length === 1 ? 'alert' : 'alerts'}
          </span>
        )}
      </div>

      {loadError && (
        <div className="alert alert-error" role="alert">
          <span className="material-symbols-outlined alert-icon" aria-hidden="true">
            error
          </span>
          <span className="alert-message">{loadError}</span>
        </div>
      )}

      {loading ? (
        <div className="req-state-card">
          <div className="spinner"></div>
          <p>Loading alerts...</p>
        </div>
      ) : loadError ? null : items.length === 0 ? (
        <div className="req-state-card">
          <p className="req-empty-title">No overdue requisitions</p>
          <p className="req-empty-subtitle">
            All visible ordered requisitions are on schedule or already dismissed.
          </p>
        </div>
      ) : (
        <div className="table-card">
          <table className="req-table">
            <thead>
              <tr>
                <th>Title</th>
                <th>Vendor</th>
                <th>Department</th>
                <th>Owner</th>
                <th>Needed by</th>
                <th className="num-col">Days overdue</th>
                <th className="num-col">Total</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const isDismissing = dismissingIds.includes(
                  item.requisition_id
                );
                return (
                  <tr key={item.requisition_id}>
                    <td>
                      <Link
                        to={`/requisitions/${item.requisition_id}`}
                        className="req-row-link"
                      >
                        {item.title}
                      </Link>
                    </td>
                    <td>{item.vendor_name}</td>
                    <td>{item.department}</td>
                    <td>{item.owner_email}</td>
                    <td className="font-mono">{item.needed_by}</td>
                    <td className="num-col font-mono">{item.days_overdue}</td>
                    <td className="num-col money-cell">${item.total}</td>
                    <td>
                      {item.dismissible && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={isDismissing}
                          onClick={() => handleDismiss(item.requisition_id)}
                        >
                          {isDismissing ? 'Dismissing...' : 'Dismiss'}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
