import React from 'react';

function capitalizeWord(value) {
  if (!value || typeof value !== 'string') return '';
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function formatAuditValue(val) {
  if (val === null || val === undefined) return 'none';
  if (Array.isArray(val)) return val.join(', ') || 'none';
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

function formatUpdatedEvent(changes) {
  if (!changes || typeof changes !== 'object') {
    return 'Updated';
  }
  if (changes.action === 'assigned' || changes.action === 'removed') {
    const target = changes.email || `#${changes.approver_id}`;
    return changes.action === 'assigned'
      ? `Assigned approver ${target}`
      : `Removed approver ${target}`;
  }

  const parts = Object.entries(changes)
    .filter(([, diff]) => diff && typeof diff === 'object' && ('old' in diff || 'new' in diff))
    .map(
      ([field, diff]) =>
        `${field.replace(/_/g, ' ')}: ${formatAuditValue(diff.old)} to ${formatAuditValue(diff.new)}`
    );

  return parts.length > 0 ? `Updated ${parts.join('; ')}` : 'Requisition updated';
}

function formatEventSummary(entry, lineDescById) {
  const c = entry.changes || {};

  switch (entry.event_type) {
    case 'created':
      if (entry.entity_type === 'line_item') {
        const desc = c.description ?? 'Line item';
        const qty = c.ordered_qty ?? '?';
        const price = c.unit_price ?? '?';
        return `Added line "${desc}" (qty ${qty}, unit price $${price})`;
      }
      return 'Requisition created';

    case 'updated':
      return formatUpdatedEvent(c);

    case 'deleted':
      if (entry.entity_type === 'line_item') {
        const desc = c.description ?? 'Line item';
        const qty = c.ordered_qty ?? '?';
        const price = c.unit_price ?? '?';
        return `Removed line "${desc}" (qty ${qty}, unit price $${price})`;
      }
      return 'Item deleted';

    case 'status_change':
      return `Status changed: ${capitalizeWord(entry.old_status)} to ${capitalizeWord(entry.new_status)}`;

    case 'rejection':
      return entry.reason
        ? `Rejected and returned to Draft — ${entry.reason}`
        : 'Rejected and returned to Draft';

    case 'receipt': {
      const lineId = c.line_item_id;
      const qty = c.quantity ?? '?';
      const desc =
        lineId !== undefined && lineDescById.has(lineId)
          ? lineDescById.get(lineId)
          : lineId !== undefined
            ? `line #${lineId}`
            : 'line item';
      return `Received ${qty} of ${desc}`;
    }

    case 'needed_by_extended': {
      const nb = c.needed_by;
      if (nb && typeof nb === 'object') {
        return `Needed-by extended: ${nb.old} to ${nb.new}`;
      }
      return 'Needed-by date extended';
    }

    case 'archived':
      return 'Requisition archived';

    case 'restored':
      return 'Requisition restored';

    case 'comment':
      return 'Commented';

    default:
      return `Event: ${entry.event_type}`;
  }
}

function ChevronIcon({ expanded }) {
  return (
    <svg
      className="accordion-chevron"
      width="18"
      height="18"
      viewBox="0 0 20 20"
      fill="none"
      aria-hidden="true"
    >
      {expanded ? (
        <path
          d="M5 12.5L10 7.5L15 12.5"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ) : (
        <path
          d="M5 7.5L10 12.5L15 7.5"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
    </svg>
  );
}

export function RequisitionTimeline({
  items,
  lineItems,
  loading,
  error,
  notVisible,
  isOpen,
  onToggle,
}) {
  const lineDescById = new Map(
    (lineItems || []).map((line) => [line.id, line.description])
  );
  const panelId = 'requisition-audit-timeline-panel';

  return (
    <section className="detail-card" aria-label="Audit timeline">
      <h2 className="accordion-heading">
        <button
          type="button"
          className="accordion-trigger"
          aria-expanded={isOpen}
          aria-controls={panelId}
          onClick={onToggle}
        >
          <span className="accordion-title">Audit Timeline</span>
          <span className="accordion-meta">
            {!loading && !error && !notVisible && (
              <span className="lines-total-note">
                {items.length} {items.length === 1 ? 'entry' : 'entries'}
              </span>
            )}
            <ChevronIcon expanded={isOpen} />
          </span>
        </button>
      </h2>

      <div id={panelId} hidden={!isOpen} className="accordion-panel">
        {isOpen && (
          <>
            {loading ? (
              <div className="timeline-loading">
                <div className="spinner"></div>
                <p>Loading timeline...</p>
              </div>
            ) : notVisible ? (
              <p className="timeline-muted-note">
                Timeline is no longer visible because this requisition returned to Draft status.
              </p>
            ) : error ? (
              <div className="alert alert-error" role="alert">
                <span className="material-symbols-outlined alert-icon" aria-hidden="true">
                  error
                </span>
                <span className="alert-message">{error}</span>
              </div>
            ) : items.length === 0 ? (
              <p className="lines-empty">No timeline activity yet.</p>
            ) : (
              <ol className="timeline-list">
                {items.map((entry) => {
                  const summary = formatEventSummary(entry, lineDescById);
                  const isComment = entry.event_type === 'comment';
                  const commentText = entry.changes?.body ?? '';

                  return (
                    <li key={entry.id} className="timeline-item">
                      <div className="timeline-item-header">
                        <div className="timeline-actor">
                          <span className="timeline-author">
                            {entry.actor_email}
                          </span>
                          <span className={`role-tag role-${entry.actor_role}`}>
                            {entry.actor_role}
                          </span>
                        </div>
                        <time
                          className="timeline-time"
                          dateTime={entry.created_at}
                        >
                          {new Date(entry.created_at).toLocaleString()}
                        </time>
                      </div>

                      {isComment ? (
                        <p className="timeline-comment-body">{commentText}</p>
                      ) : (
                        <p className="timeline-event-text">{summary}</p>
                      )}
                    </li>
                  );
                })}
              </ol>
            )}
          </>
        )}
      </div>
    </section>
  );
}
