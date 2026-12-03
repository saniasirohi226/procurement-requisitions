import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { BulkApproveResults } from '../components/BulkApproveResults';
import { RequisitionFilters } from '../components/RequisitionFilters';
import { RequisitionsTable } from '../components/RequisitionsTable';
import { useDebouncedSearchParam } from '../hooks/useDebouncedSearchParam';
import notify from '../notifications/notify';
import './RequisitionsList.css';

const DEFAULT_PAGE_SIZE = 20;
const DEFAULT_SORT = 'created_at';
const DEFAULT_ORDER = 'desc';
const MAX_BULK_SELECTION = 50;

function parseCsvFilename(contentDisposition) {
  if (!contentDisposition) {
    return 'open-commitments.csv';
  }
  const quotedMatch = contentDisposition.match(/filename="([^"]+)"/i);
  if (quotedMatch?.[1]) {
    const cleaned = quotedMatch[1].trim();
    return cleaned || 'open-commitments.csv';
  }
  const unquotedMatch = contentDisposition.match(/filename=([^;\s]+)/i);
  if (unquotedMatch?.[1]) {
    const cleaned = unquotedMatch[1].trim();
    return cleaned || 'open-commitments.csv';
  }
  return 'open-commitments.csv';
}

export function RequisitionsList() {
  const { user } = useAuth();
  const isApprover = user?.role === 'approver';
  const [searchParams, setSearchParams] = useSearchParams();
  const searchParamsKey = searchParams.toString();
  const [resetVersion, setResetVersion] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);

  const rawPage = Number.parseInt(searchParams.get('page') || '1', 10);
  const page = Number.isNaN(rawPage) || rawPage < 1 ? 1 : rawPage;
  const includeArchived = searchParams.get('include_archived') === 'true';
  const urlQ = (searchParams.get('q') || '').trim();
  const urlStatus = searchParams.get('status') || '';
  const urlDepartment = (searchParams.get('department') || '').trim();
  const urlOwnerId = searchParams.get('owner_id') || '';
  const overdueOnly = searchParams.get('overdue') === 'true';
  const sortParam = searchParams.get('sort') || DEFAULT_SORT;
  const orderParam = searchParams.get('order') || DEFAULT_ORDER;

  let queueMode = 'all';
  if (isApprover) {
    if (searchParams.get('assigned_to_me') === 'true') {
      queueMode = 'assigned';
    } else if (searchParams.get('queue') === 'submitted') {
      queueMode = 'submitted';
    }
  }
  const statusLocked = queueMode !== 'all';

  const [searchInput, setSearchInput, commitSearchNow] = useDebouncedSearchParam(
    'q',
    searchParams,
    setSearchParams,
    resetVersion
  );
  const [departmentInput, setDepartmentInput, commitDepartmentNow] =
    useDebouncedSearchParam(
      'department',
      searchParams,
      setSearchParams,
      resetVersion
    );

  const [owners, setOwners] = useState([]);
  const [ownersError, setOwnersError] = useState('');
  const [data, setData] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: DEFAULT_PAGE_SIZE,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [selectedIds, setSelectedIds] = useState([]);
  const [selectionWarning, setSelectionWarning] = useState('');
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [bulkApproving, setBulkApproving] = useState(false);
  const [bulkResult, setBulkResult] = useState(null);
  const [exporting, setExporting] = useState(false);

  // Clear selection whenever page, filters, sort, search, or queue tab change
  useEffect(() => {
    setSelectedIds([]);
    setSelectionWarning('');
    setConfirmOpen(false);
  }, [searchParamsKey, isApprover]);

  useEffect(() => {
    if (!isApprover) {
      setOwners([]);
      setOwnersError('');
      return undefined;
    }

    let cancelled = false;
    async function loadRequesters() {
      setOwnersError('');
      try {
        const usersList = await api.get('/users?role=requester');
        if (!cancelled) {
          setOwners(Array.isArray(usersList) ? usersList : []);
        }
      } catch (err) {
        if (!cancelled) {
          setOwnersError(err.message || 'Failed to load requesters.');
        }
      }
    }

    loadRequesters();
    return () => {
      cancelled = true;
    };
  }, [isApprover]);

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
        if (urlQ) {
          params.set('q', urlQ);
        }
        if (isApprover && queueMode === 'assigned') {
          params.set('status', 'submitted');
          params.set('assigned_to_me', 'true');
        } else if (isApprover && queueMode === 'submitted') {
          params.set('status', 'submitted');
        } else if (urlStatus) {
          params.set('status', urlStatus);
        }
        if (urlDepartment) {
          params.set('department', urlDepartment);
        }
        if (isApprover && urlOwnerId) {
          params.set('owner_id', urlOwnerId);
        }
        if (overdueOnly) {
          params.set('overdue', 'true');
        }
        if (searchParams.has('sort') || sortParam !== DEFAULT_SORT) {
          params.set('sort', sortParam);
        }
        if (searchParams.has('order') || orderParam !== DEFAULT_ORDER) {
          params.set('order', orderParam);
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
  }, [
    page,
    includeArchived,
    isApprover,
    queueMode,
    urlQ,
    urlStatus,
    urlDepartment,
    urlOwnerId,
    overdueOnly,
    sortParam,
    orderParam,
    searchParams,
    reloadKey,
  ]);

  const pageSize = data.page_size || DEFAULT_PAGE_SIZE;
  const totalPages = Math.max(1, Math.ceil(data.total / pageSize));

  const updateFilterParams = (mutator) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      mutator(next);
      next.delete('page');
      return next;
    });
  };

  const handleToggleArchived = (e) => {
    const checked = e.target.checked;
    updateFilterParams((next) => {
      if (checked) {
        next.set('include_archived', 'true');
      } else {
        next.delete('include_archived');
      }
    });
  };

  const handleQueueChange = (mode) => {
    updateFilterParams((next) => {
      if (mode === 'assigned') {
        next.set('assigned_to_me', 'true');
        next.delete('queue');
        next.delete('status');
      } else if (mode === 'submitted') {
        next.set('queue', 'submitted');
        next.delete('assigned_to_me');
        next.delete('status');
      } else {
        next.delete('queue');
        next.delete('assigned_to_me');
      }
    });
  };

  const handleStatusChange = (nextStatus) => {
    if (statusLocked) {
      return;
    }
    updateFilterParams((next) => {
      if (nextStatus) {
        next.set('status', nextStatus);
      } else {
        next.delete('status');
      }
    });
  };

  const handleOwnerChange = (nextOwnerId) => {
    updateFilterParams((next) => {
      if (nextOwnerId) {
        next.set('owner_id', nextOwnerId);
      } else {
        next.delete('owner_id');
      }
    });
  };

  const handleOverdueChange = (checked) => {
    updateFilterParams((next) => {
      if (checked) {
        next.set('overdue', 'true');
      } else {
        next.delete('overdue');
      }
    });
  };

  const handleSortChange = (nextSort) => {
    updateFilterParams((next) => {
      if (nextSort && nextSort !== DEFAULT_SORT) {
        next.set('sort', nextSort);
      } else {
        next.delete('sort');
      }
    });
  };

  const handleToggleOrder = () => {
    const nextOrder = orderParam === 'asc' ? 'desc' : 'asc';
    updateFilterParams((next) => {
      if (nextOrder !== DEFAULT_ORDER) {
        next.set('order', nextOrder);
      } else {
        next.delete('order');
      }
    });
  };

  const handleClearFilters = () => {
    setResetVersion((v) => v + 1);
    updateFilterParams((next) => {
      next.delete('q');
      if (queueMode === 'all') {
        next.delete('status');
      }
      next.delete('department');
      next.delete('owner_id');
      next.delete('overdue');
      next.delete('sort');
      next.delete('order');
    });
  };

  const handlePageChange = (nextPage) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (nextPage <= 1) {
        next.delete('page');
      } else {
        next.set('page', String(nextPage));
      }
      return next;
    });
  };

  const handleToggleRow = (reqId) => {
    setConfirmOpen(false);
    if (selectedIds.includes(reqId)) {
      setSelectionWarning('');
      setSelectedIds(selectedIds.filter((id) => id !== reqId));
      return;
    }
    if (selectedIds.length >= MAX_BULK_SELECTION) {
      const msg = `You can select up to ${MAX_BULK_SELECTION} requisitions at a time.`;
      setSelectionWarning(msg);
      notify.warning(msg);
      return;
    }
    setSelectionWarning('');
    setSelectedIds([...selectedIds, reqId]);
  };

  const handleToggleAll = () => {
    setConfirmOpen(false);
    const visibleSubmittedIds = data.items
      .filter((item) => item.status === 'submitted')
      .map((item) => item.id);
    if (visibleSubmittedIds.length === 0) {
      return;
    }

    const selectedSet = new Set(selectedIds);
    const hasAnyVisibleSelected = visibleSubmittedIds.some((id) =>
      selectedSet.has(id)
    );
    if (hasAnyVisibleSelected) {
      setSelectedIds([]);
      setSelectionWarning('');
      return;
    }

    if (visibleSubmittedIds.length > MAX_BULK_SELECTION) {
      const msg = `You can select up to ${MAX_BULK_SELECTION} requisitions at a time.`;
      setSelectionWarning(msg);
      notify.warning(msg);
      setSelectedIds(visibleSubmittedIds.slice(0, MAX_BULK_SELECTION));
      return;
    }

    setSelectionWarning('');
    setSelectedIds(visibleSubmittedIds);
  };

  const handleConfirmBulkApprove = async () => {
    if (!isApprover || selectedIds.length === 0 || bulkApproving) {
      return;
    }
    setBulkApproving(true);
    setError('');
    try {
      const response = await api.post('/requisitions/bulk-approve', {
        ids: selectedIds,
      });
      setBulkResult(response);
      setSelectedIds([]);
      setSelectionWarning('');
      setConfirmOpen(false);
      setReloadKey((k) => k + 1);
      const approvedCount = response?.summary?.approved ?? 0;
      const refusedCount = response?.summary?.refused ?? 0;
      if (refusedCount === 0) {
        notify.success(`Approved ${approvedCount} ${approvedCount === 1 ? 'requisition' : 'requisitions'}.`);
      } else {
        notify.warning(`Bulk approval finished: ${approvedCount} approved, ${refusedCount} not approved.`);
      }
    } catch (err) {
      const msg = err.message || 'Bulk approval failed.';
      setError(msg);
      notify.error(msg);
      setConfirmOpen(false);
    } finally {
      setBulkApproving(false);
    }
  };

  const handleExportCsv = async () => {
    if (!isApprover || exporting) {
      return;
    }
    setExporting(true);
    setError('');
    try {
      const { blob, headers } = await api.get('/exports/open-commitments.csv', {
        responseType: 'blob',
      });
      const filename = parseCsvFilename(headers.get('content-disposition'));
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = objectUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(objectUrl);
      notify.success(`Exported ${filename}.`);
    } catch (err) {
      const msg = err.message || 'Failed to export open commitments.';
      setError(msg);
      notify.error(msg);
    } finally {
      setExporting(false);
    }
  };

  const displayedError = error || ownersError || selectionWarning;

  return (
    <main className="req-list-container">
      <div className="req-list-header">
        <div>
          <h1>Requisitions</h1>
          <p className="page-subtitle">
            Browse and track purchase requisitions
          </p>
        </div>

        <div className="req-header-actions">
          {user?.role === 'requester' && (
            <Link to="/requisitions/new" className="btn btn-primary">
              New requisition
            </Link>
          )}
          {isApprover && (
            <button
              type="button"
              className="btn btn-secondary"
              disabled={exporting}
              onClick={handleExportCsv}
            >
              {exporting ? 'Exporting...' : 'Export open commitments'}
            </button>
          )}
        </div>
      </div>

      {isApprover && (
        <div className="queue-tabs" role="tablist" aria-label="Approver queues">
          <button
            type="button"
            role="tab"
            aria-selected={queueMode === 'all'}
            className={`queue-tab ${queueMode === 'all' ? 'active' : ''}`}
            onClick={() => handleQueueChange('all')}
          >
            All requisitions
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={queueMode === 'submitted'}
            className={`queue-tab ${queueMode === 'submitted' ? 'active' : ''}`}
            onClick={() => handleQueueChange('submitted')}
          >
            Submitted queue
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={queueMode === 'assigned'}
            className={`queue-tab ${queueMode === 'assigned' ? 'active' : ''}`}
            onClick={() => handleQueueChange('assigned')}
          >
            Assigned to me
          </button>
        </div>
      )}

      <RequisitionFilters
        searchValue={searchInput}
        onSearchChange={setSearchInput}
        onSearchSubmit={commitSearchNow}
        statusValue={urlStatus}
        statusLocked={statusLocked}
        onStatusChange={handleStatusChange}
        departmentValue={departmentInput}
        onDepartmentChange={setDepartmentInput}
        onDepartmentSubmit={commitDepartmentNow}
        isApprover={isApprover}
        ownerValue={urlOwnerId}
        owners={owners}
        onOwnerChange={handleOwnerChange}
        overdueOnly={overdueOnly}
        onOverdueChange={handleOverdueChange}
        sortValue={sortParam}
        orderValue={orderParam}
        onSortChange={handleSortChange}
        onToggleOrder={handleToggleOrder}
        onClearFilters={handleClearFilters}
      />

      <div className="req-toolbar">
        <div className="toolbar-left">
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={handleToggleArchived}
            />
            <span>Include archived</span>
          </label>

          {isApprover && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={selectedIds.length === 0 || bulkApproving}
              onClick={() => {
                setError('');
                setConfirmOpen(true);
              }}
            >
              Approve selected ({selectedIds.length})
            </button>
          )}
        </div>

        <span className="req-total-count">
          {data.total} {data.total === 1 ? 'match' : 'matches'}
        </span>
      </div>

      {isApprover && confirmOpen && selectedIds.length > 0 && (
        <div
          className="bulk-confirm-card"
          role="dialog"
          aria-label="Confirm bulk approval"
        >
          <p className="bulk-confirm-text">
            Approve {selectedIds.length} requisitions? Each one is checked
            against your approval limit.
          </p>
          <div className="bulk-confirm-actions">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={bulkApproving}
              onClick={() => setConfirmOpen(false)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={bulkApproving}
              onClick={handleConfirmBulkApprove}
            >
              {bulkApproving ? 'Approving...' : 'Confirm approve'}
            </button>
          </div>
        </div>
      )}

      {isApprover && bulkResult && (
        <BulkApproveResults
          result={bulkResult}
          onDismiss={() => setBulkResult(null)}
        />
      )}

      {displayedError && (
        <div className="alert alert-error" role="alert">
          <span className="material-symbols-outlined alert-icon" aria-hidden="true">
            error
          </span>
          <span className="alert-message">{displayedError}</span>
        </div>
      )}

      {loading ? (
        <div className="req-state-card">
          <div className="spinner"></div>
          <p>Loading requisitions...</p>
        </div>
      ) : data.items.length === 0 ? (
        <div className="req-state-card">
          <p className="req-empty-title">No requisitions match your filters</p>
          <p className="req-empty-subtitle">
            {queueMode === 'assigned'
              ? 'No submitted requisitions match your current filters in Assigned to me.'
              : queueMode === 'submitted'
                ? 'No submitted requisitions match your current filters.'
                : 'Try adjusting or clearing your filters to see more requisitions.'}
          </p>
        </div>
      ) : (
        <>
          <RequisitionsTable
            items={data.items}
            isApprover={isApprover}
            selectedIds={selectedIds}
            onToggleRow={handleToggleRow}
            onToggleAll={handleToggleAll}
          />

          <div className="pagination-bar">
            <span className="pagination-info">
              Page {data.page} of {totalPages} ({data.total} total)
            </span>
            <div className="pagination-controls">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={data.page <= 1}
                onClick={() => handlePageChange(Math.max(1, data.page - 1))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={data.page >= totalPages}
                onClick={() => handlePageChange(data.page + 1)}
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
