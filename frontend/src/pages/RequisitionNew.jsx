import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import notify from '../notifications/notify';
import './RequisitionForm.css';

export function RequisitionNew() {
  const navigate = useNavigate();
  const [title, setTitle] = useState('');
  const [vendorName, setVendorName] = useState('');
  const [department, setDepartment] = useState('');
  const [neededBy, setNeededBy] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    const trimmedTitle = title.trim();
    const trimmedVendor = vendorName.trim();
    const trimmedDept = department.trim();

    if (!trimmedTitle) {
      setError('Title is required.');
      return;
    }
    if (!trimmedVendor) {
      setError('Vendor name is required.');
      return;
    }
    if (!trimmedDept) {
      setError('Department is required.');
      return;
    }
    if (!neededBy) {
      setError('Needed-by date is required.');
      return;
    }

    try {
      setSubmitting(true);
      const created = await api.post('/requisitions', {
        title: trimmedTitle,
        vendor_name: trimmedVendor,
        department: trimmedDept,
        needed_by: neededBy,
      });
      notify.success(`Draft requisition #${created.id} created.`);
      navigate(`/requisitions/${created.id}/edit`, { replace: true });
    } catch (err) {
      const msg = err.message || 'Failed to create requisition draft.';
      setError(msg);
      notify.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="req-form-container">
      <div className="req-form-header">
        <div>
          <Link to="/requisitions" className="back-link">
            ← Back to requisitions
          </Link>
          <h1>New Requisition</h1>
          <p className="page-subtitle">
            Create a draft first, then add line items on the next screen.
          </p>
        </div>
      </div>

      <section className="form-card">
        {error && (
          <div className="alert alert-error" role="alert">
            <span className="material-symbols-outlined alert-icon" aria-hidden="true">
              error
            </span>
            <span className="alert-message">{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="req-form" noValidate>
          <div className="form-grid">
            <div className="form-group form-group-full">
              <label htmlFor="title">Title</label>
              <input
                id="title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                disabled={submitting}
                placeholder="e.g. Quarterly CNC replacement drill bits"
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="vendor_name">Vendor</label>
              <input
                id="vendor_name"
                type="text"
                value={vendorName}
                onChange={(e) => setVendorName(e.target.value)}
                disabled={submitting}
                placeholder="e.g. Acme Industrial Supply"
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="department">Department</label>
              <input
                id="department"
                type="text"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                disabled={submitting}
                placeholder="e.g. Tooling"
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="needed_by">Needed by</label>
              <input
                id="needed_by"
                type="date"
                value={neededBy}
                onChange={(e) => setNeededBy(e.target.value)}
                disabled={submitting}
                required
              />
            </div>
          </div>

          <div className="form-actions">
            <Link to="/requisitions" className="btn btn-secondary">
              Cancel
            </Link>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting}
            >
              {submitting ? 'Creating draft...' : 'Create draft'}
            </button>
          </div>
        </form>
      </section>
    </main>
  );
}
