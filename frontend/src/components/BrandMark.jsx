import React from 'react';

export function BrandMark({ size = 36, inverted = false }) {
  return (
    <span
      className={`brand-mark ${inverted ? 'brand-mark--inverted' : ''}`}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <svg width={Math.round(size * 0.56)} height={Math.round(size * 0.56)} viewBox="0 0 24 24" fill="none">
        <rect x="3" y="5" width="7" height="6" rx="1.5" fill="currentColor" />
        <rect x="13" y="5" width="7" height="6" rx="1.5" className="brand-mark-accent" />
        <rect x="2" y="14" width="20" height="4" rx="2" fill="currentColor" fillOpacity="0.85" />
        <circle cx="6" cy="16" r="1" className="brand-mark-dot" />
        <circle cx="12" cy="16" r="1" className="brand-mark-dot" />
        <circle cx="18" cy="16" r="1" className="brand-mark-dot" />
      </svg>
    </span>
  );
}
