import React from 'react';

const OUTCOME_LABELS = {
  approved: 'approved',
  exceeds_limit: 'exceeds your limit',
  not_eligible: 'assigned to other approvers',
  invalid_state: 'not in a state that can be approved',
  not_found: 'not found',
  error: 'error',
};

export function BulkApproveResults({ result, onDismiss }) {
  if (!result) {
    return null;
  }

  const { results = [], summary = { approved: 0, refused: 0 } } = result;

  return (
    <section className="bulk-results-panel" aria-label="Bulk approve results">
      <div className="bulk-results-header">
        <div>
          <h2>Bulk approval results</h2>
          <p className="bulk-results-summary">
            {summary.approved} approved, {summary.refused} not approved
          </p>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={onDismiss}
        >
          Dismiss
        </button>
      </div>

      <ul className="bulk-results-list">
        {results.map((item) => {
          const outcomeText = OUTCOME_LABELS[item.outcome] || item.outcome;
          return (
            <li key={item.id} className="bulk-result-item">
              <div className="bulk-result-main">
                <span className="bulk-result-title">
                  #{item.id} {item.title || '(No title)'}
                </span>
                <span
                  className={`bulk-outcome-pill bulk-outcome-${item.outcome}`}
                >
                  {outcomeText}
                </span>
              </div>
              <p className="bulk-result-message">{item.message}</p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
