function resolveApiBase() {
  const envUrl = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');
  if (typeof window !== 'undefined') {
    const host = window.location.hostname;
    if (host === 'aetherops-web.onrender.com' && (!envUrl || envUrl === 'https://aetherops-api.onrender.com')) {
      return 'https://aetherops-ai-observability.onrender.com';
    }
    if (!envUrl && (host === '127.0.0.1' || host === 'localhost')) {
      return 'http://127.0.0.1:8000';
    }
  }
  return envUrl || 'http://127.0.0.1:8000';
}

const API = resolveApiBase();

export function getAuthState() {
  try {
    return {
      accessToken: localStorage.getItem('aether_access_token') || '',
      refreshToken: localStorage.getItem('aether_refresh_token') || '',
      workspaceId: localStorage.getItem('aether_workspace_id') || '',
    };
  } catch {
    return { accessToken: '', refreshToken: '', workspaceId: '' };
  }
}

export function setAuthState({ accessToken, refreshToken, workspaceId }) {
  if (accessToken !== undefined) localStorage.setItem('aether_access_token', accessToken || '');
  if (refreshToken !== undefined) localStorage.setItem('aether_refresh_token', refreshToken || '');
  if (workspaceId !== undefined) localStorage.setItem('aether_workspace_id', workspaceId || '');
}

export function clearAuthState() {
  localStorage.removeItem('aether_access_token');
  localStorage.removeItem('aether_refresh_token');
  localStorage.removeItem('aether_workspace_id');
}

export async function apiRequest(path, opts = {}) {
  const { accessToken, refreshToken, workspaceId } = getAuthState();
  const headers = {
    ...(opts.body ? { 'Content-Type': 'application/json' } : {}),
    ...(opts.headers || {}),
  };
  if (accessToken) headers['Authorization'] = `Bearer ${accessToken}`;
  if (workspaceId) headers['X-Workspace-Id'] = workspaceId;

  let res;
  try {
    res = await fetch(API + path, { ...opts, headers });
  } catch {
    throw new Error(`Network error: unable to reach backend API (${API}). Please check that the server is running.`);
  }

  // Attempt refresh-token rotation once on 401
  if (res.status === 401 && refreshToken && !path.startsWith('/api/v1/auth/')) {
    const rRes = await fetch(API + '/api/v1/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (rRes.ok) {
      const tokens = await rRes.json();
      setAuthState({ accessToken: tokens.access_token, refreshToken: tokens.refresh_token });
      headers['Authorization'] = `Bearer ${tokens.access_token}`;
      res = await fetch(API + path, { ...opts, headers });
    } else {
      clearAuthState();
    }
  }

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (Array.isArray(err.detail)) {
        msg = err.detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
      } else {
        msg = err.detail || JSON.stringify(err);
      }
    } catch {
      msg = await res.text();
    }
    if (res.status === 404 && msg === 'Not Found') {
      msg = `Endpoint not found (404): ${API}${path}`;
    }
    throw new Error(msg);
  }

  if (res.status === 204) return null;
  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) return res.json();
  return res.text();
}

export { API };
