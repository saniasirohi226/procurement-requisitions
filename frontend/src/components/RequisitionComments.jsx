import React from 'react';
import { CommentForm } from './CommentForm';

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

export function RequisitionComments({
  items,
  loading,
  error,
  notVisible,
  isArchived,
  isOpen,
  onToggle,
  onPostComment,
}) {
  const comments = (items || []).filter((entry) => entry.event_type === 'comment');
  const panelId = 'requisition-comments-panel';

  return (
    <section className="detail-card" aria-label="Comments">
      <h2 className="accordion-heading">
        <button
          type="button"
          className="accordion-trigger"
          aria-expanded={isOpen}
          aria-controls={panelId}
          onClick={onToggle}
        >
          <span className="accordion-title">Comments</span>
          <span className="accordion-meta">
            {!loading && !error && !notVisible && (
              <span className="lines-total-note">
                {comments.length} {comments.length === 1 ? 'comment' : 'comments'}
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
                <p>Loading comments...</p>
              </div>
            ) : notVisible ? (
              <p className="timeline-muted-note">
                Comments are no longer visible because this requisition returned to Draft status.
              </p>
            ) : error ? (
              <div className="alert alert-error" role="alert">
                <span className="material-symbols-outlined alert-icon" aria-hidden="true">
                  error
                </span>
                <span className="alert-message">{error}</span>
              </div>
            ) : comments.length === 0 ? (
              <p className="lines-empty">No comments yet.</p>
            ) : (
              <ol className="timeline-list">
                {comments.map((entry) => (
                  <li key={entry.id} className="timeline-item">
                    <div className="timeline-item-header">
                      <div className="timeline-actor">
                        <span className="timeline-author">{entry.actor_email}</span>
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
                    <p className="timeline-comment-body">
                      {entry.changes?.body ?? ''}
                    </p>
                  </li>
                ))}
              </ol>
            )}

            <CommentForm
              isArchived={isArchived}
              timelineUnavailable={notVisible}
              onPostComment={onPostComment}
            />
          </>
        )}
      </div>
    </section>
  );
}
