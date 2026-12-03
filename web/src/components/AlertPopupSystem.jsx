import React, { useEffect, useState } from 'react';
import {
  AlertTriangle, Bell, CheckCircle2, Clock3, Eye, RotateCcw,
  Search, Volume2, VolumeX, Volume1, X, Sparkles
} from 'lucide-react';
import { API, apiRequest, getAuthState } from '../api';

function playAlertChime(severity) {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = severity === 'critical' ? 'sawtooth' : 'sine';
    osc.frequency.setValueAtTime(severity === 'critical' ? 880 : 620, ctx.currentTime);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch {
    // ignore audio restrictions
  }
}

export function useRealtimeAlerts(workspaceId, onRefreshNeeded) {
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [popups, setPopups] = useState([]);
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [browserPush, setBrowserPush] = useState(
    typeof Notification !== 'undefined' && Notification.permission === 'granted'
  );

  async function loadNotifications() {
    try {
      const res = await apiRequest('/api/v1/notifications/in-app?limit=50');
      setNotifications(res.items || []);
      setUnreadCount(res.unread_count || 0);
    } catch {
      // ignore if unauthenticated
    }
  }

  useEffect(() => {
    loadNotifications();
    const { accessToken } = getAuthState();
    const params = new URLSearchParams();
    if (accessToken) params.set('token', accessToken);
    if (workspaceId) params.set('workspace_id', workspaceId);

    const es = new EventSource(`${API}/api/v1/notifications/stream?${params.toString()}`);
    es.addEventListener('alert', (ev) => {
      try {
        const alert = JSON.parse(ev.data);
        setPopups((prev) => [alert, ...prev.filter((p) => p.id !== alert.id)].slice(0, 4));
        setNotifications((prev) => [alert, ...prev.filter((p) => p.id !== alert.id)]);
        setUnreadCount((c) => c + 1);
        if (soundEnabled) playAlertChime(alert.severity);
        if (browserPush && typeof Notification !== 'undefined' && Notification.permission === 'granted') {
          new Notification(`[${alert.severity.toUpperCase()}] ${alert.title}`, {
            body: `${alert.metric_name}: ${alert.observed_value} (threshold ${alert.threshold})`,
          });
        }
        onRefreshNeeded?.();
      } catch {
        // ignore parse error
      }
    });

    return () => es.close();
  }, [workspaceId, soundEnabled, browserPush]);

  async function actOnNotification(id, action, body = undefined) {
    const updated = await apiRequest(`/api/v1/notifications/in-app/${id}/${action}`, {
      method: 'POST',
      body: body ? JSON.stringify(body) : '{}',
    });
    setPopups((prev) => prev.filter((p) => p.id !== id));
    setNotifications((prev) => prev.map((n) => (n.id === id ? updated : n)));
    loadNotifications();
    onRefreshNeeded?.();
    return updated;
  }

  function dismissPopup(id) {
    setPopups((prev) => prev.filter((p) => p.id !== id));
  }

  async function enableBrowserPush() {
    if (typeof Notification === 'undefined') return;
    const perm = await Notification.requestPermission();
    setBrowserPush(perm === 'granted');
  }

  return {
    notifications,
    unreadCount,
    popups,
    soundEnabled,
    setSoundEnabled,
    browserPush,
    enableBrowserPush,
    actOnNotification,
    dismissPopup,
    loadNotifications,
  };
}

export function AlertPopupStack({ popups, onAction, onDismiss, onInspectTrace }) {
  if (!popups.length) return null;
  return (
    <div className="popup-stack" role="region" aria-label="Real-time alerts">
      {popups.map((p) => (
        <div key={p.id} className={`alert-popup sev-${p.severity}`}>
          <div className="popup-head">
            <span className={`status-pill ${p.severity}`}>
              <AlertTriangle size={11} style={{ marginRight: 4 }} />
              {p.severity.toUpperCase()}
              {p.is_test ? ' · TEST' : ''}
            </span>
            <small>{new Date(p.created_at).toLocaleTimeString()}</small>
            <button className="iconbtn" onClick={() => onDismiss(p.id)} title="Dismiss">
              <X size={14} />
            </button>
          </div>
          <h4>{p.title}</h4>
          <div className="popup-meta">
            {p.affected_service && <span>Service: <b>{p.affected_service}</b></span>}
            {p.affected_model && <span>Model: <b>{p.affected_model}</b></span>}
            <span>Observed: <b>{p.metric_name}={p.observed_value}</b> (threshold {p.threshold})</span>
          </div>
          {p.recommended_actions?.length > 0 && (
            <div className="popup-rec">Next: {p.recommended_actions[0]}</div>
          )}
          <div className="popup-actions">
            <button className="btn secondary small" onClick={() => onAction(p.id, 'acknowledge')}>Ack</button>
            <button className="btn secondary small" onClick={() => onAction(p.id, 'investigate')}>Investigate</button>
            <button className="btn secondary small" onClick={() => onAction(p.id, 'snooze', { minutes: 15 })}>Snooze</button>
            <button className="btn secondary small" onClick={() => onAction(p.id, 'mute')}>Mute</button>
            <button className="btn primary small" onClick={() => onAction(p.id, 'resolve')}>Resolve</button>
            {p.related_trace_id && (
              <button className="btn secondary small" onClick={() => onInspectTrace(p.related_trace_id)}>Trace</button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

export function NotificationDrawer({
  open,
  onClose,
  notifications,
  soundEnabled,
  setSoundEnabled,
  browserPush,
  enableBrowserPush,
  onAction,
  onTriggerTest,
}) {
  if (!open) return null;
  return (
    <div className="modalback" onClick={onClose} style={{ justifyItems: 'end', padding: 0 }}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="sectionhead" style={{ marginBottom: 14 }}>
          <div>
            <h3><Bell size={16} /> Notification Center</h3>
            <p>Real-time & persistent alert history</p>
          </div>
          <button className="iconbtn" onClick={onClose}><X size={16} /></button>
        </div>

        <div className="actions" style={{ marginBottom: 14 }}>
          <button className="btn secondary small" onClick={() => setSoundEnabled(!soundEnabled)}>
            {soundEnabled ? <Volume2 size={13} /> : <VolumeX size={13} />} Sound: {soundEnabled ? 'On' : 'Off'}
          </button>
          <button className="btn secondary small" onClick={enableBrowserPush}>
            <Bell size={13} /> Push: {browserPush ? 'Enabled' : 'Enable'}
          </button>
          <button className="btn primary small" onClick={onTriggerTest}>
            <Sparkles size={13} /> Test Alert
          </button>
        </div>

        <div className="drawer-list">
          {notifications.length === 0 ? (
            <p style={{ color: '#94a3b8', fontSize: 12 }}>No notifications yet.</p>
          ) : (
            notifications.map((n) => (
              <div key={n.id} className={`notif-item sev-${n.severity}`}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span className={`status-pill ${n.severity}`}>{n.severity}{n.is_test ? ' · TEST' : ''}</span>
                  <span className="status-pill">{n.status}</span>
                </div>
                <b style={{ display: 'block', marginTop: 8, fontSize: 13 }}>{n.title}</b>
                <small style={{ color: '#8b9bb8', display: 'block', marginTop: 4 }}>
                  {n.metric_name}={n.observed_value} (threshold {n.threshold}) · {new Date(n.created_at).toLocaleString()}
                </small>
                <div className="actions" style={{ marginTop: 8 }}>
                  {n.status === 'unread' && (
                    <button className="btn secondary small" onClick={() => onAction(n.id, 'acknowledge')}>Acknowledge</button>
                  )}
                  {n.status !== 'resolved' ? (
                    <button className="btn primary small" onClick={() => onAction(n.id, 'resolve')}>Resolve</button>
                  ) : (
                    <button className="btn secondary small" onClick={() => onAction(n.id, 'reopen')}>Reopen</button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
