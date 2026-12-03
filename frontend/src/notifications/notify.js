import './notify.css';

const TOAST_DURATION_MS = 5000;
const TOAST_FADE_OUT_MS = 150;
const MAX_VISIBLE = 3;

const ICON_BY_TYPE = {
  success: 'check_circle',
  error: 'error',
  warning: 'warning',
  info: 'info',
};

let containerEl = null;
const visibleToasts = [];
const queuedSpecs = [];
let lastSignature = null;
let idCounter = 0;

function normalizeType(type) {
  if (type === 'success' || type === 'error' || type === 'warning' || type === 'info') {
    return type;
  }
  return 'info';
}

function makeSignature(type, title, message) {
  return `${type}::${title || ''}::${message || ''}`;
}

function ensureContainer() {
  if (typeof document === 'undefined') return null;
  if (containerEl && document.body.contains(containerEl)) {
    return containerEl;
  }

  containerEl = document.createElement('div');
  containerEl.id = 'notify-region';
  containerEl.className = 'notify-region';
  containerEl.setAttribute('aria-live', 'polite');
  containerEl.setAttribute('aria-relevant', 'additions removals');
  document.body.appendChild(containerEl);
  return containerEl;
}

function startTimer(entry) {
  if (entry.leaving) return;
  clearTimeout(entry.timerId);
  entry.timerId = setTimeout(() => {
    dismissEntry(entry);
  }, TOAST_DURATION_MS);
}

function pauseTimer(entry) {
  if (entry.timerId !== null) {
    clearTimeout(entry.timerId);
    entry.timerId = null;
  }
}

function dismissEntry(entry) {
  if (!entry || entry.leaving) return;
  entry.leaving = true;
  pauseTimer(entry);

  entry.el.classList.remove('is-visible');
  entry.el.classList.add('is-leaving');

  setTimeout(() => {
    if (entry.el.parentNode) {
      entry.el.parentNode.removeChild(entry.el);
    }
    const idx = visibleToasts.indexOf(entry);
    if (idx !== -1) {
      visibleToasts.splice(idx, 1);
    }
    if (visibleToasts.length === 0 && queuedSpecs.length === 0) {
      lastSignature = null;
    }
    flushQueue();
  }, TOAST_FADE_OUT_MS);
}

function createToastElement(spec) {
  const el = document.createElement('div');
  el.className = `notify-toast notify-toast--${spec.type}`;
  el.setAttribute('role', spec.type === 'error' ? 'alert' : 'status');
  el.dataset.toastId = String(spec.id);

  const icon = document.createElement('span');
  icon.className = 'material-symbols-outlined notify-toast-icon';
  icon.setAttribute('aria-hidden', 'true');
  icon.textContent = ICON_BY_TYPE[spec.type];

  const body = document.createElement('div');
  body.className = 'notify-toast-body';

  if (spec.title) {
    const titleEl = document.createElement('div');
    titleEl.className = 'notify-toast-title';
    titleEl.textContent = spec.title;
    body.appendChild(titleEl);
  }

  const msgEl = document.createElement('div');
  msgEl.className = 'notify-toast-message';
  msgEl.textContent = spec.message;
  body.appendChild(msgEl);

  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'notify-toast-close';
  closeBtn.setAttribute('aria-label', 'Dismiss');

  const closeIcon = document.createElement('span');
  closeIcon.className = 'material-symbols-outlined';
  closeIcon.setAttribute('aria-hidden', 'true');
  closeIcon.textContent = 'close';
  closeBtn.appendChild(closeIcon);

  el.appendChild(icon);
  el.appendChild(body);
  el.appendChild(closeBtn);

  return { el, closeBtn };
}

function mountSpec(spec) {
  const region = ensureContainer();
  if (!region) return null;

  const { el, closeBtn } = createToastElement(spec);
  const entry = {
    id: spec.id,
    signature: spec.signature,
    el,
    timerId: null,
    paused: false,
    leaving: false,
  };

  closeBtn.addEventListener('click', () => dismissEntry(entry));

  el.addEventListener('mouseenter', () => {
    entry.paused = true;
    pauseTimer(entry);
  });

  el.addEventListener('mouseleave', (event) => {
    if (event.relatedTarget && el.contains(event.relatedTarget)) return;
    if (!el.contains(document.activeElement)) {
      entry.paused = false;
      startTimer(entry);
    }
  });

  el.addEventListener('focusin', () => {
    entry.paused = true;
    pauseTimer(entry);
  });

  el.addEventListener('focusout', (event) => {
    if (event.relatedTarget && el.contains(event.relatedTarget)) return;
    if (!el.matches(':hover')) {
      entry.paused = false;
      startTimer(entry);
    }
  });

  // Newest on top
  region.prepend(el);
  visibleToasts.unshift(entry);

  requestAnimationFrame(() => {
    if (!entry.leaving) {
      el.classList.add('is-visible');
    }
  });

  startTimer(entry);
  return entry;
}

function flushQueue() {
  while (visibleToasts.length < MAX_VISIBLE && queuedSpecs.length > 0) {
    const nextSpec = queuedSpecs.shift();
    mountSpec(nextSpec);
  }
}

function show({ type = 'info', title, message } = {}) {
  const cleanMessage = message === undefined || message === null ? '' : String(message).trim();
  if (!cleanMessage) return null;

  const normalizedType = normalizeType(type);
  const cleanTitle = title ? String(title).trim() : '';
  const signature = makeSignature(normalizedType, cleanTitle, cleanMessage);

  // Collapse identical consecutive notifications
  if (lastSignature === signature) {
    const newestVisible = visibleToasts[0];
    if (newestVisible && newestVisible.signature === signature && !newestVisible.leaving) {
      if (!newestVisible.paused) {
        startTimer(newestVisible);
      }
      return newestVisible.id;
    }
    const newestQueued = queuedSpecs[queuedSpecs.length - 1];
    if (newestQueued && newestQueued.signature === signature) {
      return newestQueued.id;
    }
  }

  lastSignature = signature;
  const spec = {
    id: ++idCounter,
    type: normalizedType,
    title: cleanTitle,
    message: cleanMessage,
    signature,
  };

  if (visibleToasts.length >= MAX_VISIBLE) {
    queuedSpecs.push(spec);
    return spec.id;
  }

  mountSpec(spec);
  return spec.id;
}

export const notify = {
  show,
  success: (message, opts = {}) => show({ ...opts, type: 'success', message }),
  error: (message, opts = {}) => show({ ...opts, type: 'error', message }),
  warning: (message, opts = {}) => show({ ...opts, type: 'warning', message }),
  info: (message, opts = {}) => show({ ...opts, type: 'info', message }),
};

if (typeof window !== 'undefined') {
  window.notify = notify;
}

export default notify;
