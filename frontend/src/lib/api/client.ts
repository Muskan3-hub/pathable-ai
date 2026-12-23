import axios from 'axios';

const baseURL = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';
const CSRF_COOKIE_NAME = 'pathable_csrf_token';
const CSRF_HEADER_NAME = 'X-CSRF-Token';
const SAFE_METHODS = new Set(['get', 'head', 'options']);

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') {
    return null;
  }
  const row = document.cookie
    .split('; ')
    .find((item) => item.startsWith(`${name}=`));
  return row ? decodeURIComponent(row.slice(name.length + 1)) : null;
}

export const apiClient = axios.create({
  baseURL,
  timeout: 30_000,
  withCredentials: true,
  headers: { Accept: 'application/json' },
});

// Double-submit CSRF token: read the cookie and send the same value in a header.
apiClient.interceptors.request.use((config) => {
  const method = (config.method ?? 'get').toLowerCase();
  if (!SAFE_METHODS.has(method)) {
    const token = readCookie(CSRF_COOKIE_NAME);
    if (token) {
      config.headers.set(CSRF_HEADER_NAME, token);
    }
  }
  return config;
});
