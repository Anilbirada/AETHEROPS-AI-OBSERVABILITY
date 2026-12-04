import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { apiRequest } from './api';
import './style.css';

if (typeof window !== 'undefined') {
  window.addEventListener('error', (ev) => {
    apiRequest('/api/v1/monitoring/rum', {
      method: 'POST',
      body: JSON.stringify({
        event_type: 'js_error',
        page_url: window.location.href,
        message: ev.message || 'Unhandled window error',
        browser: navigator.userAgent.slice(0, 120),
      }),
    }).catch(() => {});
  });
  window.addEventListener('load', () => {
    const nav = performance.getEntriesByType?.('navigation')?.[0];
    const loadMs = nav ? Math.round(nav.loadEventEnd - nav.startTime) : null;
    apiRequest('/api/v1/monitoring/rum', {
      method: 'POST',
      body: JSON.stringify({
        event_type: 'web_vital',
        page_url: window.location.href,
        load_time_ms: loadMs && loadMs > 0 ? loadMs : null,
        browser: navigator.userAgent.slice(0, 120),
      }),
    }).catch(() => {});
  });
}

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
