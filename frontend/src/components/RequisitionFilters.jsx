import React from 'react';

const STATUS_OPTIONS = [
  { value: '', label: 'All statuses' },
  { value: 'draft', label: 'Draft' },
  { value: 'submitted', label: 'Submitted' },
  { value: 'approved', label: 'Approved' },
  { value: 'ordered', label: 'Ordered' },
  { value: 'received', label: 'Received' },
];

const SORT_OPTIONS = [
  { value: 'created_at', label: 'Newest' },
  { value: 'needed_by', label: 'Needed-by' },
  { value: 'total', label: 'Total' },
  { value: 'status', label: 'Status' },
];

export function RequisitionFilters({
  searchValue,
  onSearchChange,
  onSearchSubmit,
  statusValue,
  statusLocked,
  onStatusChange,
  departmentValue,
  onDepartmentChange,
  onDepartmentSubmit,
  isApprover,
  ownerValue,
  owners,
  onOwnerChange,
  overdueOnly,
  onOverdueChange,
  sortValue,
  orderValue,
  onSortChange,
  onToggleOrder,
  onClearFilters,
}) {
  const handleEnterCommit = (commitFn) => (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      commitFn();
    }
  };

  return (
    <section className="filters-card" aria-label="Filter and sort requisitions">
      <div className="filters-grid">
        <div className="filter-field filter-search">
          <label htmlFor="req-search">Search</label>
          <input
            id="req-search"
            type="search"
            className="filter-input"
            placeholder="Search title or vendor..."
            value={searchValue}
            onChange={(e) => onSearchChange(e.target.value)}
            onKeyDown={handleEnterCommit(onSearchSubmit)}
          />
        </div>

        <div className="filter-field">
          <label htmlFor="req-status">Status</label>
          <select
            id="req-status"
            className="filter-input"
            value={statusLocked ? 'submitted' : statusValue}
            disabled={statusLocked}
            title={
              statusLocked
                ? 'Status is fixed to Submitted in this queue'
                : 'Filter by status'
            }
            onChange={(e) => onStatusChange(e.target.value)}
          >
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value || 'all'} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="filter-field">
          <label htmlFor="req-department">Department</label>
          <input
            id="req-department"
            type="text"
            className="filter-input"
            placeholder="Exact department"
            value={departmentValue}
            onChange={(e) => onDepartmentChange(e.target.value)}
            onKeyDown={handleEnterCommit(onDepartmentSubmit)}
          />
        </div>

        {isApprover && (
          <div className="filter-field">
            <label htmlFor="req-owner">Owner</label>
            <select
              id="req-owner"
              className="filter-input"
              value={ownerValue}
              onChange={(e) => onOwnerChange(e.target.value)}
            >
              <option value="">All owners</option>
              {owners.map((owner) => (
                <option key={owner.id} value={String(owner.id)}>
                  {owner.email}
                </option>
              ))}
            </select>
          </div>
        )}

        <div className="filter-field filter-sort">
          <label htmlFor="req-sort">Sort by</label>
          <div className="sort-group">
            <select
              id="req-sort"
              className="filter-input"
              value={sortValue}
              onChange={(e) => onSortChange(e.target.value)}
            >
              {SORT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-secondary btn-sm order-toggle-btn"
              onClick={onToggleOrder}
              aria-label={`Sort order: ${orderValue === 'asc' ? 'Ascending' : 'Descending'}`}
              title={`Currently ${orderValue === 'asc' ? 'Ascending' : 'Descending'} — click to toggle`}
            >
              {orderValue === 'asc' ? '↑ Asc' : '↓ Desc'}
            </button>
          </div>
        </div>
      </div>

      <div className="filters-footer">
        <label className="checkbox-label">
          <input
            type="checkbox"
            checked={overdueOnly}
            onChange={(e) => onOverdueChange(e.target.checked)}
          />
          <span>Overdue only</span>
        </label>

        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={onClearFilters}
        >
          Clear filters
        </button>
      </div>
    </section>
  );
}
