import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { RequisitionComments } from '../components/RequisitionComments';
import { RequisitionTimeline } from '../components/RequisitionTimeline';
import { useAlerts } from '../context/AlertsContext';
import './RequisitionDetail.css';

export function RequisitionDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const { refreshAlertCount } = useAlerts();

  const [requisition, setRequisition] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [actionError, setActionError] = useState('');
  const [actionSuccess, setActionSuccess] = useState('');
  const [activeAction, setActiveAction] = useState('');

  const [showRejectForm, setShowRejectForm] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const [rejectValidationError, setRejectValidationError] = useState('');

  const [approvers, setApprovers] = useState([]);
  const [selectedApproverId, setSelectedApproverId] = useState('');
  const [assignBusy, setAssignBusy] = useState(false);
  const [assignError, setAssignError] = useState('');
  const [assignSuccess, setAssignSuccess] = useState('');

  const [receiveQtyByLine, setReceiveQtyByLine] = useState({});
  const [receivingLineId, setReceivingLineId] = useState(null);
  const [receiveError, setReceiveError] = useState('');
  const [receiveSuccess, setReceiveSuccess] = useState('');

  const [newNeededBy, setNewNeededBy] = useState('');
  const [extendBusy, setExtendBusy] = useState(false);
  const [extendError, setExtendError] = useState('');
  const [extendSuccess, setExtendSuccess] = useState('');

  const [timelineItems, setTimelineItems] = useState([]);
  const [timelineLoading, setTimelineLoading] = useState(true);
  const [timelineError, setTimelineError] = useState('');
  const [timelineNotVisible, setTimelineNotVisible] = useState(false);
  const [timelineRefreshKey, setTimelineRefreshKey] = useState(0);
  const [timelineOpen, setTimelineOpen] = useState(false);
  const [commentsOpen, setCommentsOpen] = useState(false);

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
    let cancelled = false;

    async function loadTimeline() {
      setTimelineLoading(true);
      setTimelineError('');
      setTimelineNotVisible(false);
      try {
        const data = await api.get(`/requisitions/${id}/timeline`);
        if (!cancelled) {
          setTimelineItems(Array.isArray(data?.items) ? data.items : []);
        }
      } catch (err) {
        if (!cancelled) {
          if (err.status === 404) {
            setTimelineNotVisible(true);
            setTimelineItems([]);
          } else {
            setTimelineError(err.message || 'Failed to load timeline.');
          }
        }
      } finally {
        if (!cancelled) {
          setTimelineLoading(false);
        }
      }
    }

    loadTimeline();
    return () => {
      cancelled = true;
    };
  }, [id, timelineRefreshKey]);

  useEffect(() => {
    setLoading(true);
    setActionError('');
    setActionSuccess('');
    setShowRejectForm(false);
    setRejectReason('');
    setRejectValidationError('');
    setReceiveQtyByLine({});
    setReceiveError('');
    setReceiveSuccess('');
    setNewNeededBy('');
    setExtendError('');
    setExtendSuccess('');
    setSelectedApproverId('');
    setAssignError('');
    setAssignSuccess('');
    setTimelineOpen(false);
    setCommentsOpen(false);
    loadRequisition();
  }, [loadRequisition]);

  useEffect(() => {
    if (user?.role !== 'approver') return;
    let cancelled = false;

    async function loadApprovers() {
      try {
        const list = await api.get('/users?role=approver');
        if (!cancelled) {
          setApprovers(Array.isArray(list) ? list : []);
        }
      } catch (err) {
        if (!cancelled) {
          setAssignError(err.message || 'Failed to load approvers list.');
        }
      }
    }

    loadApprovers();
    return () => {
      cancelled = true;
    };
  }, [user?.role]);

  const actionBusy = Boolean(activeAction);

  const handleArchiveToggle = async () => {
    if (!requisition || actionBusy) return;
    const isArchived = Boolean(requisition.archived_at);
    const actionLabel = isArchived ? 'restore' : 'archive';

    const confirmed = window.confirm(
      `Are you sure you want to ${actionLabel} requisition #${requisition.id}?`
    );
    if (!confirmed) return;

    setActionError('');
    setActionSuccess('');
    try {
      setActiveAction('archive');
      const updated = await api.post(`/requisitions/${requisition.id}/${actionLabel}`);
      setRequisition(updated);
      setTimelineRefreshKey((k) => k + 1);
      refreshAlertCount();
      setShowRejectForm(false);
      setActionSuccess(
        isArchived ? 'Requisition restored.' : 'Requisition archived.'
      );
    } catch (err) {
      setActionError(err.message || `Failed to ${actionLabel} requisition.`);
    } finally {
      setActiveAction('');
    }
  };

  const handleLifecycleAction = async (action, endpoint, successMsg) => {
    if (!requisition || actionBusy) return;

    setActionError('');
    setActionSuccess('');
    try {
      setActiveAction(action);
      const updated = await api.post(`/requisitions/${requisition.id}/${endpoint}`);
      setRequisition(updated);
      setTimelineRefreshKey((k) => k + 1);
      refreshAlertCount();
      setShowRejectForm(false);
      setActionSuccess(successMsg);
    } catch (err) {
      setActionError(err.message || `Failed to ${action} requisition.`);
    } finally {
      setActiveAction('');
    }
  };

  const handleOpenReject = () => {
    setActionError('');
    setActionSuccess('');
    setRejectValidationError('');
    setShowRejectForm(true);
  };

  const handleCancelReject = () => {
    setShowRejectForm(false);
    setRejectReason('');
    setRejectValidationError('');
  };

  const handleConfirmReject = async (e) => {
    e.preventDefault();
    if (!requisition || actionBusy) return;

    const trimmed = rejectReason.trim();
    if (!trimmed) {
      setRejectValidationError('Rejection reason is required.');
      return;
    }

    setRejectValidationError('');
    setActionError('');
    setActionSuccess('');
    try {
      setActiveAction('reject');
      const updated = await api.post(`/requisitions/${requisition.id}/reject`, {
        reason: trimmed,
      });
      setRequisition(updated);
      setTimelineRefreshKey((k) => k + 1);
      setShowRejectForm(false);
      setRejectReason('');
      setActionSuccess('Requisition rejected and returned to Draft.');
    } catch (err) {
      setActionError(err.message || 'Failed to reject requisition.');
    } finally {
      setActiveAction('');
    }
  };

  const handleAssignApprover = async (e) => {
    e.preventDefault();
    if (!requisition || !selectedApproverId || assignBusy) return;

    setAssignError('');
    setAssignSuccess('');
    try {
      setAssignBusy(true);
      const updated = await api.put(
        `/requisitions/${requisition.id}/approvers/${selectedApproverId}`
      );
      setRequisition(updated);
      setTimelineRefreshKey((k) => k + 1);
      const added = approvers.find((a) => String(a.id) === String(selectedApproverId));
      setSelectedApproverId('');
      setAssignSuccess(
        added ? `Assigned ${added.email} to this requisition.` : 'Approver assigned.'
      );
    } catch (err) {
      setAssignError(err.message || 'Failed to assign approver.');
    } finally {
      setAssignBusy(false);
    }
  };

  const handleRemoveApprover = async (approver) => {
    if (!requisition || assignBusy) return;

    setAssignError('');
    setAssignSuccess('');
    try {
      setAssignBusy(true);
      const updated = await api.delete(
        `/requisitions/${requisition.id}/approvers/${approver.id}`
      );
      setRequisition(updated);
      setTimelineRefreshKey((k) => k + 1);
      setAssignSuccess(`Removed ${approver.email} from this requisition.`);
    } catch (err) {
      setAssignError(err.message || 'Failed to remove approver.');
    } finally {
      setAssignBusy(false);
    }
  };

  const handleReceiveLine = async (line) => {
    if (!requisition || receivingLineId !== null || actionBusy) return;

    const raw = (receiveQtyByLine[line.id] ?? '').trim();
    const remaining = line.ordered_qty - line.received_qty;
    if (!/^\d+$/.test(raw)) {
      setReceiveError('Receive quantity must be a positive whole number.');
      return;
    }
    const qty = Number(raw);
    if (qty < 1) {
      setReceiveError('Receive quantity must be at least 1.');
      return;
    }
    if (qty > remaining) {
      setReceiveError(`Cannot receive ${qty}; only ${remaining} remaining on this line.`);
      return;
    }

    setReceiveError('');
    setReceiveSuccess('');
    try {
      setReceivingLineId(line.id);
      const updated = await api.post(
        `/requisitions/${requisition.id}/lines/${line.id}/receipts`,
        { quantity: qty }
      );
      setRequisition(updated);
      setTimelineRefreshKey((k) => k + 1);
      refreshAlertCount();
      setReceiveQtyByLine((prev) => ({ ...prev, [line.id]: '' }));
      setReceiveSuccess(
        updated.status === 'received'
          ? `Received ${qty} of "${line.description}". All lines complete — requisition is now Received.`
          : `Received ${qty} of "${line.description}".`
      );
    } catch (err) {
      setReceiveError(err.message || 'Failed to record receipt.');
    } finally {
      setReceivingLineId(null);
    }
  };

  const handleExtendNeededBy = async (e) => {
    e.preventDefault();
    if (!requisition || extendBusy || actionBusy) return;

    if (!newNeededBy) {
      setExtendError('Please select a new needed-by date.');
      return;
    }
    if (newNeededBy <= requisition.needed_by) {
      setExtendError(
        `New needed-by date must be later than ${requisition.needed_by}.`
      );
      return;
    }

    setExtendError('');
    setExtendSuccess('');
    try {
      setExtendBusy(true);
      const updated = await api.patch(`/requisitions/${requisition.id}/needed-by`, {
        needed_by: newNeededBy,
      });
      setRequisition(updated);
      setTimelineRefreshKey((k) => k + 1);
      refreshAlertCount();
      setNewNeededBy('');
      setExtendSuccess(`Needed-by date extended to ${updated.needed_by}.`);
    } catch (err) {
      setExtendError(err.message || 'Failed to extend needed-by date.');
    } finally {
      setExtendBusy(false);
    }
  };

  const handlePostComment = async (trimmedBody) => {
    const created = await api.post(`/requisitions/${requisition.id}/comments`, {
      body: trimmedBody,
    });
    setTimelineItems((prev) =>
      prev.some((item) => item.id === created.id) ? prev : [...prev, created]
    );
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

  const isOwner = Boolean(user && requisition.owner_id === user.id);
  const isRequester = user?.role === 'requester';
  const isApprover = user?.role === 'approver';
  const isArchived = Boolean(requisition.archived_at);

  const showEdit = isOwner && requisition.status === 'draft';
  const showSubmit = isRequester && isOwner && requisition.status === 'draft' && !isArchived;
  const showApproveReject = isApprover && requisition.status === 'submitted' && !isArchived;
  const showMarkOrdered = isApprover && requisition.status === 'approved' && !isArchived;
  const showOrderedControls = isApprover && requisition.status === 'ordered' && !isArchived;
  const showArchiveToggle = isApprover && (requisition.status !== 'draft' || isOwner);
  const canManageAssignments = isApprover && !isArchived && (requisition.status !== 'draft' || isOwner);

  const assignedApprovers = requisition.assigned_approvers || [];
  const assignedIds = new Set(assignedApprovers.map((a) => a.id));
  const availableApprovers = approvers.filter((a) => !assignedIds.has(a.id));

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
            {requisition.is_overdue === true && (
              <span className="overdue-badge" role="status">
                Overdue
              </span>
            )}
          </div>
          <p className="page-subtitle">Requisition #{requisition.id}</p>
        </div>

        <div className="detail-actions">
          {showEdit && (
            <Link
              to={`/requisitions/${requisition.id}/edit`}
              className="btn btn-secondary"
            >
              Edit
            </Link>
          )}
          {showSubmit && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={actionBusy}
              onClick={() =>
                handleLifecycleAction(
                  'submit',
                  'submit',
                  'Requisition submitted for approval.'
                )
              }
            >
              {activeAction === 'submit' ? 'Submitting...' : 'Submit'}
            </button>
          )}
          {showApproveReject && (
            <>
              <button
                type="button"
                className="btn btn-primary"
                disabled={actionBusy}
                onClick={() =>
                  handleLifecycleAction(
                    'approve',
                    'approve',
                    'Requisition approved.'
                  )
                }
              >
                {activeAction === 'approve' ? 'Approving...' : 'Approve'}
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={actionBusy}
                onClick={handleOpenReject}
              >
                Reject
              </button>
            </>
          )}
          {showMarkOrdered && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={actionBusy}
              onClick={() =>
                handleLifecycleAction(
                  'order',
                  'order',
                  'Requisition marked as Ordered.'
                )
              }
            >
              {activeAction === 'order' ? 'Marking ordered...' : 'Mark ordered'}
            </button>
          )}
          {showArchiveToggle && (
            <button
              type="button"
              className="btn btn-secondary"
              disabled={actionBusy}
              onClick={handleArchiveToggle}
            >
              {activeAction === 'archive'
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

      {actionSuccess && (
        <div className="alert alert-success" role="status">
          <span className="alert-icon">✓</span>
          <span className="alert-message">{actionSuccess}</span>
        </div>
      )}

      {actionError && (
        <div className="alert alert-error" role="alert">
          <span className="alert-icon">⚠️</span>
          <span className="alert-message">{actionError}</span>
        </div>
      )}

      {showApproveReject && showRejectForm && (
        <section className="detail-card reject-card" aria-label="Reject requisition">
          <h2>Reject Requisition</h2>
          <p className="reject-hint">
            Provide a reason for rejecting this requisition. It will return to
            Draft status so the requester can update and resubmit it.
          </p>
          <form onSubmit={handleConfirmReject} className="reject-form">
            <label htmlFor="reject-reason-input" className="assign-label">
              Rejection reason
            </label>
            <textarea
              id="reject-reason-input"
              className="reject-textarea"
              rows={3}
              value={rejectReason}
              disabled={actionBusy}
              placeholder="Explain why this requisition is being rejected..."
              onChange={(e) => {
                setRejectReason(e.target.value);
                if (rejectValidationError) setRejectValidationError('');
              }}
            />
            {rejectValidationError && (
              <p className="field-error" role="alert">
                {rejectValidationError}
              </p>
            )}
            <div className="reject-actions">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={actionBusy}
                onClick={handleCancelReject}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="btn btn-danger"
                disabled={actionBusy || !rejectReason.trim()}
              >
                {activeAction === 'reject' ? 'Rejecting...' : 'Confirm reject'}
              </button>
            </div>
          </form>
        </section>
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

        {showOrderedControls && (
          <form className="extend-form" onSubmit={handleExtendNeededBy}>
            <div className="extend-header">
              <label htmlFor="extend-needed-by-input" className="assign-label">
                Extend needed-by date (current: {requisition.needed_by})
              </label>
            </div>
            {extendError && (
              <div className="alert alert-error" role="alert">
                <span className="alert-icon">⚠️</span>
                <span className="alert-message">{extendError}</span>
              </div>
            )}
            {extendSuccess && (
              <div className="alert alert-success" role="status">
                <span className="alert-icon">✓</span>
                <span className="alert-message">{extendSuccess}</span>
              </div>
            )}
            <div className="assign-controls">
              <input
                id="extend-needed-by-input"
                type="date"
                className="date-input"
                value={newNeededBy}
                disabled={extendBusy || actionBusy}
                onChange={(e) => {
                  setNewNeededBy(e.target.value);
                  if (extendError) setExtendError('');
                }}
              />
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={extendBusy || actionBusy || !newNeededBy}
              >
                {extendBusy ? 'Extending...' : 'Extend date'}
              </button>
            </div>
          </form>
        )}
      </section>

      <section className="detail-card">
        <div className="lines-header">
          <h2>Assigned Approvers</h2>
          <span className="lines-total-note">
            {assignedApprovers.length === 0
              ? 'Open to any approver'
              : `${assignedApprovers.length} assigned`}
          </span>
        </div>

        {assignError && (
          <div className="alert alert-error" role="alert">
            <span className="alert-icon">⚠️</span>
            <span className="alert-message">{assignError}</span>
          </div>
        )}

        {assignSuccess && (
          <div className="alert alert-success" role="status">
            <span className="alert-icon">✓</span>
            <span className="alert-message">{assignSuccess}</span>
          </div>
        )}

        {assignedApprovers.length === 0 ? (
          <p className="lines-empty">
            No specific approvers assigned. Any approver may review this requisition.
          </p>
        ) : (
          <ul className="approvers-list">
            {assignedApprovers.map((approver) => (
              <li key={approver.id} className="approver-chip">
                <span className="approver-email">{approver.email}</span>
                {canManageAssignments && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={assignBusy}
                    onClick={() => handleRemoveApprover(approver)}
                  >
                    Remove
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        {canManageAssignments && (
          <form className="assign-form" onSubmit={handleAssignApprover}>
            <label htmlFor="approver-select" className="assign-label">
              Assign approver
            </label>
            <div className="assign-controls">
              <select
                id="approver-select"
                className="assign-select"
                value={selectedApproverId}
                disabled={assignBusy || availableApprovers.length === 0}
                onChange={(e) => setSelectedApproverId(e.target.value)}
              >
                <option value="">
                  {availableApprovers.length === 0
                    ? 'All approvers are already assigned'
                    : 'Select an approver...'}
                </option>
                {availableApprovers.map((approver) => (
                  <option key={approver.id} value={approver.id}>
                    {approver.email} (limit ${approver.approval_limit})
                  </option>
                ))}
              </select>
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={assignBusy || !selectedApproverId}
              >
                {assignBusy ? 'Saving...' : 'Assign'}
              </button>
            </div>
          </form>
        )}
      </section>

      <section className="detail-card">
        <div className="lines-header">
          <h2>Line Items</h2>
          <span className="lines-total-note">
            Server total: <strong>${requisition.total}</strong>
          </span>
        </div>

        {receiveError && (
          <div className="alert alert-error" role="alert">
            <span className="alert-icon">⚠️</span>
            <span className="alert-message">{receiveError}</span>
          </div>
        )}

        {receiveSuccess && (
          <div className="alert alert-success" role="status">
            <span className="alert-icon">✓</span>
            <span className="alert-message">{receiveSuccess}</span>
          </div>
        )}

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
                  <th className="num-col">Remaining</th>
                  {showOrderedControls && <th className="actions-col">Receive</th>}
                </tr>
              </thead>
              <tbody>
                {requisition.line_items.map((line) => {
                  const remaining = line.ordered_qty - line.received_qty;
                  const isReceivingThis = receivingLineId === line.id;
                  return (
                    <tr key={line.id}>
                      <td>{line.description}</td>
                      <td className="num-col">{line.ordered_qty}</td>
                      <td className="num-col money-cell">${line.unit_price}</td>
                      <td className="num-col">{line.received_qty}</td>
                      <td className="num-col">{remaining}</td>
                      {showOrderedControls && (
                        <td className="actions-col">
                          {remaining === 0 ? (
                            <span className="fully-received-note">Fully received</span>
                          ) : (
                            <div className="receive-controls">
                              <input
                                type="number"
                                min="1"
                                max={remaining}
                                step="1"
                                aria-label={`Receive quantity for ${line.description}`}
                                className="inline-input inline-input-sm"
                                placeholder="Qty"
                                value={receiveQtyByLine[line.id] ?? ''}
                                disabled={receivingLineId !== null || actionBusy}
                                onChange={(e) => {
                                  const val = e.target.value;
                                  setReceiveQtyByLine((prev) => ({
                                    ...prev,
                                    [line.id]: val,
                                  }));
                                  if (receiveError) setReceiveError('');
                                }}
                              />
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                disabled={receivingLineId !== null || actionBusy}
                                onClick={() => handleReceiveLine(line)}
                              >
                                {isReceivingThis ? 'Saving...' : 'Receive'}
                              </button>
                            </div>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <RequisitionTimeline
        items={timelineItems}
        lineItems={requisition.line_items}
        loading={timelineLoading}
        error={timelineError}
        notVisible={timelineNotVisible}
        isOpen={timelineOpen}
        onToggle={() => setTimelineOpen((open) => !open)}
      />

      <RequisitionComments
        items={timelineItems}
        loading={timelineLoading}
        error={timelineError}
        notVisible={timelineNotVisible}
        isArchived={isArchived}
        isOpen={commentsOpen}
        onToggle={() => setCommentsOpen((open) => !open)}
        onPostComment={handlePostComment}
      />
    </main>
  );
}
