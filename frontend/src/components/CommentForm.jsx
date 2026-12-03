import React, { useRef, useState } from 'react';
import notify from '../notifications/notify';

const MAX_COMMENT_LENGTH = 2000;

function countCodePoints(text) {
  return [...text].length;
}

export function CommentForm({ isArchived, timelineUnavailable, onPostComment }) {
  const [body, setBody] = useState('');
  const [posting, setPosting] = useState(false);
  const [error, setError] = useState('');
  const inFlightRef = useRef(false);

  if (timelineUnavailable) {
    return (
      <p className="timeline-muted-note">
        Comments are unavailable because you no longer have access to this Draft requisition.
      </p>
    );
  }

  if (isArchived) {
    return (
      <p className="timeline-muted-note">
        This requisition is archived. Restore it before posting comments.
      </p>
    );
  }

  const trimmed = body.trim();
  const trimmedCount = countCodePoints(trimmed);
  const isBlank = trimmedCount === 0;
  const isOverLimit = trimmedCount > MAX_COMMENT_LENGTH;

  const submitComment = async () => {
    if (inFlightRef.current || posting || isBlank || isOverLimit) {
      return;
    }

    inFlightRef.current = true;
    setPosting(true);
    setError('');
    try {
      await onPostComment(trimmed);
      setBody('');
      notify.success('Comment posted.');
    } catch (err) {
      const msg = err.message || 'Failed to post comment.';
      setError(msg);
      notify.error(msg);
    } finally {
      inFlightRef.current = false;
      setPosting(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    submitComment();
  };

  const handleKeyDown = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      submitComment();
    }
  };

  return (
    <form className="comment-form" onSubmit={handleSubmit}>
      <label htmlFor="comment-body-input" className="assign-label">
        Add a comment
      </label>

      {error && (
        <div className="alert alert-error" role="alert">
          <span className="material-symbols-outlined alert-icon" aria-hidden="true">
            error
          </span>
          <span className="alert-message">{error}</span>
        </div>
      )}

      <textarea
        id="comment-body-input"
        className="comment-textarea"
        rows={3}
        value={body}
        disabled={posting}
        placeholder="Write a comment on this requisition..."
        onChange={(e) => {
          setBody(e.target.value);
          if (error) setError('');
        }}
        onKeyDown={handleKeyDown}
      />

      <div className="comment-form-footer">
        <span
          className={`comment-counter ${isOverLimit ? 'over-limit' : ''}`}
          aria-live="polite"
        >
          {trimmedCount} / {MAX_COMMENT_LENGTH} characters (trimmed)
        </span>

        <button
          type="submit"
          className="btn btn-primary btn-sm"
          disabled={posting || isBlank || isOverLimit}
        >
          {posting ? 'Posting...' : 'Post'}
        </button>
      </div>
    </form>
  );
}
