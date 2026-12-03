import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAlerts } from '../context/AlertsContext';
import notify from '../notifications/notify';
import { ConveyorHeroBackdrop, useHeroVisibility } from './PortalHero';
import { NewRequestModal } from './NewRequestModal';
import './Dashboard.css';

const CURRENCY_FORMATTER = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function formatCurrency(val) {
  const num = Number(val);
  if (Number.isNaN(num)) {
    return `$${val ?? '0.00'}`;
  }
  return CURRENCY_FORMATTER.format(num);
}

function formatDateLabel(dateStr) {
  if (!dateStr) return '—';
  const parsed = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return dateStr;
  return parsed.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

function formatRelativeTime(isoString) {
  if (!isoString) return '';
  const ts = new Date(isoString).getTime();
  if (Number.isNaN(ts)) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return 'Just now';
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays === 1) return 'Yesterday';
  if (diffDays < 30) return `${diffDays}d ago`;
  return new Date(ts).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function capitalizeWord(value) {
  if (!value || typeof value !== 'string') return '';
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function describeActivity(entry) {
  const c = entry.changes || {};
  switch (entry.event_type) {
    case 'status_change': {
      const next = entry.new_status || '';
      if (next === 'approved') {
        return {
          icon: 'check_circle',
          tone: 'success',
          title: `Requisition #${entry.requisition_id} Approved`,
          detail: `${entry.actor_email} approved "${entry.requisition_title}"`,
        };
      }
      if (next === 'submitted') {
        return {
          icon: 'add_shopping_cart',
          tone: 'warning',
          title: `Requisition #${entry.requisition_id} Submitted`,
          detail: `${entry.actor_email} submitted "${entry.requisition_title}"`,
        };
      }
      if (next === 'ordered') {
        return {
          icon: 'local_shipping',
          tone: 'info',
          title: `Requisition #${entry.requisition_id} Ordered`,
          detail: `${entry.actor_email} marked "${entry.requisition_title}" as Ordered`,
        };
      }
      if (next === 'received') {
        return {
          icon: 'inventory_2',
          tone: 'success',
          title: `Requisition #${entry.requisition_id} Received`,
          detail: `All items received on "${entry.requisition_title}"`,
        };
      }
      return {
        icon: 'sync_alt',
        tone: 'neutral',
        title: `Status Changed (#${entry.requisition_id})`,
        detail: `${capitalizeWord(entry.old_status)} to ${capitalizeWord(entry.new_status)}`,
      };
    }
    case 'rejection':
      return {
        icon: 'cancel',
        tone: 'error',
        title: `Requisition #${entry.requisition_id} Returned to Draft`,
        detail: entry.reason
          ? `${entry.actor_email}: ${entry.reason}`
          : `${entry.actor_email} rejected "${entry.requisition_title}"`,
      };
    case 'receipt':
      return {
        icon: 'local_shipping',
        tone: 'info',
        title: `Goods Received (#${entry.requisition_id})`,
        detail: `${entry.actor_email} recorded ${c.quantity ?? ''} units on "${entry.requisition_title}"`,
      };
    case 'needed_by_extended':
      return {
        icon: 'event',
        tone: 'warning',
        title: `Needed-by Extended (#${entry.requisition_id})`,
        detail: c.needed_by
          ? `Moved from ${c.needed_by.old} to ${c.needed_by.new}`
          : `Schedule updated by ${entry.actor_email}`,
      };
    case 'comment':
      return {
        icon: 'chat_bubble',
        tone: 'neutral',
        title: `Comment on #${entry.requisition_id}`,
        detail: `${entry.actor_email}: ${c.body || ''}`,
      };
    case 'archived':
      return {
        icon: 'archive',
        tone: 'neutral',
        title: `Requisition #${entry.requisition_id} Archived`,
        detail: `${entry.actor_email} archived "${entry.requisition_title}"`,
      };
    case 'restored':
      return {
        icon: 'unarchive',
        tone: 'neutral',
        title: `Requisition #${entry.requisition_id} Restored`,
        detail: `${entry.actor_email} restored "${entry.requisition_title}"`,
      };
    case 'created':
      return {
        icon: 'add_box',
        tone: 'warning',
        title:
          entry.entity_type === 'line_item'
            ? `Line Item Added (#${entry.requisition_id})`
            : `Draft #${entry.requisition_id} Created`,
        detail: `${entry.actor_email} · ${entry.requisition_title}`,
      };
    default:
      return {
        icon: 'edit_note',
        tone: 'neutral',
        title: `Updated #${entry.requisition_id}`,
        detail: `${entry.actor_email} updated "${entry.requisition_title}"`,
      };
  }
}

export function Dashboard({ user }) {
  const isApprover = user?.role === 'approver';
  const isRequester = user?.role === 'requester';
  const { refreshAlertCount } = useAlerts();

  const heroRef = useRef(null);
  const heroPaused = useHeroVisibility(heroRef);
  const newRequestBtnRef = useRef(null);

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [dashboard, setDashboard] = useState(null);

  const [submittedItems, setSubmittedItems] = useState([]);
  const [submittedTotalCount, setSubmittedTotalCount] = useState(0);
  const [activeOrders, setActiveOrders] = useState([]);
  const [activities, setActivities] = useState([]);
  const [activitiesLoading, setActivitiesLoading] = useState(true);

  const [orderFilter, setOrderFilter] = useState('all');
  const [settledById, setSettledById] = useState({});
  const [busyById, setBusyById] = useState({});
  const [rejectingId, setRejectingId] = useState(null);
  const [rejectReason, setRejectReason] = useState('');
  const [rejectError, setRejectError] = useState('');
  const [newModalOpen, setNewModalOpen] = useState(false);

  const loadDashboard = useCallback(async ({ silent = false } = {}) => {
    if (!silent) {
      setLoading(true);
      setActivitiesLoading(true);
      setLoadError('');
    }

    try {
      const [dashData, submittedRes, orderedRes, approvedRes, recentRes] =
        await Promise.all([
          api.get('/dashboard'),
          api.get('/requisitions?status=submitted&sort=needed_by&order=asc&page=1&page_size=50'),
          api.get('/requisitions?status=ordered&sort=needed_by&order=asc&page=1&page_size=50'),
          api.get('/requisitions?status=approved&sort=needed_by&order=asc&page=1&page_size=50'),
          api.get('/requisitions?sort=created_at&order=desc&page=1&page_size=6'),
        ]);

      setDashboard(dashData);

      const subList = Array.isArray(submittedRes?.items) ? submittedRes.items : [];
      setSubmittedItems(subList);
      setSubmittedTotalCount(
        dashData?.headline?.awaiting_approval ?? submittedRes?.total ?? subList.length
      );
      setSettledById({});

      const ordList = Array.isArray(orderedRes?.items) ? orderedRes.items : [];
      const appList = Array.isArray(approvedRes?.items) ? approvedRes.items : [];
      const mergedOrders = [...ordList, ...appList].sort((a, b) =>
        String(a.needed_by).localeCompare(String(b.needed_by))
      );
      setActiveOrders(mergedOrders);

      if (!silent) {
        setLoading(false);
      }

      // Fetch real per-requisition timelines for recent visible requisitions
      const recentList = Array.isArray(recentRes?.items) ? recentRes.items : [];
      const topRecent = [...recentList]
        .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime())
        .slice(0, 5);

      if (topRecent.length === 0) {
        setActivities([]);
        setActivitiesLoading(false);
      } else {
        const timelineResults = await Promise.allSettled(
          topRecent.map((req) =>
            api.get(`/requisitions/${req.id}/timeline`).then((res) => ({
              req,
              items: Array.isArray(res?.items) ? res.items : [],
            }))
          )
        );
        const aggregated = [];
        for (const result of timelineResults) {
          if (result.status === 'fulfilled') {
            const { req, items } = result.value;
            for (const ev of items) {
              aggregated.push({
                ...ev,
                requisition_title: req.title,
              });
            }
          }
        }
        aggregated.sort((a, b) => {
          const diff =
            new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
          return diff !== 0 ? diff : b.id - a.id;
        });
        setActivities(aggregated.slice(0, 8));
        setActivitiesLoading(false);
      }
    } catch (err) {
      const msg = err.message || 'Failed to load dashboard data.';
      if (!silent) {
        setLoadError(msg);
        setLoading(false);
        setActivitiesLoading(false);
      }
      notify.error(msg);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const statusCountMap = useMemo(() => {
    const map = {};
    for (const entry of dashboard?.by_status || []) {
      map[entry.status] = entry.count;
    }
    return map;
  }, [dashboard]);

  const orderedCount = statusCountMap.ordered ?? 0;
  const approvedCount = statusCountMap.approved ?? 0;
  const receivedTotalCount = statusCountMap.received ?? 0;
  const awaitingApproval =
    dashboard?.headline?.awaiting_approval ?? submittedTotalCount ?? 0;

  const submittedValueSum = useMemo(() => {
    return submittedItems.reduce((sum, item) => {
      if (settledById[item.id]) return sum;
      return sum + (Number(item.total) || 0);
    }, 0);
  }, [submittedItems, settledById]);

  const pastTargetSubmittedCount = useMemo(() => {
    const asOf = dashboard?.as_of;
    if (!asOf) return 0;
    return submittedItems.filter(
      (item) => !settledById[item.id] && item.needed_by && item.needed_by <= asOf
    ).length;
  }, [submittedItems, settledById, dashboard?.as_of]);

  const orderChips = useMemo(() => {
    const counts = {
      all: activeOrders.length,
      ordered: activeOrders.filter((o) => o.status === 'ordered').length,
      approved: activeOrders.filter((o) => o.status === 'approved').length,
      overdue: activeOrders.filter((o) => o.is_overdue === true).length,
    };
    const chips = [];
    if (counts.all > 0) {
      chips.push({ key: 'all', label: `All (${counts.all})` });
    }
    if (counts.ordered > 0) {
      chips.push({ key: 'ordered', label: `Ordered (${counts.ordered})` });
    }
    if (counts.approved > 0) {
      chips.push({ key: 'approved', label: `Approved (${counts.approved})` });
    }
    if (counts.overdue > 0) {
      chips.push({ key: 'overdue', label: `Overdue (${counts.overdue})` });
    }
    return chips;
  }, [activeOrders]);

  useEffect(() => {
    if (
      orderFilter !== 'all' &&
      !orderChips.some((chip) => chip.key === orderFilter)
    ) {
      setOrderFilter('all');
    }
  }, [orderFilter, orderChips]);

  const filteredOrders = useMemo(() => {
    if (orderFilter === 'ordered') {
      return activeOrders.filter((o) => o.status === 'ordered');
    }
    if (orderFilter === 'approved') {
      return activeOrders.filter((o) => o.status === 'approved');
    }
    if (orderFilter === 'overdue') {
      return activeOrders.filter((o) => o.is_overdue === true);
    }
    return activeOrders;
  }, [activeOrders, orderFilter]);

  const knownDepartments = useMemo(() => {
    return (dashboard?.by_department || []).map((d) => d.department);
  }, [dashboard]);

  const prependSyntheticActivity = (entry) => {
    setActivities((prev) => [entry, ...prev].slice(0, 8));
  };

  const handleApprove = async (req) => {
    if (!isApprover || busyById[req.id] || settledById[req.id]) return;

    const prevDashboard = dashboard;
    const prevOrders = activeOrders;
    const prevSettled = settledById;

    // Optimistic state update
    setBusyById((prev) => ({ ...prev, [req.id]: true }));
    setSettledById((prev) => ({
      ...prev,
      [req.id]: {
        status: 'approved',
        label: 'Approved',
        version: req.version + 1,
        pending: true,
      },
    }));
    setDashboard((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        headline: {
          ...prev.headline,
          awaiting_approval: Math.max(0, prev.headline.awaiting_approval - 1),
        },
        by_status: prev.by_status.map((s) => {
          if (s.status === 'submitted') return { ...s, count: Math.max(0, s.count - 1) };
          if (s.status === 'approved') return { ...s, count: s.count + 1 };
          return s;
        }),
      };
    });
    setActiveOrders((prev) => [
      { ...req, status: 'approved', version: req.version + 1 },
      ...prev.filter((o) => o.id !== req.id),
    ]);
    if (rejectingId === req.id) {
      setRejectingId(null);
      setRejectReason('');
      setRejectError('');
    }

    try {
      const updated = await api.post(`/requisitions/${req.id}/approve`);
      setSettledById((prev) => ({
        ...prev,
        [req.id]: {
          status: 'approved',
          label: 'Approved',
          version: updated.version,
          pending: false,
        },
      }));
      setActiveOrders((prev) =>
        prev.map((o) => (o.id === req.id ? updated : o))
      );
      prependSyntheticActivity({
        id: `local-approve-${req.id}-${Date.now()}`,
        requisition_id: updated.id,
        requisition_title: updated.title,
        actor_email: user.email,
        event_type: 'status_change',
        old_status: 'submitted',
        new_status: 'approved',
        created_at: new Date().toISOString(),
      });
      refreshAlertCount();
      notify.success(`Approved #${updated.id} (${updated.title}).`);
      // Refresh authoritative headline aggregates without wiping in-session settled card feedback
      api
        .get('/dashboard')
        .then((fresh) => setDashboard(fresh))
        .catch(() => {});
    } catch (err) {
      // Roll back optimistic state on error
      setDashboard(prevDashboard);
      setActiveOrders(prevOrders);
      setSettledById(prevSettled);
      notify.error(err.message || `Could not approve requisition #${req.id}.`);
    } finally {
      setBusyById((prev) => {
        const next = { ...prev };
        delete next[req.id];
        return next;
      });
    }
  };

  const handleConfirmReject = async (e, req) => {
    e.preventDefault();
    if (!isApprover || busyById[req.id] || settledById[req.id]) return;

    const trimmed = rejectReason.trim();
    if (!trimmed) {
      setRejectError('Please provide a reason for rejecting this requisition.');
      return;
    }

    const prevDashboard = dashboard;
    const prevSettled = settledById;

    setRejectError('');
    setBusyById((prev) => ({ ...prev, [req.id]: true }));
    setSettledById((prev) => ({
      ...prev,
      [req.id]: {
        status: 'draft',
        label: 'Returned to Draft',
        version: req.version + 1,
        pending: true,
      },
    }));
    setDashboard((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        headline: {
          ...prev.headline,
          awaiting_approval: Math.max(0, prev.headline.awaiting_approval - 1),
        },
        by_status: prev.by_status.map((s) => {
          if (s.status === 'submitted') return { ...s, count: Math.max(0, s.count - 1) };
          if (s.status === 'draft') return { ...s, count: s.count + 1 };
          return s;
        }),
      };
    });

    try {
      const updated = await api.post(`/requisitions/${req.id}/reject`, {
        reason: trimmed,
      });
      setSettledById((prev) => ({
        ...prev,
        [req.id]: {
          status: 'draft',
          label: 'Returned to Draft',
          version: updated.version,
          pending: false,
        },
      }));
      setRejectingId(null);
      setRejectReason('');
      prependSyntheticActivity({
        id: `local-reject-${req.id}-${Date.now()}`,
        requisition_id: updated.id,
        requisition_title: updated.title,
        actor_email: user.email,
        event_type: 'rejection',
        reason: trimmed,
        old_status: 'submitted',
        new_status: 'draft',
        created_at: new Date().toISOString(),
      });
      refreshAlertCount();
      notify.info(`Requisition #${updated.id} returned to Draft.`);
      api
        .get('/dashboard')
        .then((fresh) => setDashboard(fresh))
        .catch(() => {});
    } catch (err) {
      setDashboard(prevDashboard);
      setSettledById(prevSettled);
      notify.error(err.message || `Could not reject requisition #${req.id}.`);
    } finally {
      setBusyById((prev) => {
        const next = { ...prev };
        delete next[req.id];
        return next;
      });
    }
  };

  const handleRequestCreated = (created) => {
    prependSyntheticActivity({
      id: `local-create-${created.id}-${Date.now()}`,
      requisition_id: created.id,
      requisition_title: created.title,
      actor_email: user.email,
      event_type: 'created',
      entity_type: 'requisition',
      created_at: created.created_at || new Date().toISOString(),
    });
    setDashboard((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        by_status: prev.by_status.map((s) =>
          s.status === 'draft' ? { ...s, count: s.count + 1 } : s
        ),
      };
    });
    api
      .get('/dashboard')
      .then((fresh) => setDashboard(fresh))
      .catch(() => {});
  };

  const viewSubmittedPath = isApprover
    ? '/requisitions?queue=submitted'
    : '/requisitions?status=submitted';

  return (
    <div id="dashboard-root" className="dashboard-root" data-user-role={user.role}>
      {/* Top Compact Hero + 3 KPI Strip */}
      <section
        id="overview"
        ref={heroRef}
        className={`dashboard-hero ${heroPaused ? 'is-paused' : ''}`}
        aria-labelledby="dashboard-hub-title"
      >
        <ConveyorHeroBackdrop />

        <div className="dashboard-hero-inner">
          <div className="dashboard-hero-top">
            <div className="dashboard-hero-card">
              <div className="portal-eyebrow">
                <span className="material-symbols-outlined portal-eyebrow-icon" aria-hidden="true">
                  conveyor_belt
                </span>
                <span>Requisition &amp; Fulfillment Overview</span>
              </div>
              <h1 id="dashboard-hub-title" className="dashboard-hero-title">
                Procurement Portal Hub
              </h1>
              <p className="dashboard-hero-copy">
                Track pending approvals, active vendor commitments, and weekly receiving across your
                visible requisitions.
              </p>
            </div>

            {isRequester && (
              <div className="dashboard-hero-actions">
                <button
                  ref={newRequestBtnRef}
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setNewModalOpen(true)}
                >
                  <span className="material-symbols-outlined" aria-hidden="true">
                    add_box
                  </span>
                  <span>New Request</span>
                </button>
              </div>
            )}
          </div>

          {loadError ? (
            <div className="dashboard-error-banner surface-card" role="alert">
              <div className="dashboard-error-copy">
                <span className="material-symbols-outlined alert-icon" aria-hidden="true">
                  error
                </span>
                <div>
                  <h2>Unable to load dashboard metrics</h2>
                  <p>{loadError}</p>
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => loadDashboard()}
              >
                Retry
              </button>
            </div>
          ) : loading ? (
            <div className="kpi-grid" aria-busy="true" aria-label="Loading summary metrics">
              {[0, 1, 2].map((idx) => (
                <article key={idx} className="kpi-card surface-card">
                  <div className="skeleton-block kpi-skel-head" />
                  <div className="skeleton-block kpi-skel-sub" />
                  <div className="kpi-skel-bottom">
                    <div className="skeleton-block kpi-skel-num" />
                    <div className="skeleton-block kpi-skel-mono" />
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="kpi-grid">
              {/* KPI 1: Pending Approvals */}
              <article className="kpi-card surface-card">
                <header className="kpi-card-header">
                  <div>
                    <h2 className="kpi-title">Pending Approvals</h2>
                    <p className="kpi-helper">Submitted requisitions awaiting review</p>
                  </div>
                  {pastTargetSubmittedCount > 0 && (
                    <span className="status-badge status-submitted" role="status">
                      {pastTargetSubmittedCount} Past target
                    </span>
                  )}
                </header>
                <div className="kpi-figures">
                  <p className="kpi-value tabular-nums">{awaitingApproval}</p>
                  <span className="kpi-secondary font-mono tabular-nums">
                    {formatCurrency(submittedValueSum)} queued
                  </span>
                </div>
              </article>

              {/* KPI 2: Active Orders */}
              <article className="kpi-card surface-card">
                <header className="kpi-card-header">
                  <div>
                    <h2 className="kpi-title">Active Orders</h2>
                    <p className="kpi-helper">Visible requisitions in Ordered status</p>
                  </div>
                  <span
                    className={`status-badge ${
                      (dashboard?.headline?.overdue ?? 0) > 0
                        ? 'status-overdue-badge'
                        : 'status-approved'
                    }`}
                    role="status"
                  >
                    {(dashboard?.headline?.overdue ?? 0) > 0
                      ? `${dashboard.headline.overdue} Overdue`
                      : 'On schedule'}
                  </span>
                </header>
                <div className="kpi-figures">
                  <p className="kpi-value tabular-nums">{orderedCount}</p>
                  <span className="kpi-secondary font-mono tabular-nums">
                    {formatCurrency(dashboard?.headline?.open_commitments_value ?? '0.00')} open
                  </span>
                </div>
              </article>

              {/* KPI 3: Received This Week */}
              <article className="kpi-card surface-card">
                <header className="kpi-card-header">
                  <div>
                    <h2 className="kpi-title">Received This Week</h2>
                    <p className="kpi-helper">Completed receiving since Monday (UTC)</p>
                  </div>
                  {approvedCount > 0 && (
                    <span className="status-badge status-ordered" role="status">
                      {approvedCount} Approved
                    </span>
                  )}
                </header>
                <div className="kpi-figures">
                  <p className="kpi-value tabular-nums">
                    {dashboard?.headline?.received_this_week ?? 0}
                  </p>
                  <span className="kpi-secondary font-mono tabular-nums">
                    {receivedTotalCount} total received
                  </span>
                </div>
              </article>
            </div>
          )}
        </div>
      </section>

      {/* Main 12-Column Dashboard Content */}
      <main className="dashboard-main">
        <div className="dashboard-grid">
          {/* Left 7 Columns: Pending Approvals + Active Orders */}
          <div className="dashboard-primary-col">
            {/* Section 1: Pending Approvals */}
            <section id="approvals" className="dashboard-section" aria-labelledby="approvals-heading">
              <div className="section-bar surface-card">
                <div className="section-bar-left">
                  <h2 id="approvals-heading" className="section-heading">
                    Pending Approvals
                  </h2>
                  <span className="numeric-pill tabular-nums" role="status">
                    {awaitingApproval}
                  </span>
                </div>
                {awaitingApproval > 0 && (
                  <Link to={viewSubmittedPath} className="section-action-link">
                    View all {awaitingApproval} requests
                  </Link>
                )}
              </div>

              {loading ? (
                <div className="cards-stack" aria-busy="true">
                  {[0, 1].map((idx) => (
                    <div key={idx} className="approval-card surface-card">
                      <div className="skeleton-block card-skel-line short" />
                      <div className="skeleton-block card-skel-title" />
                      <div className="skeleton-block card-skel-line" />
                    </div>
                  ))}
                </div>
              ) : loadError ? (
                <div className="section-empty-card surface-card">
                  <p className="empty-card-title">Unable to load pending approvals</p>
                  <p className="empty-card-copy">Retry loading the dashboard to fetch approvals.</p>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => loadDashboard()}
                  >
                    Retry
                  </button>
                </div>
              ) : submittedItems.length === 0 ? (
                <div className="section-empty-card surface-card">
                  <p className="empty-card-title">No pending approvals</p>
                  <p className="empty-card-copy">
                    Submitted requisitions awaiting decision will appear here.
                  </p>
                </div>
              ) : (
                <div className="cards-stack">
                  {submittedItems.map((req) => {
                    const settled = settledById[req.id];
                    const isBusy = Boolean(busyById[req.id]);
                    const isPastTarget =
                      !settled &&
                      dashboard?.as_of &&
                      req.needed_by &&
                      req.needed_by <= dashboard.as_of;
                    const isRejectOpen = rejectingId === req.id;

                    return (
                      <article
                        key={req.id}
                        className="approval-card surface-card surface-enter"
                      >
                        <header className="approval-card-header">
                          <div className="approval-card-title-group">
                            <div className="approval-meta-top">
                              <span className="mono-id font-mono">#{req.id}</span>
                              <span className="dept-label">{req.department}</span>
                            </div>
                            <h3 className="approval-title">
                              <Link to={`/requisitions/${req.id}`} className="card-title-link">
                                {req.title}
                              </Link>
                            </h3>
                          </div>
                          <span className="approval-amount tabular-nums">
                            {formatCurrency(req.total)}
                          </span>
                        </header>

                        <div className="approval-card-mid">
                          <p className="approval-requester-line">
                            Requested by {req.owner_email} · Needed by{' '}
                            <span className="font-mono">{formatDateLabel(req.needed_by)}</span>
                          </p>
                          {settled ? (
                            <span
                              className={`status-badge ${
                                settled.status === 'approved'
                                  ? 'status-approved'
                                  : 'status-draft'
                              }`}
                              role="status"
                            >
                              {settled.label}
                            </span>
                          ) : (
                            <span className="status-badge status-submitted" role="status">
                              {isPastTarget ? 'Past target' : 'Pending review'}
                            </span>
                          )}
                        </div>

                        {isApprover && isRejectOpen && !settled && (
                          <form
                            className="inline-reject-form"
                            onSubmit={(e) => handleConfirmReject(e, req)}
                          >
                            <label
                              htmlFor={`reject-reason-${req.id}`}
                              className="inline-reject-label"
                            >
                              Rejection reason (returns to Draft)
                            </label>
                            <textarea
                              id={`reject-reason-${req.id}`}
                              rows={2}
                              className="reject-textarea"
                              value={rejectReason}
                              disabled={isBusy}
                              placeholder="Explain why this requisition is being returned..."
                              onChange={(e) => {
                                setRejectReason(e.target.value);
                                if (rejectError) setRejectError('');
                              }}
                            />
                            {rejectError && (
                              <p className="field-error" role="alert">
                                {rejectError}
                              </p>
                            )}
                            <div className="inline-reject-actions">
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={isBusy}
                                onClick={() => {
                                  setRejectingId(null);
                                  setRejectReason('');
                                  setRejectError('');
                                }}
                              >
                                Cancel
                              </button>
                              <button
                                type="submit"
                                className="btn btn-danger btn-sm"
                                disabled={isBusy || !rejectReason.trim()}
                              >
                                {isBusy ? 'Rejecting...' : 'Confirm reject'}
                              </button>
                            </div>
                          </form>
                        )}

                        <footer className="approval-card-footer">
                          {settled ? (
                            <div className="settled-footer-row">
                              <span
                                className={`settled-ref font-mono ${
                                  settled.status === 'approved'
                                    ? 'settled-ref--approved'
                                    : 'settled-ref--draft'
                                }`}
                              >
                                Requisition #{req.id} · v{settled.version}
                              </span>
                              <Link
                                to={`/requisitions/${req.id}`}
                                className="section-action-link"
                              >
                                Open requisition
                              </Link>
                            </div>
                          ) : isApprover ? (
                            <div className="approval-footer-actions">
                              <Link
                                to={`/requisitions/${req.id}`}
                                className="btn btn-ghost btn-sm"
                              >
                                Details
                              </Link>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={isBusy}
                                onClick={() => {
                                  setRejectingId(isRejectOpen ? null : req.id);
                                  setRejectReason('');
                                  setRejectError('');
                                }}
                              >
                                Reject
                              </button>
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                disabled={isBusy}
                                aria-busy={isBusy}
                                onClick={() => handleApprove(req)}
                              >
                                {isBusy ? 'Approving...' : 'Approve'}
                              </button>
                            </div>
                          ) : (
                            <div className="settled-footer-row">
                              <span className="requester-status-note">
                                Awaiting approver review
                              </span>
                              <Link
                                to={`/requisitions/${req.id}`}
                                className="section-action-link"
                              >
                                View details
                              </Link>
                            </div>
                          )}
                        </footer>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Section 2: Active Orders */}
            <section id="orders" className="dashboard-section" aria-labelledby="orders-heading">
              <div className="orders-header-row">
                <h2 id="orders-heading" className="section-heading">
                  Active Orders
                </h2>
                {orderChips.length > 0 && (
                  <div className="order-filter-chips" role="group" aria-label="Filter active orders">
                    {orderChips.map((chip) => (
                      <button
                        key={chip.key}
                        type="button"
                        aria-pressed={orderFilter === chip.key}
                        className={`order-chip ${orderFilter === chip.key ? 'is-active' : ''}`}
                        onClick={() => setOrderFilter(chip.key)}
                      >
                        {chip.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <span className="sr-only" aria-live="polite">
                {filteredOrders.length}{' '}
                {filteredOrders.length === 1 ? 'active order' : 'active orders'} shown
              </span>

              {loading ? (
                <div className="orders-grid" aria-busy="true">
                  {[0, 1].map((idx) => (
                    <div key={idx} className="order-card surface-card">
                      <div className="skeleton-block card-skel-line short" />
                      <div className="skeleton-block card-skel-title" />
                      <div className="skeleton-block card-skel-line" />
                    </div>
                  ))}
                </div>
              ) : loadError ? (
                <div className="section-empty-card surface-card">
                  <p className="empty-card-title">Unable to load active orders</p>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => loadDashboard()}
                  >
                    Retry
                  </button>
                </div>
              ) : filteredOrders.length === 0 ? (
                <div className="section-empty-card surface-card">
                  <p className="empty-card-title">No active orders</p>
                  <p className="empty-card-copy">
                    Approved and ordered requisitions will appear here until fully received.
                  </p>
                </div>
              ) : (
                <div className="orders-grid">
                  {filteredOrders.map((order) => (
                    <article
                      key={order.id}
                      className="order-card surface-card surface-enter"
                    >
                      <header className="order-card-header">
                        <div className="order-vendor-group">
                          <span className="mono-id font-mono">#{order.id}</span>
                          <h3 className="order-vendor">{order.vendor_name}</h3>
                        </div>
                        <div className="order-badges">
                          <span className={`status-badge status-${order.status}`}>
                            {order.status}
                          </span>
                          {order.is_overdue && (
                            <span className="status-badge status-overdue-badge">
                              Overdue
                            </span>
                          )}
                        </div>
                      </header>

                      <div className="order-card-body">
                        <Link to={`/requisitions/${order.id}`} className="order-desc-link">
                          {order.title}
                        </Link>
                        <p className="order-dept">{order.department}</p>
                      </div>

                      <footer className="order-card-footer">
                        <span className="order-needed-by">
                          Needed by{' '}
                          <span className="font-mono">{formatDateLabel(order.needed_by)}</span>
                        </span>
                        <span className="order-amount tabular-nums">
                          {formatCurrency(order.total)}
                        </span>
                      </footer>
                    </article>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Right 5 Columns: Recent Activities */}
          <aside
            id="activity"
            className="dashboard-secondary-col"
            aria-labelledby="activity-heading"
          >
            <div className="section-bar surface-card">
              <div>
                <h2 id="activity-heading" className="section-heading">
                  Recent Activities
                </h2>
                <p className="activity-subtitle">Latest audit timeline events across requisitions</p>
              </div>
              <Link to="/requisitions" className="section-action-link">
                View all
              </Link>
            </div>

            {loading || activitiesLoading ? (
              <div className="activity-card surface-card" aria-busy="true">
                {[0, 1, 2, 3].map((idx) => (
                  <div key={idx} className="activity-skel-row">
                    <div className="skeleton-block activity-skel-icon" />
                    <div className="activity-skel-lines">
                      <div className="skeleton-block card-skel-line short" />
                      <div className="skeleton-block card-skel-line" />
                    </div>
                  </div>
                ))}
              </div>
            ) : loadError ? (
              <div className="section-empty-card surface-card">
                <p className="empty-card-title">Unable to load activity feed</p>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => loadDashboard()}
                >
                  Retry
                </button>
              </div>
            ) : activities.length === 0 ? (
              <div className="section-empty-card surface-card">
                <p className="empty-card-title">No recent activity</p>
                <p className="empty-card-copy">
                  Requisition submissions, approvals, and receipts will appear here.
                </p>
              </div>
            ) : (
              <div className="activity-card surface-card">
                <ul className="activity-list">
                  {activities.map((entry) => {
                    const meta = describeActivity(entry);
                    return (
                      <li key={`${entry.requisition_id}-${entry.id}`} className="activity-row surface-enter">
                        <span className={`activity-icon-chip activity-tone--${meta.tone}`} aria-hidden="true">
                          <span className="material-symbols-outlined">{meta.icon}</span>
                        </span>
                        <div className="activity-content">
                          <div className="activity-row-top">
                            <Link
                              to={`/requisitions/${entry.requisition_id}`}
                              className="activity-title-link"
                            >
                              {meta.title}
                            </Link>
                            <span className="activity-time font-mono">
                              {formatRelativeTime(entry.created_at)}
                            </span>
                          </div>
                          <p className="activity-detail">{meta.detail}</p>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
          </aside>
        </div>
      </main>

      {isRequester && (
        <NewRequestModal
          isOpen={newModalOpen}
          onClose={() => setNewModalOpen(false)}
          onCreated={handleRequestCreated}
          departments={knownDepartments}
          openerRef={newRequestBtnRef}
        />
      )}
    </div>
  );
}
