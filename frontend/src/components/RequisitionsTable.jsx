import React, { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';

export function RequisitionsTable({
  items,
  isApprover = false,
  selectedIds = [],
  onToggleRow,
  onToggleAll,
}) {
  const selectAllRef = useRef(null);
  const selectedSet = new Set(selectedIds);
  const visibleSubmittedIds = isApprover
    ? items.filter((req) => req.status === 'submitted').map((req) => req.id)
    : [];
  const selectedVisibleCount = visibleSubmittedIds.filter((id) =>
    selectedSet.has(id)
  ).length;
  const allVisibleSelected =
    visibleSubmittedIds.length > 0 &&
    selectedVisibleCount === visibleSubmittedIds.length;
  const someVisibleSelected =
    selectedVisibleCount > 0 && !allVisibleSelected;

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someVisibleSelected;
    }
  }, [someVisibleSelected]);

  return (
    <div className="table-card">
      <table className="req-table">
        <thead>
          <tr>
            {isApprover && (
              <th className="select-col">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  checked={allVisibleSelected}
                  disabled={visibleSubmittedIds.length === 0}
                  onChange={onToggleAll}
                  aria-label="Select all submitted requisitions on this page"
                />
              </th>
            )}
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
          {items.map((req) => (
            <tr key={req.id} className={req.archived_at ? 'row-archived' : ''}>
              {isApprover && (
                <td className="select-col">
                  {req.status === 'submitted' && (
                    <input
                      type="checkbox"
                      checked={selectedSet.has(req.id)}
                      onChange={() => onToggleRow(req.id)}
                      aria-label={`Select requisition #${req.id}`}
                    />
                  )}
                </td>
              )}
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
                <div className="status-cell">
                  <span className={`status-badge status-${req.status}`}>
                    {req.status}
                  </span>
                  {req.is_overdue && (
                    <span className="overdue-pill">Overdue</span>
                  )}
                </div>
              </td>
              <td className="num-col money-cell">${req.total}</td>
              <td className="font-mono">{req.needed_by}</td>
              <td>{req.owner_email}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
