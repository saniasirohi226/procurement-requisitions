import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import './RequisitionsList.css';

const DEFAULT_PAGE_SIZE = 20;

export function RequisitionsList() {
  const { user } = useAuth();
  const [page, setPage] = useState(1);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [data, setData] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: DEFAULT_PAGE_SIZE,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;

    async function loadRequisitions() {
      setLoading(true);
      setError('');
      try {
        const params = new URLSearchParams({
          page: String(page),
          page_size: String(DEFAULT_PAGE_SIZE),
        });
        if (includeArchived) {
          params.set('include_archived', 'true');
        }
        const result = await api.get(`/requisitions?${params.toString()}`);
        if (!cancelled) {
          setData(result);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || 'Failed to load requisitions.');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    loadRequisitions();
    return () => {
      cancelled = true;
    };
  }, [page, includeArchived]);

  const totalPages = Math.max(1, Math.ceil(data.total / data.page_size));

  const handleToggleArchived = (e) => {
    setIncludeArchived(e.target.checked);
    setPage(1);
  };

  return (
    <main className="req-list-container">
      <div className="req-list-header">
        <div>
          <h1>Requisitions</h1>
          <p className="page-subtitle">
            Browse and track purchase requisitions
          </p>
        </div>

        {user?.role === 'requester' && (
          <Link to="/requisitions/new" className="btn btn-primary">
            New requisition
          </Link>
        )}
      </div>

      <div className="req-toolbar">
        <label className="checkbox-label">
          <input
            type="checkbox"
            checked={includeArchived}
            onChange={handleToggleArchived}
          />
          <span>Include archived</span>
        </label>

        <span className="req-total-count">
          {data.total} {data.total === 1 ? 'requisition' : 'requisitions'}
        </span>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          <span className="alert-icon">⚠️</span>
          <span className="alert-message">{error}</span>
        </div>
      )}

      {loading ? (
        <div className="req-state-card">
          <div className="spinner"></div>
          <p>Loading requisitions...</p>
        </div>
      ) : data.items.length === 0 ? (
        <div className="req-state-card">
          <p className="req-empty-title">No requisitions found</p>
          <p className="req-empty-subtitle">
            {includeArchived
              ? 'There are no requisitions matching your view.'
              : 'No active requisitions yet.'}
          </p>
        </div>
      ) : (
        <>
          <div className="table-card">
            <table className="req-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Vendor</th>
                  <th>Department</th>
                  <th>Status</th>
                  <th className="num-col">Total</th>
                  <th>Needed by</th>
                  <th>Owner</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((req) => (
                  <tr key={req.id} className={req.archived_at ? 'row-archived' : ''}>
                    <td>
                      <Link to={`/requisitions/${req.id}`} className="req-row-link">
                        {req.title}
                      </Link>
                      {req.archived_at && (
                        <span className="archived-pill">Archived</span>
                      )}
                    </td>
                    <td>{req.vendor_name}</td>
                    <td>{req.department}</td>
                    <td>
                      <span className={`status-badge status-${req.status}`}>
                        {req.status}
                      </span>
                    </td>
                    <td className="num-col money-cell">${req.total}</td>
                    <td>{req.needed_by}</td>
                    <td>User #{req.owner_id}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="pagination-bar">
            <span className="pagination-info">
              Page {data.page} of {totalPages} ({data.total} total)
            </span>
            <div className="pagination-controls">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={data.page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={data.page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </main>
  );
}
