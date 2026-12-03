import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import notify from '../notifications/notify';
import './RequisitionForm.css';

const POSITIVE_INT_RE = /^[1-9]\d*$/;
const MONEY_RE = /^\d+(\.\d{1,2})?$/;

function validateLineInputs(description, orderedQty, unitPrice) {
  if (!description.trim()) {
    return 'Line description is required.';
  }
  if (!POSITIVE_INT_RE.test(orderedQty.trim())) {
    return 'Ordered quantity must be a positive whole number.';
  }
  if (!MONEY_RE.test(unitPrice.trim())) {
    return 'Unit price must be a non-negative number with at most 2 decimal places.';
  }
  return '';
}

export function RequisitionEdit() {
  const { id } = useParams();
  const { user } = useAuth();

  const [requisition, setRequisition] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  // Header form fields
  const [title, setTitle] = useState('');
  const [vendorName, setVendorName] = useState('');
  const [department, setDepartment] = useState('');
  const [neededBy, setNeededBy] = useState('');
  const [headerError, setHeaderError] = useState('');
  const [savingHeader, setSavingHeader] = useState(false);

  // Add-line form fields
  const [newDesc, setNewDesc] = useState('');
  const [newQty, setNewQty] = useState('1');
  const [newPrice, setNewPrice] = useState('');
  const [lineError, setLineError] = useState('');
  const [lineBusy, setLineBusy] = useState(false);

  // Inline edit-line state
  const [editingLineId, setEditingLineId] = useState(null);
  const [editDesc, setEditDesc] = useState('');
  const [editQty, setEditQty] = useState('');
  const [editPrice, setEditPrice] = useState('');

  const syncHeaderFields = (req) => {
    setTitle(req.title);
    setVendorName(req.vendor_name);
    setDepartment(req.department);
    setNeededBy(req.needed_by);
  };

  const loadRequisition = useCallback(async () => {
    setLoadError('');
    try {
      const data = await api.get(`/requisitions/${id}`);
      setRequisition(data);
      syncHeaderFields(data);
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

  const handleSaveHeader = async (e) => {
    e.preventDefault();
    if (!requisition) return;

    setHeaderError('');

    const trimmedTitle = title.trim();
    const trimmedVendor = vendorName.trim();
    const trimmedDept = department.trim();

    if (!trimmedTitle) {
      setHeaderError('Title is required.');
      return;
    }
    if (!trimmedVendor) {
      setHeaderError('Vendor name is required.');
      return;
    }
    if (!trimmedDept) {
      setHeaderError('Department is required.');
      return;
    }
    if (!neededBy) {
      setHeaderError('Needed-by date is required.');
      return;
    }

    // Send only fields that actually changed
    const patch = {};
    if (trimmedTitle !== requisition.title) patch.title = trimmedTitle;
    if (trimmedVendor !== requisition.vendor_name) patch.vendor_name = trimmedVendor;
    if (trimmedDept !== requisition.department) patch.department = trimmedDept;
    if (neededBy !== requisition.needed_by) patch.needed_by = neededBy;

    if (Object.keys(patch).length === 0) {
      notify.info('No changes to save.');
      return;
    }

    try {
      setSavingHeader(true);
      const updated = await api.patch(`/requisitions/${id}`, patch);
      setRequisition(updated);
      syncHeaderFields(updated);
      notify.success('Requisition details saved.');
    } catch (err) {
      const msg = err.message || 'Failed to update requisition.';
      setHeaderError(msg);
      notify.error(msg);
    } finally {
      setSavingHeader(false);
    }
  };

  const handleAddLine = async (e) => {
    e.preventDefault();
    setLineError('');

    const validationError = validateLineInputs(newDesc, newQty, newPrice);
    if (validationError) {
      setLineError(validationError);
      return;
    }

    try {
      setLineBusy(true);
      await api.post(`/requisitions/${id}/lines`, {
        description: newDesc.trim(),
        ordered_qty: Number(newQty.trim()),
        unit_price: newPrice.trim(),
      });
      setNewDesc('');
      setNewQty('1');
      setNewPrice('');
      await loadRequisition();
      notify.success('Line item added.');
    } catch (err) {
      const msg = err.message || 'Failed to add line item.';
      setLineError(msg);
      notify.error(msg);
    } finally {
      setLineBusy(false);
    }
  };

  const startEditingLine = (line) => {
    setLineError('');
    setEditingLineId(line.id);
    setEditDesc(line.description);
    setEditQty(String(line.ordered_qty));
    setEditPrice(String(line.unit_price));
  };

  const cancelEditingLine = () => {
    setEditingLineId(null);
    setLineError('');
  };

  const handleSaveLine = async (line) => {
    setLineError('');

    const validationError = validateLineInputs(editDesc, editQty, editPrice);
    if (validationError) {
      setLineError(validationError);
      return;
    }

    const patch = {};
    const trimmedDesc = editDesc.trim();
    const qtyNum = Number(editQty.trim());
    const trimmedPrice = editPrice.trim();

    if (trimmedDesc !== line.description) patch.description = trimmedDesc;
    if (qtyNum !== line.ordered_qty) patch.ordered_qty = qtyNum;
    if (trimmedPrice !== line.unit_price) patch.unit_price = trimmedPrice;

    if (Object.keys(patch).length === 0) {
      setEditingLineId(null);
      return;
    }

    try {
      setLineBusy(true);
      await api.patch(`/requisitions/${id}/lines/${line.id}`, patch);
      setEditingLineId(null);
      await loadRequisition();
      notify.success('Line item updated.');
    } catch (err) {
      const msg = err.message || 'Failed to update line item.';
      setLineError(msg);
      notify.error(msg);
    } finally {
      setLineBusy(false);
    }
  };

  const handleRemoveLine = async (lineId) => {
    setLineError('');
    try {
      setLineBusy(true);
      await api.delete(`/requisitions/${id}/lines/${lineId}`);
      if (editingLineId === lineId) {
        setEditingLineId(null);
      }
      await loadRequisition();
      notify.success('Line item removed.');
    } catch (err) {
      const msg = err.message || 'Failed to remove line item.';
      setLineError(msg);
      notify.error(msg);
    } finally {
      setLineBusy(false);
    }
  };

  if (loading) {
    return (
      <main className="req-form-container">
        <div className="req-state-card">
          <div className="spinner"></div>
          <p>Loading requisition...</p>
        </div>
      </main>
    );
  }

  if (loadError) {
    return (
      <main className="req-form-container">
        <Link to="/requisitions" className="back-link">
          ← Back to requisitions
        </Link>
        <div className="alert alert-error" role="alert">
          <span className="material-symbols-outlined alert-icon" aria-hidden="true">
            error
          </span>
          <span className="alert-message">{loadError}</span>
        </div>
      </main>
    );
  }

  if (!requisition) return null;

  const isOwner = user && requisition.owner_id === user.id;
  const isDraft = requisition.status === 'draft';
  const canEdit = isOwner && isDraft && !requisition.archived_at;

  return (
    <main className="req-form-container">
      <div className="req-form-header">
        <div>
          <Link to="/requisitions" className="back-link">
            ← Back to requisitions
          </Link>
          <div className="title-status-row">
            <h1>Edit Requisition #{requisition.id}</h1>
            <span className={`status-badge status-${requisition.status}`}>
              {requisition.status}
            </span>
          </div>
        </div>

        <div className="server-total-box">
          <span className="server-total-label">Total</span>
          <span className="server-total-value">${requisition.total}</span>
        </div>
      </div>

      {!canEdit && (
        <div className="alert alert-error" role="alert">
          <span className="material-symbols-outlined alert-icon" aria-hidden="true">
            error
          </span>
          <span className="alert-message">
            Only the owner of an active draft requisition can edit it.
          </span>
        </div>
      )}

      {/* Header form */}
      <section className="form-card">
        <h2 className="section-title">Requisition Details</h2>

        {headerError && (
          <div className="alert alert-error" role="alert">
            <span className="material-symbols-outlined alert-icon" aria-hidden="true">
              error
            </span>
            <span className="alert-message">{headerError}</span>
          </div>
        )}

        <form onSubmit={handleSaveHeader} className="req-form" noValidate>
          <div className="form-grid">
            <div className="form-group form-group-full">
              <label htmlFor="edit-title">Title</label>
              <input
                id="edit-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                disabled={savingHeader || !canEdit}
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="edit-vendor">Vendor</label>
              <input
                id="edit-vendor"
                type="text"
                value={vendorName}
                onChange={(e) => setVendorName(e.target.value)}
                disabled={savingHeader || !canEdit}
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="edit-department">Department</label>
              <input
                id="edit-department"
                type="text"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                disabled={savingHeader || !canEdit}
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="edit-needed-by">Needed by</label>
              <input
                id="edit-needed-by"
                type="date"
                value={neededBy}
                onChange={(e) => setNeededBy(e.target.value)}
                disabled={savingHeader || !canEdit}
                required
              />
            </div>
          </div>

          <div className="form-actions">
            <Link to={`/requisitions/${requisition.id}`} className="btn btn-secondary">
              View detail
            </Link>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={savingHeader || !canEdit}
            >
              {savingHeader ? 'Saving...' : 'Save'}
            </button>
          </div>
        </form>
      </section>

      {/* Line items section */}
      <section className="form-card lines-card">
        <div className="lines-header">
          <h2 className="section-title">Line Items</h2>
          <span className="lines-total-note">
            Server total: <strong>${requisition.total}</strong>
          </span>
        </div>

        {lineError && (
          <div className="alert alert-error" role="alert">
            <span className="material-symbols-outlined alert-icon" aria-hidden="true">
              error
            </span>
            <span className="alert-message">{lineError}</span>
          </div>
        )}

        {requisition.line_items.length === 0 ? (
          <p className="lines-empty">No line items added yet.</p>
        ) : (
          <div className="lines-table-wrap">
            <table className="req-table">
              <thead>
                <tr>
                  <th>Description</th>
                  <th className="num-col">Ordered qty</th>
                  <th className="num-col">Unit price</th>
                  <th className="num-col">Received qty</th>
                  <th className="actions-col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {requisition.line_items.map((line) => {
                  const isEditing = editingLineId === line.id;
                  return (
                    <tr key={line.id}>
                      <td>
                        {isEditing ? (
                          <input
                            type="text"
                            className="inline-input"
                            value={editDesc}
                            onChange={(e) => setEditDesc(e.target.value)}
                            disabled={lineBusy}
                            aria-label="Line description"
                          />
                        ) : (
                          line.description
                        )}
                      </td>
                      <td className="num-col">
                        {isEditing ? (
                          <input
                            type="text"
                            inputMode="numeric"
                            className="inline-input inline-input-sm"
                            value={editQty}
                            onChange={(e) => setEditQty(e.target.value)}
                            disabled={lineBusy}
                            aria-label="Ordered quantity"
                          />
                        ) : (
                          line.ordered_qty
                        )}
                      </td>
                      <td className="num-col money-cell">
                        {isEditing ? (
                          <input
                            type="text"
                            inputMode="decimal"
                            className="inline-input inline-input-sm"
                            value={editPrice}
                            onChange={(e) => setEditPrice(e.target.value)}
                            disabled={lineBusy}
                            aria-label="Unit price"
                          />
                        ) : (
                          `$${line.unit_price}`
                        )}
                      </td>
                      <td className="num-col">{line.received_qty}</td>
                      <td className="actions-col">
                        {isEditing ? (
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              disabled={lineBusy}
                              onClick={() => handleSaveLine(line)}
                            >
                              Save
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              disabled={lineBusy}
                              onClick={cancelEditingLine}
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              disabled={lineBusy || !canEdit}
                              onClick={() => startEditingLine(line)}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              disabled={lineBusy || !canEdit}
                              onClick={() => handleRemoveLine(line.id)}
                            >
                              Remove
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {canEdit && (
          <form onSubmit={handleAddLine} className="add-line-form" noValidate>
            <h3 className="add-line-title">Add Line Item</h3>
            <div className="add-line-grid">
              <div className="form-group">
                <label htmlFor="new-line-desc">Description</label>
                <input
                  id="new-line-desc"
                  type="text"
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  disabled={lineBusy}
                  placeholder="e.g. 10mm Carbide Bit"
                />
              </div>

              <div className="form-group">
                <label htmlFor="new-line-qty">Ordered qty</label>
                <input
                  id="new-line-qty"
                  type="text"
                  inputMode="numeric"
                  value={newQty}
                  onChange={(e) => setNewQty(e.target.value)}
                  disabled={lineBusy}
                  placeholder="1"
                />
              </div>

              <div className="form-group">
                <label htmlFor="new-line-price">Unit price</label>
                <input
                  id="new-line-price"
                  type="text"
                  inputMode="decimal"
                  value={newPrice}
                  onChange={(e) => setNewPrice(e.target.value)}
                  disabled={lineBusy}
                  placeholder="19.99"
                />
              </div>

              <div className="add-line-submit">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={lineBusy}
                >
                  {lineBusy ? 'Adding...' : 'Add line'}
                </button>
              </div>
            </div>
          </form>
        )}
      </section>
    </main>
  );
}
