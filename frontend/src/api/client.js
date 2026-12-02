const TOKEN_STORAGE_KEY = 'auth_token';
const DEFAULT_TIMEOUT_MS = 60000;

export const getToken = () => localStorage.getItem(TOKEN_STORAGE_KEY);
export const setToken = (token) => localStorage.setItem(TOKEN_STORAGE_KEY, token);
export const removeToken = () => localStorage.removeItem(TOKEN_STORAGE_KEY);

const getBaseUrl = () => {
  const url = import.meta.env.VITE_API_URL;
  if (!url) {
    throw new Error('VITE_API_URL environment variable is not defined.');
  }
  // Trim trailing slash for consistent path concatenation
  return url.replace(/\/+$/, '');
};

async function parseErrorData(response) {
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      return await response.json();
    } catch {
      return null;
    }
  }
  try {
    const text = await response.text();
    return text ? { detail: text } : null;
  } catch {
    return null;
  }
}

/**
 * Centralized fetch client for backend API communication.
 *
 * @param {string} endpoint - API path (e.g. '/auth/login', '/me')
 * @param {object} [options={}] - fetch options (method, body, headers, skipAuthRedirect, responseType, timeoutMs, etc.)
 */
export async function apiRequest(endpoint, options = {}) {
  const {
    responseType,
    skipAuthRedirect,
    timeoutMs = DEFAULT_TIMEOUT_MS,
    signal: callerSignal,
    ...fetchOptions
  } = options;
  const baseUrl = getBaseUrl();
  const normalizedEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const url = `${baseUrl}${normalizedEndpoint}`;

  const headers = { ...fetchOptions.headers };

  // Attach token if present
  const token = getToken();
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  // If request has a body and is an object, serialize to JSON
  let body = fetchOptions.body;
  if (body && typeof body === 'object' && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }

  const controller = new AbortController();
  let timedOut = false;

  const onCallerAbort = () => controller.abort();
  if (callerSignal) {
    if (callerSignal.aborted) {
      controller.abort();
    } else {
      callerSignal.addEventListener('abort', onCallerAbort, { once: true });
    }
  }

  const timerId =
    timeoutMs > 0
      ? setTimeout(() => {
          timedOut = true;
          controller.abort();
        }, timeoutMs)
      : null;

  let response;
  try {
    response = await fetch(url, {
      ...fetchOptions,
      headers,
      body,
      signal: controller.signal,
    });
  } catch (err) {
    if (timedOut) {
      throw new Error(
        'The server took too long to respond (it may still be waking up). Please try again.'
      );
    }
    if (err?.name === 'AbortError') {
      throw err;
    }
    throw new Error('Unable to reach the server. Please check your connection and try again.');
  } finally {
    if (timerId !== null) {
      clearTimeout(timerId);
    }
    if (callerSignal) {
      callerSignal.removeEventListener('abort', onCallerAbort);
    }
  }

  // Handle 401 Unauthorized
  if (response.status === 401) {
    // If this request is NOT marked as skipAuthRedirect (e.g. login attempts shouldn't redirect),
    // clear token and redirect to /login
    if (!skipAuthRedirect) {
      removeToken();
      if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    }
  }

  // Handle HTTP error responses
  if (!response.ok) {
    const data = await parseErrorData(response);
    let errorMessage = `Request failed with status ${response.status}`;
    if (data && typeof data === 'object') {
      if (typeof data.detail === 'string') {
        errorMessage = data.detail;
      } else if (Array.isArray(data.detail)) {
        // Pydantic 422 validation errors: format each as "field: message" lines
        errorMessage = data.detail
          .map((err) => {
            const msg = err?.msg || JSON.stringify(err);
            if (Array.isArray(err?.loc) && err.loc.length > 0) {
              const parts = ['body', 'query', 'path'].includes(err.loc[0])
                ? err.loc.slice(1)
                : err.loc;
              const field = parts.join('.');
              return field ? `${field}: ${msg}` : msg;
            }
            return msg;
          })
          .join('\n');
      }
    }
    const error = new Error(errorMessage);
    error.status = response.status;
    error.data = data;
    throw error;
  }

  if (responseType === 'blob') {
    const blob = await response.blob();
    return { blob, headers: response.headers };
  }

  // Safely parse JSON or text response
  let data = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  } else {
    try {
      const text = await response.text();
      data = text ? { detail: text } : null;
    } catch {
      data = null;
    }
  }

  return data;
}

export const api = {
  get: (endpoint, options = {}) => apiRequest(endpoint, { ...options, method: 'GET' }),
  post: (endpoint, body, options = {}) => apiRequest(endpoint, { ...options, method: 'POST', body }),
  put: (endpoint, body, options = {}) => apiRequest(endpoint, { ...options, method: 'PUT', body }),
  patch: (endpoint, body, options = {}) => apiRequest(endpoint, { ...options, method: 'PATCH', body }),
  delete: (endpoint, options = {}) => apiRequest(endpoint, { ...options, method: 'DELETE' }),
};
