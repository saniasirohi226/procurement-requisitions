import React, { useEffect, useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { BrandMark } from '../components/BrandMark';
import { PixelFooter } from '../components/PixelFooter';
import { ThemeToggle } from '../components/ThemeToggle';
import notify from '../notifications/notify';
import './Login.css';

function getSafeRedirectPath(locationState) {
  const from = locationState?.from;
  if (!from || typeof from.pathname !== 'string') {
    return '/';
  }
  const path = `${from.pathname}${from.search || ''}`;
  if (!path.startsWith('/') || path.startsWith('//') || from.pathname === '/login') {
    return '/';
  }
  return path;
}

export function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [emailError, setEmailError] = useState('');
  const [passwordError, setPasswordError] = useState('');
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const { login, user, loading, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const destination = getSafeRedirectPath(location.state);

  // Silently wake up the backend on page open (helps free-tier hosts spin up before submit)
  useEffect(() => {
    const controller = new AbortController();
    api
      .get('/health', { skipAuthRedirect: true, signal: controller.signal })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  if (!loading && !submitting && isAuthenticated && user) {
    return <Navigate to={destination} replace />;
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setEmailError('');
    setPasswordError('');
    setFormError('');

    const trimmedEmail = email.trim();
    let hasFieldError = false;

    if (!trimmedEmail) {
      setEmailError('Please enter your email address.');
      hasFieldError = true;
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setEmailError('Please enter a valid email address.');
      hasFieldError = true;
    }

    if (!password) {
      setPasswordError('Please enter your password.');
      hasFieldError = true;
    }

    if (hasFieldError) {
      return;
    }

    try {
      setSubmitting(true);
      await login(trimmedEmail, password);
      notify.success('Signed in successfully.');
      navigate(destination, { replace: true });
    } catch (err) {
      const msg = err.message || 'Sign in failed. Please check your credentials.';
      setFormError(msg);
      notify.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-stage">
        {/* Subtle Horizontal Conveyor Motif Background */}
        <div className="login-conveyor-bg" aria-hidden="true">
          <svg
            className="login-conveyor-svg"
            viewBox="0 0 1600 160"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            <line x1="0" y1="64" x2="1600" y2="64" className="login-rail" strokeWidth="2" />
            <line x1="0" y1="108" x2="1600" y2="108" className="login-rail" strokeWidth="2" />
            <rect x="0" y="68" width="1600" height="36" className="login-belt" />
            <g className="conveyor-track-animate">
              <g strokeWidth="1.5">
                <circle cx="40" cy="86" r="8" className="login-roller" />
                <circle cx="120" cy="86" r="8" className="login-roller" />
                <circle cx="200" cy="86" r="8" className="login-roller" />
                <circle cx="280" cy="86" r="8" className="login-roller" />
                <circle cx="360" cy="86" r="8" className="login-roller" />
                <circle cx="440" cy="86" r="8" className="login-roller" />
                <circle cx="520" cy="86" r="8" className="login-roller" />
                <circle cx="600" cy="86" r="8" className="login-roller" />
                <circle cx="680" cy="86" r="8" className="login-roller" />
                <circle cx="760" cy="86" r="8" className="login-roller" />
                <circle cx="840" cy="86" r="8" className="login-roller" />
                <circle cx="920" cy="86" r="8" className="login-roller" />
                <circle cx="1000" cy="86" r="8" className="login-roller" />
                <circle cx="1080" cy="86" r="8" className="login-roller" />
                <circle cx="1160" cy="86" r="8" className="login-roller" />
                <circle cx="1240" cy="86" r="8" className="login-roller" />
                <circle cx="1320" cy="86" r="8" className="login-roller" />
                <circle cx="1400" cy="86" r="8" className="login-roller" />
                <circle cx="1480" cy="86" r="8" className="login-roller" />
                <circle cx="1560" cy="86" r="8" className="login-roller" />
              </g>
              <g>
                <rect x="92" y="34" width="44" height="30" rx="4" className="login-box-a" strokeWidth="1.5" />
                <rect x="412" y="28" width="52" height="36" rx="4" className="login-box-b" strokeWidth="1.5" />
                <rect x="732" y="36" width="40" height="28" rx="4" className="login-box-a" strokeWidth="1.5" />
                <rect x="1052" y="34" width="44" height="30" rx="4" className="login-box-a" strokeWidth="1.5" />
                <rect x="1372" y="28" width="52" height="36" rx="4" className="login-box-b" strokeWidth="1.5" />
              </g>
            </g>
          </svg>
        </div>

        {/* Top Header */}
        <header className="login-topbar">
          <Link to="/" className="login-brand">
            <BrandMark size={36} />
            <span className="login-brand-name">Procurement Portal</span>
          </Link>

          <div className="login-topbar-right">
            <ThemeToggle />
          </div>
        </header>

        {/* Centered Auth Card */}
        <main className="login-main">
          <section className="login-card-wrap">
            <article className="login-card surface-card">
              <header className="login-card-header">
                <h1 className="login-title">Sign in to Procurement Portal</h1>
                <p className="login-subtitle">
                  Access your requisition queue, approvals, and receiving history.
                </p>
              </header>

              {formError && (
                <div className="alert alert-error" role="alert">
                  <span className="material-symbols-outlined alert-icon" aria-hidden="true">
                    error
                  </span>
                  <span className="alert-message">{formError}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="login-form" noValidate>
                <div className="login-field">
                  <label htmlFor="email" className="login-label">
                    Email
                  </label>
                  <div className="login-input-wrap">
                    <span
                      className="material-symbols-outlined login-input-icon"
                      aria-hidden="true"
                    >
                      mail
                    </span>
                    <input
                      id="email"
                      type="email"
                      inputMode="email"
                      autoComplete="email"
                      required
                      disabled={submitting}
                      value={email}
                      aria-invalid={Boolean(emailError)}
                      aria-describedby={emailError ? 'email-error' : undefined}
                      onChange={(e) => {
                        setEmail(e.target.value);
                        if (emailError) setEmailError('');
                        if (formError) setFormError('');
                      }}
                      placeholder="Email"
                      className="field-input login-input login-input--with-icon"
                    />
                  </div>
                  {emailError && (
                    <p id="email-error" className="field-error" role="alert">
                      {emailError}
                    </p>
                  )}
                </div>

                <div className="login-field">
                  <label htmlFor="password" className="login-label">
                    Password
                  </label>
                  <div className="login-input-wrap">
                    <span
                      className="material-symbols-outlined login-input-icon"
                      aria-hidden="true"
                    >
                      lock
                    </span>
                    <input
                      id="password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="current-password"
                      required
                      disabled={submitting}
                      value={password}
                      aria-invalid={Boolean(passwordError)}
                      aria-describedby={passwordError ? 'password-error' : undefined}
                      onChange={(e) => {
                        setPassword(e.target.value);
                        if (passwordError) setPasswordError('');
                        if (formError) setFormError('');
                      }}
                      placeholder="Enter your password"
                      className="field-input login-input login-input--password"
                    />
                    <button
                      type="button"
                      className="password-toggle-btn"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      aria-pressed={showPassword}
                      disabled={submitting}
                      onClick={() => setShowPassword((prev) => !prev)}
                    >
                      <span className="material-symbols-outlined" aria-hidden="true">
                        {showPassword ? 'visibility_off' : 'visibility'}
                      </span>
                    </button>
                  </div>
                  {passwordError && (
                    <p id="password-error" className="field-error" role="alert">
                      {passwordError}
                    </p>
                  )}
                </div>

                <button
                  type="submit"
                  className="btn btn-primary btn-block"
                  disabled={submitting}
                  aria-busy={submitting}
                >
                  {submitting && <span className="btn-spinner" aria-hidden="true" />}
                  <span>{submitting ? 'Signing in...' : 'Sign in'}</span>
                </button>
              </form>

              <div className="login-card-footer">
                <p className="demo-credentials-hint">
                  <strong>Demo Accounts:</strong> Requesters (<code>requester1@demo.com</code>,{' '}
                  <code>requester2@demo.com</code>) or Approvers (<code>lead@demo.com</code>,{' '}
                  <code>head@demo.com</code>, <code>ceo@demo.com</code>).
                </p>
              </div>
            </article>
          </section>
        </main>
      </div>

      <PixelFooter />
    </div>
  );
}
