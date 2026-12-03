import React, { useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import notify from '../notifications/notify';

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function NewRequestModal({
  isOpen,
  onClose,
  onCreated,
  departments = [],
  openerRef,
}) {
  const [title, setTitle] = useState('');
  const [vendorName, setVendorName] = useState('');
  const [department, setDepartment] = useState('');
  const [neededBy, setNeededBy] = useState('');
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const dialogRef = useRef(null);
  const titleInputRef = useRef(null);
  const wasOpenRef = useRef(false);

  // Body scroll lock, initial focus, Escape handler, focus trap, and focus restore
  useEffect(() => {
    if (isOpen) {
      wasOpenRef.current = true;
      const prevOverflow = document.body.style.overflow;
      document.body.style.overflow = 'hidden';

      requestAnimationFrame(() => {
        titleInputRef.current?.focus();
      });

      const handleKeyDown = (e) => {
        if (e.key === 'Escape') {
          if (!submitting) {
            e.preventDefault();
            onClose();
          }
          return;
        }

        if (e.key !== 'Tab' || !dialogRef.current) return;
        const focusables = Array.from(
          dialogRef.current.querySelectorAll(FOCUSABLE_SELECTOR)
        );
        if (focusables.length === 0) return;

        const first = focusables[0];
        const last = focusables[focusables.length - 1];

        if (e.shiftKey) {
          if (
            document.activeElement === first ||
            !dialogRef.current.contains(document.activeElement)
          ) {
            e.preventDefault();
            last.focus();
          }
        } else if (
          document.activeElement === last ||
          !dialogRef.current.contains(document.activeElement)
        ) {
          e.preventDefault();
          first.focus();
        }
      };

      window.addEventListener('keydown', handleKeyDown);
      return () => {
        document.body.style.overflow = prevOverflow;
        window.removeEventListener('keydown', handleKeyDown);
      };
    } else if (wasOpenRef.current) {
      wasOpenRef.current = false;
      openerRef?.current?.focus();
    }
    return undefined;
  }, [isOpen, submitting, onClose, openerRef]);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;

    const trimmedTitle = title.trim();
    const trimmedVendor = vendorName.trim();
    const trimmedDepartment = department.trim();
    const nextErrors = {};

    if (!trimmedTitle) nextErrors.title = 'Title is required.';
    if (!trimmedVendor) nextErrors.vendor_name = 'Vendor name is required.';
    if (!trimmedDepartment) nextErrors.department = 'Department is required.';
    if (!neededBy) nextErrors.needed_by = 'Needed-by date is required.';

    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      return;
    }

    setErrors({});
    try {
      setSubmitting(true);
      const created = await api.post('/requisitions', {
        title: trimmedTitle,
        vendor_name: trimmedVendor,
        department: trimmedDepartment,
        needed_by: neededBy,
      });

      setTitle('');
      setVendorName('');
      setDepartment('');
      setNeededBy('');
      setErrors({});
      notify.success(`Draft requisition #${created.id} created.`);
      onCreated(created);
      onClose();
    } catch (err) {
      notify.error(err.message || 'Failed to create draft requisition.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget && !submitting) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="modal-card new-request-dialog surface-enter"
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-request-title"
      >
        <header className="new-request-header">
          <div>
            <h2 id="new-request-title" className="new-request-title">
              New Purchase Request
            </h2>
            <p className="new-request-subtitle">
              Create a draft requisition. You can add line items before submitting.
            </p>
          </div>
          <button
            type="button"
            className="new-request-close"
            aria-label="Close modal"
            disabled={submitting}
            onClick={onClose}
          >
            <span className="material-symbols-outlined" aria-hidden="true">
              close
            </span>
          </button>
        </header>

        <form onSubmit={handleSubmit} className="new-request-form" noValidate>
          <div className="new-request-field">
            <label htmlFor="modal-req-title" className="new-request-label">
              Item or requisition title
            </label>
            <input
              ref={titleInputRef}
              id="modal-req-title"
              type="text"
              className="field-input new-request-input"
              placeholder="e.g. Lab calibration bench supplies"
              value={title}
              disabled={submitting}
              aria-invalid={Boolean(errors.title)}
              aria-describedby={errors.title ? 'modal-req-title-err' : undefined}
              onChange={(e) => {
                setTitle(e.target.value);
                if (errors.title) setErrors((prev) => ({ ...prev, title: '' }));
              }}
            />
            {errors.title && (
              <p id="modal-req-title-err" className="field-error" role="alert">
                {errors.title}
              </p>
            )}
          </div>

          <div className="new-request-grid">
            <div className="new-request-field">
              <label htmlFor="modal-req-vendor" className="new-request-label">
                Vendor
              </label>
              <input
                id="modal-req-vendor"
                type="text"
                className="field-input new-request-input"
                placeholder="e.g. Precision Instruments"
                value={vendorName}
                disabled={submitting}
                aria-invalid={Boolean(errors.vendor_name)}
                aria-describedby={errors.vendor_name ? 'modal-req-vendor-err' : undefined}
                onChange={(e) => {
                  setVendorName(e.target.value);
                  if (errors.vendor_name) {
                    setErrors((prev) => ({ ...prev, vendor_name: '' }));
                  }
                }}
              />
              {errors.vendor_name && (
                <p id="modal-req-vendor-err" className="field-error" role="alert">
                  {errors.vendor_name}
                </p>
              )}
            </div>

            <div className="new-request-field">
              <label htmlFor="modal-req-department" className="new-request-label">
                Department
              </label>
              <input
                id="modal-req-department"
                type="text"
                list="dashboard-department-options"
                className="field-input new-request-input"
                placeholder="e.g. Operations"
                value={department}
                disabled={submitting}
                aria-invalid={Boolean(errors.department)}
                aria-describedby={
                  errors.department ? 'modal-req-department-err' : undefined
                }
                onChange={(e) => {
                  setDepartment(e.target.value);
                  if (errors.department) {
                    setErrors((prev) => ({ ...prev, department: '' }));
                  }
                }}
              />
              {departments.length > 0 && (
                <datalist id="dashboard-department-options">
                  {departments.map((dept) => (
                    <option key={dept} value={dept} />
                  ))}
                </datalist>
              )}
              {errors.department && (
                <p id="modal-req-department-err" className="field-error" role="alert">
                  {errors.department}
                </p>
              )}
            </div>
          </div>

          <div className="new-request-field">
            <label htmlFor="modal-req-needed-by" className="new-request-label">
              Needed by
            </label>
            <input
              id="modal-req-needed-by"
              type="date"
              className="field-input new-request-input"
              value={neededBy}
              disabled={submitting}
              aria-invalid={Boolean(errors.needed_by)}
              aria-describedby={errors.needed_by ? 'modal-req-date-err' : undefined}
              onChange={(e) => {
                setNeededBy(e.target.value);
                if (errors.needed_by) {
                  setErrors((prev) => ({ ...prev, needed_by: '' }));
                }
              }}
            />
            {errors.needed_by && (
              <p id="modal-req-date-err" className="field-error" role="alert">
                {errors.needed_by}
              </p>
            )}
          </div>

          <footer className="new-request-footer">
            <button
              type="button"
              className="btn btn-secondary"
              disabled={submitting}
              onClick={onClose}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting}
              aria-busy={submitting}
            >
              {submitting && <span className="btn-spinner" aria-hidden="true" />}
              <span>{submitting ? 'Creating...' : 'Create draft'}</span>
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}
