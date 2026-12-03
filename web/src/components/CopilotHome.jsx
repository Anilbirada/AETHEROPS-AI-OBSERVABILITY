import React, { useState } from 'react';
import {
  AlertTriangle, ArrowRight, Bot, Send, ShieldCheck, Sparkles, X, MessageSquare
} from 'lucide-react';
import { apiRequest } from '../api';
import MarkdownView from './MarkdownView';

const QUICK_TOPICS = [
  ['Agents', 'Which agents have recent failures or degraded latency?'],
  ['Monitor', 'Summarize current service health and monitor status.'],
  ['Alerts', 'What alerts and incidents are currently active?'],
  ['Assets', 'List active models and applications in this workspace.'],
  ['Troubleshoot', 'Troubleshoot recent errors and slowest calls.'],
  ['Cost & performance', 'Analyze model cost, token consumption, and spend.'],
  ['Tune', 'What optimizations can reduce latency and token cost?'],
  ['Compliance (PII)', 'Check PII redaction and sensitive data compliance.'],
];

function getGreeting() {
  const h = new Date().getHours();
  if (h < 12) return 'Good morning';
  if (h < 18) return 'Good afternoon';
  return 'Good evening';
}

export function CopilotPromptSection({ user, services, notifications, onNavigate }) {
  const [question, setQuestion] = useState('Which agents have recent failures?');
  const [contextScope, setContextScope] = useState('all');
  const [reply, setReply] = useState(null);
  const [busy, setBusy] = useState(false);

  async function ask(qText) {
    const queryText = (qText || question).trim();
    if (!queryText) return;
    setQuestion(queryText);
    setBusy(true);
    try {
      const res = await apiRequest('/api/v1/ai/ask', {
        method: 'POST',
        body: JSON.stringify({ question: queryText, context: contextScope }),
      });
      setReply(res);
    } finally {
      setBusy(false);
    }
  }

  const activeAgents = services.length;
  const degradedAgents = services.filter((s) => s.status === 'degraded').length;

  const counts = {
    unread: notifications.filter((n) => n.status === 'unread').length,
    acknowledged: notifications.filter((n) => n.status === 'acknowledged').length,
    investigating: notifications.filter((n) => n.status === 'investigating').length,
    resolved: notifications.filter((n) => n.status === 'resolved').length,
    snoozed: notifications.filter((n) => n.status === 'snoozed').length,
    muted: notifications.filter((n) => n.status === 'muted').length,
  };

  return (
    <section className="copilot-wrap">
      <div className="copilot-hero card">
        <div className="copilot-badge"><Sparkles size={22} /></div>
        <h2>{getGreeting()}, {user ? user.full_name.split(' ')[0] : 'friend'}!</h2>
        <p>Ask Aether AI about your agents&apos; behavior, telemetry, monitors, incidents, or costs.</p>

        <form
          className="copilot-box"
          onSubmit={(e) => {
            e.preventDefault();
            ask();
          }}
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask Aether AI about your agents, traces, PII compliance, or costs..."
          />
          <div className="copilot-box-bar">
            <div className="actions">
              <select className="select-pill" value={contextScope} onChange={(e) => setContextScope(e.target.value)}>
                <option value="all">Context: All</option>
                <option value="production">Production</option>
                <option value="staging">Staging</option>
              </select>
              <span className="status-pill">Telemetry Live</span>
            </div>
            <button className="btn primary small" type="submit" disabled={busy}>
              <Send size={14} /> {busy ? 'Thinking...' : 'Ask'}
            </button>
          </div>
        </form>

        <div className="copilot-pills">
          {QUICK_TOPICS.map(([label, promptText]) => (
            <button key={label} className="btn secondary small" type="button" onClick={() => ask(promptText)}>
              {label}
            </button>
          ))}
        </div>

        {reply && (
          <div className="copilot-answer card" style={{ padding: 16 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
              <span className="status-pill">Source: {reply.source}</span>
              <button className="iconbtn" onClick={() => setReply(null)} aria-label="Close answer"><X size={14} /></button>
            </div>
            <MarkdownView content={reply.answer} />
          </div>
        )}
      </div>

      <div className="grid-2" style={{ marginTop: 18 }}>
        <section className="card tablecard">
          <div className="sectionhead">
            <div><h3>Your agents</h3><p>Monitored AI applications &amp; services</p></div>
            <button className="btn secondary small" onClick={() => onNavigate('Applications')}>
              View agents <ArrowRight size={14} />
            </button>
          </div>
          <div className="agents-summary">
            <div>
              <strong>{activeAgents}</strong>
              <span>Active agents</span>
            </div>
            <div>
              <strong style={{ color: degradedAgents > 0 ? '#dc2626' : '#059669' }}>
                {degradedAgents > 0 && <AlertTriangle size={24} style={{ marginRight: 6, verticalAlign: 'middle' }} />}
                {degradedAgents}
              </strong>
              <span>With open issues</span>
            </div>
          </div>
        </section>

        <section className="card tablecard">
          <div className="sectionhead">
            <div><h3>Recent alerts</h3><p>Classification &amp; triage status</p></div>
            <button className="btn secondary small" onClick={() => onNavigate('Alerts')}>
              See alerts <ArrowRight size={14} />
            </button>
          </div>
          <div className="alerts-summary-grid">
            <div>
              <strong style={{ fontSize: 32 }}>{notifications.length}</strong>
              <small style={{ display: 'block', color: '#64748b' }}>total alerts</small>
            </div>
            <div className="alerts-breakdown">
              <div className="healthrow"><span>Unread</span><b>{counts.unread}</b></div>
              <div className="healthrow"><span>Acknowledged</span><b>{counts.acknowledged}</b></div>
              <div className="healthrow"><span>Investigating</span><b>{counts.investigating}</b></div>
              <div className="healthrow"><span>Resolved</span><b>{counts.resolved}</b></div>
              <div className="healthrow"><span>Snoozed / Muted</span><b>{counts.snoozed + counts.muted}</b></div>
            </div>
          </div>
          {counts.unread > 0 && (
            <div className="triage-callout" onClick={() => onNavigate('Alerts')}>
              <AlertTriangle size={15} />
              <span><b>{counts.unread} unread alerts</b> affecting <b>{degradedAgents || activeAgents}</b> agent(s) — Triage these first →</span>
            </div>
          )}
        </section>
      </div>
    </section>
  );
}

export function FloatingAskAssistant() {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [ans, setAns] = useState('');
  const [busy, setBusy] = useState(false);

  async function send(e) {
    e.preventDefault();
    if (!q.trim()) return;
    setBusy(true);
    try {
      const res = await apiRequest('/api/v1/ai/ask', {
        method: 'POST',
        body: JSON.stringify({ question: q, context: 'all' }),
      });
      setAns(res.answer);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button className="ask-oria-fab" onClick={() => setOpen(!open)}>
        <Bot size={18} /> Ask Aether AI
      </button>
      {open && (
        <div className="ask-oria-panel card">
          <div className="sectionhead" style={{ marginBottom: 10 }}>
            <b style={{ fontSize: 16 }}>Aether AI Assistant</b>
            <button className="iconbtn" onClick={() => setOpen(false)}><X size={15} /></button>
          </div>
          <form onSubmit={send} className="filters" style={{ marginTop: 0 }}>
            <input
              className="select-pill"
              style={{ flex: 1 }}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Ask about errors, costs, PII..."
            />
            <button className="btn primary small" type="submit" disabled={busy}>
              <Send size={13} />
            </button>
          </form>
          {ans && <div className="codebox" style={{ marginTop: 10, padding: 12, background: '#f8faff', borderRadius: 10 }}><MarkdownView content={ans} /></div>}
        </div>
      )}
    </>
  );
}

export function CompliancePage({ compliance }) {
  return (
    <section className="card tablecard">
      <div className="sectionhead">
        <div><h3>Compliance &amp; PII Protection</h3><p>Automatic PII and credential redaction telemetry</p></div>
        <span className="status-pill"><ShieldCheck size={14} /> Redaction {compliance?.redact_pii_enabled ? 'Active' : 'Off'}</span>
      </div>
      <div className="metricgrid" style={{ marginTop: 16 }}>
        <div className="metric card"><div className="metric-top"><span>Inspected Events</span></div><strong>{compliance?.inspected_events ?? 0}</strong></div>
        <div className="metric card"><div className="metric-top"><span>PII Redacted Events</span></div><strong>{compliance?.redacted_events_count ?? 0}</strong></div>
      </div>
      <div className="tablewrap">
        <table>
          <thead><tr><th>EVENT ID</th><th>SERVICE</th><th>MODEL</th><th>TIMESTAMP</th></tr></thead>
          <tbody>
            {(compliance?.recent_redacted || []).map((r) => (
              <tr key={r.id}>
                <td><b>{r.id}</b></td>
                <td>{r.service}</td>
                <td>{r.model}</td>
                <td>{r.timestamp ? new Date(r.timestamp).toLocaleString() : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
