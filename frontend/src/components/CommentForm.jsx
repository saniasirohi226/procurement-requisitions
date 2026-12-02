import React, { useRef, useState } from 'react';

const MAX_COMMENT_LENGTH = 2000;

function countCodePoints(text) {
  return [...text].length;
}

export function CommentForm({ isArchived, timelineUnavailable, onPostComment }) {
  const [body, setBody] = useState('');
  const [posting, setPosting] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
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
    setSuccess('');
    try {
      await onPostComment(trimmed);
      setBody('');
      setSuccess('Comment posted.');
    } catch (err) {
      setError(err.message || 'Failed to post comment.');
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
          <span className="alert-icon">⚠️</span>
          <span className="alert-message">{error}</span>
        </div>
      )}

      {success && (
        <div className="alert alert-success" role="status">
          <span className="alert-icon">✓</span>
          <span className="alert-message">{success}</span>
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
          if (success) setSuccess('');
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
